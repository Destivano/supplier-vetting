"""BODACC : annonces commerciales, procédures collectives (données ouvertes DILA)."""

from __future__ import annotations

import json

from ..modeles import ReponseBrute
from .client_http import ClientHTTP, cle_requete

URL = ("https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
       "annonces-commerciales/records")


async def procedures_collectives(http: ClientHTTP, siren: str) -> tuple[list[dict], ReponseBrute]:
    """Avis de procédure collective pour un SIREN, du plus récent au plus ancien."""
    params = {
        "where": f'registre like "{siren}" and familleavis="collective"',
        "order_by": "dateparution desc", "limit": 50,
    }
    rep = await http.obtenir("bodacc", cle_requete("collective", siren), URL, params=params)
    if rep.statut_http != 200:
        return [], rep
    avis = []
    for r in rep.json_contenu().get("results", []):
        jugement = r.get("jugement")
        if isinstance(jugement, str):
            try:
                jugement = json.loads(jugement)
            except ValueError:
                jugement = {"nature": jugement}
        jugement = jugement or {}
        avis.append({
            "date": r.get("dateparution"), "nature": jugement.get("nature") or "",
            "famille": jugement.get("famille") or "", "date_jugement": jugement.get("date"),
            "tribunal": r.get("tribunal"), "url": r.get("url_complete"),
        })
    return avis, rep
