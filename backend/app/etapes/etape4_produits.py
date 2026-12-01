"""Étape 4 · Type et produits : fabricant ou distributeur ? Vend-elle le produit recherché ?

Sources : code d'activité du registre (en cache), pages du site (accueil, à propos, produits),
nomenclature CPV. Un seul appel LLM par page extrait aussi ce dont l'étape 5 a besoin
(effectif, chiffre d'affaires, surface, certifications).
"""

from __future__ import annotations

from ..config import reglages
from ..contexte import ContexteEvaluation
from ..extraction.texte import MOTS_LIENS_PRODUITS, choisir_liens, liens, url_accueil
from ..modeles import FaitVerifie, ResultatEtape, SourceUtilisee, Statut
from ..referentiels import libelle_naf
from ..regles import combiner
from ..regles.etape4 import categorie_type, regle_produit, regle_type
from ..sources import site as site_web
from . import extraire_et_verifier

VERSION_PROMPT = "e4-v1"
CONSIGNE = """Informations à extraire sur l'entreprise qui édite le site :
- type_activite : phrase courte où l'entreprise dit ce qu'elle est ou fait (ex. « fabricant de… », « distributeur de… », « nous concevons et fabriquons… »)
- famille_produit : une famille de produits vendus (ex. « convertisseurs de fréquence », « disjoncteurs »), une entrée par famille, au plus 8
- effectif : nombre de salariés ou collaborateurs
- chiffre_affaires : chiffre d'affaires annoncé
- surface_usine : surface de l'usine ou des locaux
- certification : certification qualité (ex. « ISO 9001 »)
Une entrée par information trouvée."""
MAX_PAGES = 4


async def etape4(ctx: ContexteEvaluation) -> ResultatEtape:
    e = ctx.entite
    sources: list[SourceUtilisee] = []
    manque: list[str] = []
    faits: list[FaitVerifie] = []
    rejetes: list[dict] = []
    nb_extraits = 0

    if e.site:
        accueil = await site_web.telecharger(ctx.http, url_accueil(e.site))
        if accueil is None:
            manque.append("site inaccessible")
            sources.append(SourceUtilisee(nom="site", url=e.site, erreur="inaccessible"))
        else:
            reps = [accueil]
            for lien in choisir_liens(liens(accueil.contenu, accueil.url), MOTS_LIENS_PRODUITS, MAX_PAGES - 1):
                rep = await site_web.telecharger(ctx.http, lien)
                if rep is not None:
                    reps.append(rep)
            for rep in reps:
                sources.append(rep.source_utilisee("site"))
                page = site_web.texte_page(rep, complet=False) or site_web.texte_page(rep, complet=True)
                if page is None:
                    continue
                page = site_web.reduire(page, page.texte[: reglages.llm_max_caracteres])
                gardes, rej, erreur = await extraire_et_verifier(
                    ctx, consigne=CONSIGNE, version_prompt=VERSION_PROMPT, page=page, etape=4)
                if erreur:
                    manque.append(f"page lue sans faits : {page.url} (LLM : {erreur})")
                    continue
                faits += gardes
                rejetes += rej
                nb_extraits += len(gardes) + len(rej)
    else:
        manque.append("aucun site retenu")

    declares = {c for f in faits if f.champ == "type_activite" for c in [categorie_type(f.valeur)] if c}
    t = regle_type(declares, e.code_activite)
    statuts = [t.statut]
    raisons = [t.raison]
    libelle = e.libelle_activite or libelle_naf(e.code_activite)
    indicateurs = [
        {"nom": "Type déclaré sur le site", "valeur": ", ".join(sorted(declares)) or "rien trouvé"},
        {"nom": "Code d'activité (registre)", "valeur": f"{e.code_activite or '—'} {libelle or ''}".strip()},
        {"nom": "Type", "valeur": t.raison, "statut": t.statut.value, "regle": t.regle},
    ]
    familles = [f.valeur for f in faits if f.champ == "famille_produit"]
    if familles:
        indicateurs.append({"nom": "Familles de produits (site)", "valeur": " ; ".join(familles[:8])})

    regle = t.regle
    if ctx.demande.produit:
        codes = {}
        if ctx.cpv is not None:
            codes = await ctx.cpv.codes([ctx.demande.produit] + familles)
        cp = codes.get(ctx.demande.produit.strip())
        p = regle_produit((cp[0], cp[1]) if cp else None,
                          [(f, codes[f][0], codes[f][1]) for f in familles if f in codes])
        statuts.append(p.statut)
        raisons.append(p.raison)
        indicateurs.append({"nom": f"Produit recherché : {ctx.demande.produit}", "valeur": p.raison,
                            "statut": p.statut.value, "regle": p.regle})
        if p.statut == Statut.INFO_INSUFFISANTE:
            manque.append(p.raison)
        if cp:
            sources.append(SourceUtilisee(nom="Nomenclature CPV 2008 (TED)", url="https://ted.europa.eu/documents/d/ted/cpv_2008_xls"))
    statut = combiner(statuts)
    if statut != t.statut:
        regle = next(i["regle"] for i in indicateurs if i.get("statut") == statut.value)

    faits = await ctx.enregistrer_faits(faits)
    return ResultatEtape(
        etape=4, statut=statut, regle=regle, raisons=raisons, manque=manque, sources=sources,
        faits=faits, details={"indicateurs": indicateurs, "citations_rejetees": rejetes,
                              "nb_citations_rejetees": len(rejetes), "nb_faits_extraits": nb_extraits})
