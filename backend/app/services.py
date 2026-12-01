"""Assemblage des briques : orchestrateur, étapes, tâches de fond."""

from __future__ import annotations

import asyncio

from .config import reglages
from .etapes.etape0_identite import entite_pour_candidat, etape0
from .orchestrateur import Orchestrateur


def construire_orchestrateur(depot, http, llm):
    etapes = {0: etape0}
    orch = Orchestrateur(depot, http, llm, etapes, entite_pour_candidat=entite_pour_candidat,
                         delai_etape_s=reglages.delai_etape_s)
    return orch, None


async def preparer_donnees(orch, depot, http, cpv: bool = True) -> None:
    """Données de référence (liste UE, CPV) : utilisé par l'outil en ligne de commande."""
    return None


def demarrer_taches_fond(services) -> list[asyncio.Task]:
    return []
