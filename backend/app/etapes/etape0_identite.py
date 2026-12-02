"""Étape 0 · Identité : de quelle entreprise exacte parle-t-on ?

Sources : registre du pays, GLEIF, site du fournisseur (moteur de recherche + mentions légales).
"""

from __future__ import annotations

import asyncio
import re

from ..config import reglages
from ..contexte import ContexteEvaluation
from ..extraction.normaliseur import nom_present, normaliser_nom
from ..extraction.texte import (
    CHEMINS_LEGAUX_PAR_DEFAUT, MOTS_LIENS_LEGAUX, choisir_liens, domaine, liens, passages, url_accueil,
)
from ..modeles import (
    NOMS_PAYS, Candidat, EntiteRetenue, FaitVerifie, Preuve, ResultatEtape, SourceUtilisee, Statut,
)
from ..preuves import LecteurPreuves, lien_officiel, preuve_de_fait, preuves_dump
from ..regles.etape0 import FaitsSite, faits_site, niveau_candidat, numeros_tiers, similarite_nom, statut_etape0
from ..sources import gleif, site as site_web
from ..sources.client_http import SourceIndisponible
from ..sources.rdap import domaine_enregistrable
from ..sources.recherche_web import rechercher, sites_candidats
from . import extraire_et_verifier
from .registres import REGISTRES, registre_pour

VERSION_PROMPT = "e0-v1"
CONSIGNE = """Informations à extraire, sur l'entreprise qui édite le site (pas l'hébergeur, pas l'agence web) :
- nom_legal : dénomination sociale exacte
- siren, siret, rcs, tva (numéro de TVA intracommunautaire), krs, nip, regon, y_tunnus : identifiants officiels, tels qu'écrits
- adresse : adresse du siège ; code_postal ; ville
Une entrée par information trouvée."""
MOTS_UTILES = ["siren", "siret", "rcs", "r.c.s", "tva", "vat", "krs", "nip", "regon", "y-tunnus",
               "business id", "capital", "siège", "siege", "registered", "sp. z o.o", " oy",
               "société", "company", "ltd", "adresse", "address", "publication", "éditeur",
               "editeur", "responsable", "directeur", "impressum", "geschäftsführer"]
MOTIF_IDENTIFIANT = re.compile(
    r"siren|siret|r\.?c\.?s|tva|vat|krs|nip|regon|y-tunnus|business id|\d{3}\s?\d{3}\s?\d{3}", re.I)
MAX_D = 8
def nom_trop_court(e: SourceIndisponible) -> bool:
    """Le registre français refuse le nom (HTTP 400 « 3 caractères minimum ») : ce n'est pas une panne."""
    return e.statut_http == 400 and "3 caractères minimum" in (e.corps or "")


async def analyser_site(ctx: ContexteEvaluation, url: str) -> dict:
    """Télécharge l'accueil et les mentions légales, puis LLM + vérificateur."""
    info = {"url": url_accueil(url), "domaine": domaine(url), "pages": [], "faits": [],
            "rejetes": [], "sources": [], "nom_present": False, "erreur": None, "erreur_llm": None}
    accueil = await site_web.telecharger(ctx.http, info["url"])
    if accueil is None and url_accueil(url) != url:
        accueil = await site_web.telecharger(ctx.http, url)
    if accueil is None:
        info["erreur"] = "site inaccessible"
        info["sources"].append(SourceUtilisee(nom="site", url=info["url"], erreur="inaccessible"))
        return info
    info["sources"].append(accueil.source_utilisee("site (accueil)"))
    info["domaine_final"] = domaine(accueil.url)
    reps = [accueil]
    legaux = choisir_liens(liens(accueil.contenu, accueil.url), MOTS_LIENS_LEGAUX, 2)
    if not legaux:
        # Dernier recours : chemins classiques des mentions légales.
        legaux = [info["url"] + c for c in CHEMINS_LEGAUX_PAR_DEFAUT[:2]]
    for lien in legaux:
        rep = await site_web.telecharger(ctx.http, lien)
        if rep is not None:
            reps.append(rep)
            info["sources"].append(rep.source_utilisee("site (mentions légales)"))
    noms = [ctx.demande.nom]
    pages = []
    for r in reps:
        if r is accueil:
            # Accueil : tout le texte, car l'identifiant est souvent dans le pied de page.
            p = site_web.texte_page(r, complet=True)
        else:
            # Mentions légales : le texte principal suffit et reste court.
            p = site_web.texte_page(r, complet=False)
            if p is None or len(p.texte) < 200:
                p = site_web.texte_page(r, complet=True)
        if p:
            pages.append(p)
    info["nom_present"] = any(nom_present(n, p.texte) for p in pages for n in noms) or (
        normaliser_nom(ctx.demande.nom).replace(" ", "") in (info["domaine"] or "").replace("-", ""))
    # Mentions légales d'abord : au plus 2 appels LLM par site.
    pages = sorted(pages, key=lambda p: p.url.rstrip("/") == accueil.url.rstrip("/"))[:2]
    for page in pages:
        est_accueil = page.url.rstrip("/") == accueil.url.rstrip("/")
        if est_accueil and not MOTIF_IDENTIFIANT.search(page.texte):
            continue  # les pages de mentions légales sont toujours lues
        reduite = site_web.reduire(page, passages(page.texte, MOTS_UTILES,
                                                  reglages.llm_max_caracteres))
        gardes, rejetes, erreur = await extraire_et_verifier(
            ctx, consigne=CONSIGNE, version_prompt=VERSION_PROMPT, page=reduite, etape=0)
        if erreur:
            info["erreur_llm"] = f"{page.url} lue sans faits (LLM : {erreur})"
        info["faits"].extend(gardes)
        info["rejetes"].extend(rejetes)
        info["pages"].append(page.url)
        if any(f.champ.lower() in ("siren", "siret", "rcs", "krs", "nip", "y_tunnus") for f in gardes):
            break
    return info


def _site_resume(info: dict, fs: FaitsSite) -> dict:
    return {
        "url": info["url"], "domaine": info["domaine"], "pages_lues": info["pages"],
        "nom_present": info["nom_present"], "erreur": info["erreur"],
        "identifiants": [{"schema": i.schema_id, "numero": i.numero, "valide": i.valide,
                          "citation": i.citation, "url": i.url} for i in fs.identifiants],
        "nom_legal": fs.nom_legal, "code_postal": fs.code_postal, "ville": fs.ville,
        "adresse": fs.adresse,
    }


async def etape0(ctx: ContexteEvaluation) -> ResultatEtape:
    d = ctx.demande
    sources: list[SourceUtilisee] = []
    manque: list[str] = []

    # 1. Recherche web : « nom » et « nom + pays », 5 premiers résultats.
    resultats_web: list[dict] = []
    requetes = [d.nom] + ([f"{d.nom} {NOMS_PAYS.get(d.pays, d.pays)}"] if d.pays != "inconnu" else [])
    for q in requetes:
        try:
            res, rep = await rechercher(ctx.http, q, 5)
            resultats_web += res
            sources.append(rep.source_utilisee(f"recherche web « {q} »"))
        except SourceIndisponible as e:
            sources.append(SourceUtilisee(nom=f"recherche web « {q} »", url="", erreur=e.raison))
            manque.append(f"recherche web indisponible ({e.raison})")
    sites_trouves, annuaires = sites_candidats(resultats_web, 5)
    urls_sites = [url_accueil(d.site)] if d.site else sites_trouves

    # 2. Sites : mentions légales → LLM → vérificateur.
    infos = await asyncio.gather(*(analyser_site(ctx, u) for u in urls_sites))
    sites_faits: list[FaitsSite] = []
    faits: list[FaitVerifie] = []
    rejetes: list[dict] = []
    resumes_sites = []
    domaines_finals = set()
    for info in infos:
        final = info.get("domaine_final")
        if final and final in domaines_finals:
            continue  # même site après redirection (ex. etn.fr → etngroup.com)
        domaines_finals.add(final)
        fs = faits_site(info["url"], info["faits"], d.nom)
        sites_faits.append(fs)
        faits += info["faits"]
        rejetes += info["rejetes"]
        sources += info["sources"]
        resumes_sites.append(_site_resume(info, fs))
        if info["erreur_llm"]:
            manque.append(info["erreur_llm"])
    numeros_invalides = sorted({f"{i.schema_id} {i.numero} ({s.url})" for s in sites_faits
                                for i in s.identifiants if not i.valide})

    # 3. Registre du pays.
    code_registre = registre_pour(d.pays, sites_faits)
    candidats: list[Candidat] = []
    tiers_registre: set[str] = set()
    registre_accessible = code_registre is not None
    nom_court = False
    if code_registre:
        registre = REGISTRES[code_registre]
        try:
            trouves, srcs, notes, tiers_registre = await registre.candidats(ctx, d.nom, sites_faits)
            candidats = trouves
            sources += srcs
            manque += notes
        except SourceIndisponible as e:
            if nom_trop_court(e):  # le registre répond, mais refuse le nom : ce n'est pas une panne
                nom_court = True
                sources.append(SourceUtilisee(nom=registre.nom, url="", statut_http=400,
                                              erreur="nom refusé : 3 lettres minimum par mot"))
            else:
                sources.append(SourceUtilisee(nom=registre.nom, url="", erreur=e.raison))
                registre_accessible = False
                manque.append(f"{registre.nom} indisponible ({e.raison})")
    else:
        manque.append(f"pas de registre officiel accessible pour le pays « {NOMS_PAYS.get(d.pays, d.pays)} »")

    # 4. Résolution d'entité : niveau de preuve A–D.
    textes_tiers = [f"{r.get('url', '')} {r.get('title', '')} {r.get('content', '')}" for r in annuaires]
    tiers = (numeros_tiers(textes_tiers, candidats[0].schema_id) if candidats else set()) | tiers_registre
    gardes: list[Candidat] = []
    for c in candidats:
        niveau, raisons, site_lien = niveau_candidat(c, sites_faits, tiers, d.nom)
        if niveau:
            gardes.append(c.model_copy(update={"niveau": niveau, "raisons": raisons, "site": site_lien}))
    forts = [c for c in gardes if c.niveau in ("A", "B", "C")]
    faibles = [c for c in gardes if c.niveau == "D"]
    if any(c.actif for c in faibles):
        faibles = [c for c in faibles if c.actif]
    # À ressemblance égale, les plus grandes entreprises d'abord (un acheteur industriel
    # cherche rarement une micro-entreprise homonyme).
    taille = {"GE": 3, "ETI": 2, "PME": 1}
    faibles.sort(key=lambda c: (-similarite_nom(d.nom, c.nom_legal), -taille.get(c.categorie, 0),
                                -(c.nb_etablissements or 0)))
    gardes = forts + faibles[:MAX_D]
    gardes = await preuves_candidats(ctx, gardes, faits)

    # 5. GLEIF (LEI) : trace et société mère.
    gleif_records = []
    try:
        gleif_records, rep_g = await gleif.chercher(ctx.http, d.nom, d.pays)
        sources.append(rep_g.source_utilisee("GLEIF (recherche par nom)"))
    except SourceIndisponible as e:
        sources.append(SourceUtilisee(nom="GLEIF", url=gleif.URL, erreur=e.raison))
    gleif_proches = [gleif.resume(r) for r in gleif_records
                     if similarite_nom(d.nom, gleif.resume(r)["nom"] or "") >= 85]

    # 6. Traces (pour NON VÉRIFIABLE / INTROUVABLE).
    traces = [f"site {s['url']}" for s in resumes_sites if s["nom_present"] or s["identifiants"]]
    traces += [f"GLEIF {g['nom']} (LEI {g['lei']})" for g in gleif_proches]

    concl = statut_etape0(gardes, registre_accessible, traces, numeros_invalides, nom_trop_court=nom_court)

    details = {
        "registre": REGISTRES[code_registre].nom if code_registre else None,
        "candidats": [c.model_dump(mode="json") for c in gardes],
        "sites": resumes_sites,
        "annuaires_ecartes": [r.get("url") for r in annuaires],
        "gleif": gleif_proches,
        "citations_rejetees": rejetes,
        "nb_citations_rejetees": len(rejetes),
        "nb_faits_extraits": len(faits) + len(rejetes),
    }
    faits = await ctx.enregistrer_faits(faits)
    res = ResultatEtape(etape=0, statut=concl.statut, regle=concl.regle, raisons=concl.raisons,
                        manque=sorted(set(manque + concl.manque)), sources=sources, faits=faits,
                        details=details)

    if concl.statut == Statut.IDENTIFIE:
        ctx.entite = await entite_pour_candidat(ctx, concl.retenu, res)
    elif concl.statut == Statut.NON_VERIFIABLE:
        ctx.entite = entite_non_verifiable(ctx, res)
        res.details["indicateurs"] = await indicateurs_entite(ctx, ctx.entite, res)
    if ctx.entite:
        res.details["entite"] = ctx.entite.model_dump(mode="json")
    return res


async def entite_pour_candidat(ctx: ContexteEvaluation, candidat: Candidat,
                               res0: ResultatEtape) -> EntiteRetenue:
    """EntiteRetenue complète pour un candidat (retenu par la règle ou choisi par l'acheteur)."""
    registre = REGISTRES[{"siren": "FR", "krs": "PL", "ytunnus": "FI"}[candidat.schema_id]]
    site = candidat.site
    if not site:
        # Pas de lien prouvé : site donné par l'acheteur, sinon site dont le domaine porte le nom.
        site = url_accueil(ctx.demande.site) if ctx.demande.site else site_par_nom(res0, ctx.demande.nom)
        if site and not ctx.demande.site:
            res0.raisons.append(f"site retenu par son nom de domaine, sans preuve de lien : {site}")
    entite, srcs = await registre.entite(ctx, candidat, site=site, domaine=domaine(site))
    res0.sources += srcs
    # GLEIF : LEI et société mère.
    try:
        records, rep = await gleif.chercher(ctx.http, entite.nom_legal, entite.pays)
        res0.sources.append(rep.source_utilisee("GLEIF (nom légal)"))
        rec = gleif.correspondance(records, entite.numero)
        if rec:
            entite.lei = rec["attributes"]["lei"]
            entite.societe_mere, srcs = await gleif.societes_meres(ctx.http, entite.lei)
            res0.sources += srcs
    except SourceIndisponible as e:
        res0.sources.append(SourceUtilisee(nom="GLEIF", url=gleif.URL, erreur=e.raison))
    res0.details["indicateurs"] = await indicateurs_entite(ctx, entite, res0)
    return entite


# ---------------------------------------------------------------------------
# Preuves : chaque ligne renvoie au champ du registre ou à la phrase du site.
# ---------------------------------------------------------------------------

CHAMPS_IDENTIFIANTS = ("siren", "siret", "rcs", "tva", "krs", "nip", "regon", "y_tunnus")


def _chiffres(s: str | None) -> str:
    return re.sub(r"\D", "", s or "")


def fait_identifiant(faits: list[FaitVerifie], numero: str | None) -> FaitVerifie | None:
    """Fait lu sur un site qui contient ce numéro (SIREN dans un SIRET ou une TVA, KRS…)."""
    n = _chiffres(numero)
    if not n:
        return None
    return next((f for f in faits if f.champ.lower() in CHAMPS_IDENTIFIANTS and n in _chiffres(f.valeur)), None)


async def preuves_candidats(ctx: ContexteEvaluation, candidats: list[Candidat],
                            faits: list[FaitVerifie]) -> list[Candidat]:
    """Chaque candidat : son champ dans la réponse du registre, et la phrase du site (niveaux A, B)."""
    lecteur = LecteurPreuves(ctx.depot)
    res = []
    for c in candidats:
        preuves = [await lecteur.champ(c.source_cache_id, None, c.numero,
                                       lien=lien_officiel(c.schema_id, c.numero),
                                       libelle=f"registre : {c.schema_id.upper()} {c.numero}")]
        f = fait_identifiant(faits, c.numero) if c.niveau in ("A", "B") else None
        if f:
            preuves.append(preuve_de_fait(f, "numéro lu sur le site"))
        elif c.niveau == "B" and c.site:
            f = next((x for x in faits if x.champ.lower() == "nom_legal"
                      and x.url.startswith(c.site.rstrip("/"))), None)
            if f:
                preuves.append(preuve_de_fait(f, "nom légal lu sur le site"))
        res.append(c.model_copy(update={"preuves": [p for p in preuves if p]}))
    return res


def _source(res0: ResultatEtape, debut: str, url: str | None = None) -> SourceUtilisee | None:
    """Source enregistrée dont le nom commence par `debut` ; avec une URL : même adresse, sinon même
    domaine (le site peut rediriger : etngroup.com → etngroup.com/fr/)."""
    def ok(s, meme_adresse):
        if not (s.nom.startswith(debut) and s.source_cache_id):
            return False
        if url is None:
            return True
        return s.url.rstrip("/") == url.rstrip("/") if meme_adresse else domaine(s.url) == domaine(url)
    return next((s for s in res0.sources if ok(s, True)), None) or next((s for s in res0.sources if ok(s, False)), None)


def _gleif(lei: str | None) -> str | None:
    return f"https://search.gleif.org/#/record/{lei}" if lei else None


async def indicateurs_entite(ctx: ContexteEvaluation, e: EntiteRetenue, res0: ResultatEtape) -> list[dict]:
    """Lignes de l'entité retenue, chacune avec sa preuve (registre, site, GLEIF)."""
    lecteur = LecteurPreuves(ctx.depot)
    faits = res0.faits
    lignes: list[dict] = []
    schema = (e.schema_id or "").upper()
    lien = lien_officiel(e.schema_id, e.numero)
    if e.source_registre_id and e.numero:
        dans = await lecteur.dans_resultat(e.source_registre_id, None, e.numero)
        p_num = await lecteur.champ(e.source_registre_id, None, e.numero, lien=lien,
                                    libelle=f"{schema} dans le registre")
        p_nom = await lecteur.champ(e.source_registre_id, None, e.nom_legal, dans=dans, lien=lien,
                                    libelle="nom légal dans le registre")
        lignes.append({"nom": "Entité retenue (registre)", "valeur": f"{e.nom_legal} ({schema} {e.numero})",
                       "preuves": preuves_dump(p_num, p_nom)})
        if e.adresse or e.code_postal:
            p_adr = await lecteur.champ(e.source_registre_id, None, e.adresse, dans=dans, lien=lien,
                                        libelle="adresse dans le registre")
            if p_adr and not p_adr.champ_json and e.code_postal:
                p_adr = await lecteur.champ(e.source_registre_id, None, e.code_postal, dans=dans, lien=lien,
                                            libelle="code postal dans le registre")
            lignes.append({"nom": "Adresse du siège (registre)", "valeur": e.adresse or e.code_postal,
                           "preuves": preuves_dump(p_adr)})
    f_id = fait_identifiant(faits, e.numero)
    if f_id:
        lignes.append({"nom": "Identifiant lu sur le site", "valeur": f"{f_id.champ.upper()} {f_id.valeur}",
                       "preuves": preuves_dump(preuve_de_fait(f_id))})
    site_faits = [f for f in faits if e.site and f.url.startswith(e.site.rstrip("/"))] or faits
    for champ, nom in (("nom_legal", "Nom légal lu sur le site"), ("adresse", "Adresse lue sur le site")):
        f = next((x for x in site_faits if x.champ.lower() == champ), None)
        if f:
            lignes.append({"nom": nom, "valeur": f.valeur, "preuves": preuves_dump(preuve_de_fait(f))})
    if e.site:
        s = _source(res0, "site (accueil)", e.site) or _source(res0, "site", e.site)
        p_site = (Preuve(source_cache_id=s.source_cache_id, url=s.url, recupere_le=s.recupere_le, ouvrir=e.site)
                  if s else Preuve(url=e.site, ouvrir=e.site))
        lignes.append({"nom": "Site retenu", "valeur": e.site, "preuves": preuves_dump(p_site)})
    if e.numero:
        # Ligne calculée : elle renvoie aux preuves des valeurs utilisées.
        renvois = [Preuve(**p) for p in (lignes[0]["preuves"][:1] if lignes else [])]
        if f_id:
            renvois.append(preuve_de_fait(f_id, "numéro lu sur le site"))
        lignes.append({"nom": "Niveau de preuve", "valeur": e.niveau_preuve or "aucun (choix de l'acheteur)",
                       "preuves": preuves_dump(*renvois)})
    if e.lei:
        s = _source(res0, "GLEIF (nom légal)") or _source(res0, "GLEIF")
        p = await lecteur.champ(s.source_cache_id if s else None, "lei", e.lei, lien=_gleif(e.lei),
                                libelle="LEI dans GLEIF")
        lignes.append({"nom": "LEI (GLEIF)", "valeur": e.lei, "preuves": preuves_dump(p)})
    for m in e.societe_mere:
        s = next((x for x in res0.sources if x.nom.startswith("GLEIF (parent") and x.source_cache_id
                  and (m.get("relation") or "").split(" et ")[0] in x.nom), None)
        p = await lecteur.champ(s.source_cache_id if s else None, None, m.get("nom"), lien=_gleif(m.get("lei")),
                                libelle="société mère dans GLEIF")
        lignes.append({"nom": f"Société mère ({m.get('relation')})", "valeur": f"{m.get('nom')} ({m.get('pays')})",
                       "preuves": preuves_dump(p)})
    if not e.numero:  # NON VÉRIFIABLE : la trace GLEIF, s'il y en a une
        g = (res0.details.get("gleif") or [None])[0]
        if g:
            s = _source(res0, "GLEIF")
            p = await lecteur.champ(s.source_cache_id if s else None, "lei", g["lei"], lien=_gleif(g["lei"]),
                                    libelle="trace GLEIF")
            lignes.append({"nom": "Trace GLEIF", "valeur": f"{g['nom']} (LEI {g['lei']})", "preuves": preuves_dump(p)})
    return lignes


def site_par_nom(res0: ResultatEtape, nom: str) -> str | None:
    """Premier site trouvé dont le domaine principal contient le nom (« new.abb.com » pour ABB,
    mais pas « abb.bonwaygroup.com »)."""
    n = normaliser_nom(nom).replace(" ", "")
    for s in res0.details.get("sites", []):
        if s.get("erreur") or not s.get("domaine"):
            continue
        principal = domaine_enregistrable(s["domaine"]).split(".")[0].replace("-", "")
        if len(n) >= 3 and n in principal:
            return s["url"]
    return None


def entite_non_verifiable(ctx: ContexteEvaluation, res0: ResultatEtape) -> EntiteRetenue:
    """Pas de preuve officielle : on garde le nom demandé et le site qui le mentionne."""
    d = ctx.demande
    site = None
    if d.site:
        site = url_accueil(d.site)
    else:
        for s in res0.details.get("sites", []):
            if s["nom_present"] and not s["erreur"]:
                site = s["url"]
                break
    s_info = next((s for s in res0.details.get("sites", []) if s["url"] == site), {})
    gleif_info = (res0.details.get("gleif") or [None])[0]
    return EntiteRetenue(
        cle=f"{d.pays.lower()}:nom:{normaliser_nom(d.nom).replace(' ', '-')}", pays=d.pays,
        nom_legal=s_info.get("nom_legal") or d.nom, adresse=s_info.get("adresse") or "",
        code_postal=s_info.get("code_postal") or "", ville=s_info.get("ville") or "",
        site=site, domaine=domaine(site), niveau_preuve=None, plafond=Statut.DECLARE,
        lei=gleif_info["lei"] if gleif_info else None,
    )
