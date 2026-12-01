"""RappelConso (données ouvertes, France) : fichier complet téléchargé une fois par jour."""

from __future__ import annotations

import csv
import io

from ..extraction.normaliseur import normaliser_nom
from ..modeles import ReponseBrute
from .client_http import ClientHTTP

URL = ("https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/rappelconso-v2-gtin-espaces/"
       "exports/csv?select=numero_fiche,date_publication,libelle,marque_produit,categorie_produit,"
       "motif_rappel,lien_vers_la_fiche_rappel&delimiter=%3B")


async def telecharger(http: ClientHTTP) -> ReponseBrute:
    return await http.obtenir("rappelconso", "fichier_complet", URL, accepter_404=False)


def chercher(contenu: str, noms: list[str]) -> list[dict]:
    """Rappels dont la marque est le nom du fournisseur (après normalisation)."""
    cibles = {normaliser_nom(n) for n in noms if len(normaliser_nom(n)) >= 3}
    res = []
    for r in csv.DictReader(io.StringIO(contenu.lstrip("﻿")), delimiter=";"):
        if normaliser_nom(r.get("marque_produit")) in cibles:
            res.append({"date": (r.get("date_publication") or "")[:10], "libelle": r.get("libelle"),
                        "marque": r.get("marque_produit"), "motif": r.get("motif_rappel"),
                        "url": r.get("lien_vers_la_fiche_rappel")})
    return res
