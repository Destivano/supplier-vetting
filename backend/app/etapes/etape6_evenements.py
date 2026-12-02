"""Étape 6 · Événements négatifs : condamnation, fraude, litige ou rappel de produit ?

Sources : moteur de recherche (4 requêtes, 10 résultats chacune), RappelConso (fichier complet du
jour), Safety Gate (UE) par le moteur de recherche limité à son domaine.
Filtre avant le LLM : URL en double, annuaires, articles sans le nom normalisé ; au plus 10 articles.
Le LLM extrait les faits de chaque article ; il ne dit jamais si c'est la même entreprise.
"""

from __future__ import annotations

import asyncio

from ..config import reglages
from ..contexte import ContexteEvaluation
from ..extraction.normaliseur import nom_present
from ..extraction.texte import passages
from ..modeles import NOMS_PAYS_EN, ResultatEtape, SourceUtilisee, TextePage
from ..regles.etape6 import Identite, noms_groupe, rattacher, regle_etape6, type_evenement
from ..sources import rappelconso
from ..sources.client_http import SourceIndisponible, empreinte
from ..sources.recherche_web import est_annuaire, rechercher
from . import extraire_et_verifier

VERSION_PROMPT = "e6-v1"
CONSIGNE = """Le texte est un article. Informations à extraire, seulement si elles sont écrites :
- nom_entreprise : nom de l'entreprise concernée par l'événement
- ville : ville de cette entreprise
- siren : numéro SIREN ou SIRET de cette entreprise
- dirigeant : nom d'un dirigeant de cette entreprise
- date : date de l'événement
- type_evenement : phrase qui décrit l'événement (condamnation, fraude, litige, procès ou rappel de produit)
Ne dis jamais si c'est la même entreprise qu'une autre. Une entrée par information trouvée."""
MOTS_FR = ("condamnation", "fraude", "litige", "rappel produit")
MOTS_EN = ("conviction", "fraud", "lawsuit", "recall")
MAX_ARTICLES = 10


async def etape6(ctx: ContexteEvaluation) -> ResultatEtape:
    e = ctx.entite
    d = ctx.demande
    sources: list[SourceUtilisee] = []
    pannes: list[str] = []
    consultees: list[str] = []
    noms = [n for n in dict.fromkeys([d.nom, e.nom_legal, (e.registre or {}).get("sigle")]) if n]
    # Noms du groupe (société mère GLEIF, nom sans « France ») : un article qui ne cite que le groupe
    # est lu aussi, pour être affiché « rattaché au groupe ».
    groupe_noms = noms_groupe(noms, [m.get("nom") or "" for m in e.societe_mere])

    # 1. Moteur de recherche : 4 requêtes (pays ajouté hors France), 10 résultats chacune.
    if e.pays == "FR" or d.pays == "FR":
        requetes = [f'"{d.nom}" {m}' for m in MOTS_FR]
    else:
        pays = NOMS_PAYS_EN.get(d.pays, "")
        requetes = [f'"{d.nom}" {m} {pays}'.strip() for m in MOTS_EN]
    resultats, vus = [], set()
    nb_resultats = 0

    async def une(q):
        return q, await rechercher(ctx.http, q, 10, contenu_brut=True)

    for issue in await asyncio.gather(*(une(q) for q in requetes), return_exceptions=True):
        if isinstance(issue, SourceIndisponible):
            pannes.append(f"moteur de recherche ({issue.raison})")
            continue
        if isinstance(issue, Exception):
            pannes.append(f"moteur de recherche ({type(issue).__name__})")
            continue
        q, (res, rep) = issue
        sources.append(rep.source_utilisee(f"recherche web « {q} »"))
        nb_resultats += len(res)
        for r in res:
            url = r.get("url") or ""
            if url and url not in vus:
                vus.add(url)
                resultats.append(r)
    if nb_resultats:
        consultees.append(f"{nb_resultats} résultats de recherche")

    # 2. Filtre avant le LLM (ne décide rien sur le fournisseur).
    articles, ignores = [], {"annuaire": 0, "sans_le_nom": 0}
    for r in resultats:
        if est_annuaire(r["url"]):
            ignores["annuaire"] += 1
            continue
        texte = r.get("raw_content") or r.get("content") or ""
        if not any(nom_present(n, texte) for n in noms + groupe_noms):
            ignores["sans_le_nom"] += 1
            continue
        articles.append((r, texte))
    articles = articles[:MAX_ARTICLES]

    # 3. LLM extracteur + vérificateur, puis règle de rattachement.
    ident = Identite(numero=e.numero if e.schema_id == "siren" else None, noms=noms, ville=e.ville or None,
                     dirigeants=[x.nom_complet for x in e.dirigeants if x.type == "physique"],
                     groupe=groupe_noms)
    evenements, groupe, non_rattaches, ecartes, faits_tous, rejetes = [], [], [], [], [], []
    for r, texte in articles:
        extrait = passages(texte, noms + groupe_noms, reglages.llm_max_caracteres, contexte=400)
        page = TextePage(url=r["url"], hash=empreinte(extrait), texte=extrait)
        gardes, rej, erreur = await extraire_et_verifier(ctx, consigne=CONSIGNE,
                                                         version_prompt=VERSION_PROMPT, page=page, etape=6)
        if erreur:
            if "JSON invalide" in erreur:
                ignores["lus_sans_faits"] = ignores.get("lus_sans_faits", 0) + 1
                continue
            pannes.append(f"LLM ({erreur})")
            break
        rejetes += rej
        faits_tous += gardes
        par_champ: dict[str, list[str]] = {}
        for f in gardes:
            par_champ.setdefault(f.champ, []).append(f.valeur)
        types = [t for t in (type_evenement(v) for v in par_champ.get("type_evenement", [])) if t]
        if not types:
            continue  # l'article ne décrit pas d'événement négatif
        decision, raison = rattacher(par_champ, ident)
        info = {"url": r["url"], "titre": r.get("title"), "type": types[0],
                "date": (par_champ.get("date") or [None])[0], "raison": raison}
        {"rattache": evenements, "groupe": groupe, "ecarte": ecartes,
         "non_rattache": non_rattaches}[decision].append(info)

    # 4. RappelConso : marque = nom du fournisseur.
    try:
        rep = await rappelconso.telecharger(ctx.http)
        sources.append(rep.source_utilisee("RappelConso (fichier complet du jour)"))
        consultees.append("RappelConso")
        for rap in rappelconso.chercher(rep.contenu, noms):
            evenements.append({"url": rap["url"], "titre": rap["libelle"], "type": "rappel", "date": rap["date"],
                               "raison": f"RappelConso : marque « {rap['marque']} » ({rap['motif']})"})
    except SourceIndisponible as err:
        pannes.append(f"RappelConso ({err.raison})")

    # 5. Safety Gate (UE) : pas d'API publique, recherche limitée à son domaine.
    try:
        res, rep = await rechercher(ctx.http, f'"{d.nom}" Safety Gate alert', 10,
                                    domaines=["ec.europa.eu/safety-gate-alerts"])
        sources.append(rep.source_utilisee("Safety Gate (UE) via le moteur de recherche"))
        consultees.append("Safety Gate")
        for r in res:
            if "safety-gate" in r.get("url", "") and any(nom_present(n, r.get("content", "") + " " + r.get("title", "")) for n in noms):
                evenements.append({"url": r["url"], "titre": r.get("title"), "type": "rappel", "date": None,
                                   "raison": "Safety Gate : alerte qui cite le nom du fournisseur"})
    except SourceIndisponible as err:
        pannes.append(f"Safety Gate ({err.raison})")

    c = regle_etape6(evenements, consultees, pannes, ctx.aujourdhui.strftime("%d/%m/%Y"), groupe)
    raisons = c.raisons + [f"{len(articles)} article(s) lus par le LLM ; ignorés avant le LLM : "
                           f"{ignores['annuaire']} annuaire(s), {ignores['sans_le_nom']} sans le nom"]
    if non_rattaches:
        raisons.append(f"{len(non_rattaches)} article(s) non rattaché(s) (homonymes possibles), sans alerte")
    faits_tous = await ctx.enregistrer_faits(faits_tous)
    return ResultatEtape(
        etape=6, statut=c.statut, regle=c.regle, raisons=raisons, alertes=c.alertes, manque=c.manque,
        sources=sources, faits=faits_tous,
        details={"evenements": evenements, "evenements_groupe": groupe, "non_rattaches": non_rattaches, "ecartes": ecartes,
                 "articles_ignores": ignores, "nb_citations_rejetees": len(rejetes),
                 "citations_rejetees": rejetes, "nb_faits_extraits": len(faits_tous) + len(rejetes),
                 "perimetre": "presse lue avec le nom ; pas de presse en chinois ou en turc ; "
                              "les procédures collectives sont vues à l'étape 1"})
