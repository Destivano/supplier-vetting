"""Assemblage des briques : orchestrateur, étapes, tâches de fond."""

from __future__ import annotations

import asyncio
import logging

from .assistant import construire_assistant
from .config import reglages
from .etapes.etape0_identite import entite_pour_candidat, etape0
from .etapes.etape1_existence import etape1
from .etapes.etape2_sanctions import etape2, reprise_sanctions
from .etapes.etape3_fraude import etape3
from .etapes.etape4_produits import etape4
from .etapes.etape5_solidite import etape5
from .etapes.etape6_evenements import etape6
from .extraction.cpv import RechercheCPV
from .orchestrateur import Orchestrateur
from .sources.sanctions_ue import ListeSanctions

log = logging.getLogger(__name__)


def construire_orchestrateur(depot, http, llm):
    etapes = {0: etape0, 1: etape1, 2: etape2, 3: etape3, 4: etape4, 5: etape5, 6: etape6}
    orch = Orchestrateur(depot, http, llm, etapes, entite_pour_candidat=entite_pour_candidat,
                         reprise_sanctions=reprise_sanctions,
                         sanctions=ListeSanctions(depot, http), cpv=RechercheCPV(depot),
                         delai_etape_s=reglages.delai_etape_s)
    return orch, construire_assistant(depot, llm)


async def _charger_sanctions(orch) -> None:
    try:
        await orch.sanctions.obtenir()
    except Exception:
        log.exception("liste UE non chargée au démarrage (nouvel essai à la première évaluation)")


def demarrer_taches_fond(services) -> list[asyncio.Task]:
    taches = [asyncio.create_task(_charger_sanctions(services.orchestrateur))]
    if reglages.charger_cpv:
        taches.append(asyncio.create_task(services.orchestrateur.cpv.charger()))
    else:
        services.orchestrateur.cpv.erreur = "désactivée (CHARGER_CPV=false)"
        services.orchestrateur.cpv.pret.set()
    return taches
