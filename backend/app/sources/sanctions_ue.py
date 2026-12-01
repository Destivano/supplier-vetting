"""Liste consolidée UE des sanctions financières.

Téléchargée une fois par jour (cache 24 h), normalisée une seule fois et rangée dans
liste_sanctions. Si le téléchargement échoue, on garde la liste précédente et sa date.
"""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import time

from ..config import reglages
from ..extraction.normaliseur import normaliser_nom
from ..modeles import ReponseBrute, SourceUtilisee
from .client_http import ClientHTTP, SourceIndisponible

log = logging.getLogger(__name__)


def lire_csv(texte: str) -> tuple[str | None, list[dict]]:
    """CSV de la liste UE → (date de la liste, entrées regroupées par entité)."""
    csv.field_size_limit(10**8)
    lecteur = csv.DictReader(io.StringIO(texte.lstrip("﻿")), delimiter=";")
    entites: dict[str, dict] = {}
    date_liste = None
    for r in lecteur:
        date_liste = date_liste or r.get("fileGenerationDate")
        eid = r.get("Entity_LogicalId")
        if not eid:
            continue
        e = entites.setdefault(eid, {
            "entree_id": eid, "type_sujet": r.get("Entity_SubjectType_ClassificationCode"),
            "reference": r.get("Entity_EU_ReferenceNumber"),
            "reglement": " ".join(x for x in (r.get("Entity_Regulation_NumberTitle"),
                                              r.get("Entity_Regulation_Programme")) if x),
            "alias": [], "naissance": [], "nationalite": [],
        })
        nom = (r.get("NameAlias_WholeName") or "").strip()
        if nom and nom not in [a["nom"] for a in e["alias"]]:
            e["alias"].append({"nom": nom, "nom_normalise": normaliser_nom(nom)})
        naissance = r.get("BirthDate_BirthDate") or r.get("BirthDate_Year")
        if naissance and naissance not in e["naissance"]:
            e["naissance"].append(naissance)
        nat = r.get("Citizenship_CountryDescription")
        if nat and nat not in e["nationalite"]:
            e["nationalite"].append(nat)
    entrees = []
    for e in entites.values():
        if not e["alias"]:
            continue
        e["nom"] = e["alias"][0]["nom"]
        e["nom_normalise"] = e["alias"][0]["nom_normalise"]
        entrees.append(e)
    return date_liste, entrees


class ListeSanctions:
    """Chargeur partagé par toutes les évaluations (une seule normalisation par jour)."""

    def __init__(self, depot, http: ClientHTTP, url: str | None = None):
        self.depot = depot
        self.http = http
        self.url = url or reglages.sanctions_url
        self.date_liste: str | None = None
        self.entrees: list[dict] = []
        self.source: SourceUtilisee | None = None
        self._hash: str | None = None
        self._charge_le: float = 0.0
        self._verrou = asyncio.Lock()

    async def obtenir(self) -> tuple[str, list[dict], SourceUtilisee]:
        async with self._verrou:
            if self.entrees and time.monotonic() - self._charge_le < 3600:
                return self.date_liste, self.entrees, self.source  # déjà en mémoire
            try:
                rep: ReponseBrute = await self.http.obtenir(
                    "sanctions_ue", "liste_consolidee", self.url, essais=3, accepter_404=False)
            except SourceIndisponible as e:
                if not self.entrees:
                    date_liste, entrees = await self.depot.sanctions_lire()
                    if not entrees:
                        raise
                    self.date_liste, self.entrees = date_liste, entrees
                    self.source = SourceUtilisee(nom="Liste consolidée UE (liste précédente)",
                                                 url=self.url, perimee=True, erreur=e.raison)
                return self.date_liste, self.entrees, self.source
            if rep.hash != self._hash:
                date_liste, entrees = await asyncio.to_thread(lire_csv, rep.contenu)
                if entrees:
                    self.date_liste, self.entrees, self._hash = date_liste, entrees, rep.hash
                    await self.depot.sanctions_remplacer(date_liste, entrees)
                    log.info("liste UE du %s : %s entrées", date_liste, len(entrees))
            self.source = rep.source_utilisee("Liste consolidée UE des sanctions financières")
            self._charge_le = time.monotonic()
            return self.date_liste, self.entrees, self.source
