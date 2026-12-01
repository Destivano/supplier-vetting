"""Assemblage des briques : orchestrateur, étapes, tâches de fond."""

from __future__ import annotations

import asyncio
import logging

from .config import reglages
from .etapes.etape0_identite import entite_pour_candidat, etape0
from .etapes.etape1_existence import etape1
from .etapes.etape2_sanctions import etape2, reprise_sanctions
from .orchestrateur import Orchestrateur
from .sources.sanctions_ue import ListeSanctions

log = logging.getLogger(__name__)


def construire_orchestrateur(depot, http, llm):
    etapes = {0: etape0, 1: etape1, 2: etape2}
    orch = Orchestrateur(depot, http, llm, etapes, entite_pour_candidat=entite_pour_candidat,
                         reprise_sanctions=reprise_sanctions,
                         sanctions=ListeSanctions(depot, http),
                         delai_etape_s=reglages.delai_etape_s)
    return orch, None


async def preparer_donnees(orch, depot, http, cpv: bool = True) -> None:
    """Données de référence (liste UE, CPV) : utilisé par l'outil en ligne de commande."""
    return None


async def _charger_sanctions(orch) -> None:
    try:
        await orch.sanctions.obtenir()
    except Exception:
        log.exception("liste UE non chargée au démarrage (nouvel essai à la première évaluation)")


def demarrer_taches_fond(services) -> list[asyncio.Task]:
    return [asyncio.create_task(_charger_sanctions(services.orchestrateur))]
