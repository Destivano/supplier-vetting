"""Moteur de recherche web (Tavily). Isolé ici : changer de fournisseur ne touche que ce fichier."""

from __future__ import annotations

from ..config import reglages
from ..extraction.texte import domaine
from ..modeles import ReponseBrute
from .client_http import ClientHTTP, SourceIndisponible, cle_requete

URL_TAVILY = "https://api.tavily.com/search"

# Annuaires et places de marché : jamais retenus comme « site du fournisseur ».
ANNUAIRES = (
    "societe.com", "pappers.fr", "kompass", "linkedin.", "facebook.", "verif.com", "infogreffe",
    "manageo", "annuaire-entreprises.data.gouv.fr", "societeinfo", "corporama", "dnb.com",
    "bloomberg.", "zoominfo", "made-in-china.com", "alibaba.", "indiamart", "europages",
    "wikipedia.", "youtube.", "twitter.", "x.com", "instagram.", "glassdoor", "indeed.",
    "rocketreach", "crunchbase", "opencorporates", "northdata", "rejestr.io", "krs-online",
    "aleo.com", "emis.com", "finder.fi", "asiakastieto", "kauppalehti", "firmenwissen",
    "amazon.", "ebay.", "pagesjaunes", "lefigaro.fr/societes", "score3", "ellisphere",
    "infonet.fr", "dataprospects", "b-reputation", "pappers.", "trustpilot", "tiktok.",
    "panjiva", "importgenius", "volza", "dun-bradstreet", "companieshouse", "find-and-update",
    "yellowpages", "tradeindia", "globalsources", "ec21.", "tradekey", "exportersindia",
    "bizapedia", "owler", "lusha", "apollo.io", "signalhire", "datanyze", "pitchbook",
    "creditsafe", "firmy.net", "panoramafirm", "oferteo", "biznes.gov.pl", "ytj.fi",
    "vainu", "fonecta", "tracxn", "dealroom", "kompass", "theorg.com", "cbinsights", "leadiq", "contactout", "welcometothejungle", "hellowork", "jobteaser",
    "monster.", "apec.fr", "indeed", "findwords", "nears.me", "prospeo", "societe.ninja",
    "lagazettefrance", "tavily.com", "luottoriskit", "bizraport", "aeroleads", "dexteragent",
    "justapedia", "bonwaygroup", "go4worldbusiness", "tendata", "infoveriti", "rekvizitai", "companyhouse", "entreprises.lefigaro", "annuaire", "verif.", "infobel", "cylex",
)


def est_annuaire(url: str) -> bool:
    u = url.lower()
    return any(a in u for a in ANNUAIRES)


async def rechercher(http: ClientHTTP, requete: str, max_resultats: int = 5,
                     contenu_brut: bool = False,
                     domaines: list[str] | None = None) -> tuple[list[dict], ReponseBrute]:
    """Renvoie les résultats [{url, title, content, raw_content?}] et la réponse brute."""
    if not reglages.search_api_key:
        raise SourceIndisponible("recherche_web", "SEARCH_API_KEY manquante")
    corps = {"query": requete, "max_results": max_resultats, "search_depth": "basic",
             "include_raw_content": "text" if contenu_brut else False}
    if domaines:
        corps["include_domains"] = [d.split("/")[0] for d in domaines]
    rep = await http.obtenir(
        "recherche_web", cle_requete(requete, max_resultats, contenu_brut, *(domaines or [])), URL_TAVILY,
        methode="POST", corps=corps,
        entetes={"Authorization": f"Bearer {reglages.search_api_key}"}, accepter_404=False)
    resultats = rep.json_contenu().get("results", []) if rep.statut_http == 200 else []
    return resultats, rep


def sites_candidats(resultats: list[dict], maximum: int = 5) -> tuple[list[str], list[dict]]:
    """Sépare les sites possibles (un par domaine) des annuaires."""
    sites, annuaires, domaines = [], [], set()
    for r in resultats:
        url = r.get("url") or ""
        if not url:
            continue
        if est_annuaire(url):
            annuaires.append(r)
            continue
        d = domaine(url)
        if d and d not in domaines and len(sites) < maximum:
            domaines.add(d)
            sites.append(url)
    return sites, annuaires
