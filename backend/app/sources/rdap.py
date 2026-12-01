"""RDAP : date de création d'un nom de domaine (rdap.org redirige vers le bon registre, ex. Afnic)."""

from __future__ import annotations

from ..modeles import ReponseBrute
from .client_http import ClientHTTP, cle_requete

SUFFIXES_DOUBLES = ("co.uk", "com.cn", "com.tr", "com.pl", "co.jp", "com.au", "com.br")


def domaine_enregistrable(domaine: str) -> str:
    """« entreprise.rexel.fr » → « rexel.fr » ; « shop.example.co.uk » → « example.co.uk »."""
    morceaux = domaine.lower().strip(".").split(".")
    n = 3 if ".".join(morceaux[-2:]) in SUFFIXES_DOUBLES else 2
    return ".".join(morceaux[-n:])


async def date_creation(http: ClientHTTP, domaine: str) -> tuple[str | None, ReponseBrute]:
    d = domaine_enregistrable(domaine)
    rep = await http.obtenir("rdap", cle_requete(d), f"https://rdap.org/domain/{d}",
                             entetes={"Accept": "application/rdap+json"})
    if rep.statut_http != 200:
        return None, rep
    for e in rep.json_contenu().get("events", []):
        if e.get("eventAction") == "registration":
            return (e.get("eventDate") or "")[:10] or None, rep
    return None, rep
