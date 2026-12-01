"""Lanceur parallèle : étapes 3, 4 et 6 en même temps, puis 5 quand la 4 est finie.

Une étape en panne ou trop longue → INFORMATION INSUFFISANTE, sans bloquer les autres.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

from .modeles import ResultatEtape, Statut

log = logging.getLogger(__name__)


def resultat_panne(n: int, raison: str) -> ResultatEtape:
    return ResultatEtape(etape=n, statut=Statut.INFO_INSUFFISANTE, regle="R-PANNE",
                         raisons=[raison], manque=[raison])


async def lancer_paralleles(
    executer: Callable[[int], Awaitable[ResultatEtape]],
    deja_faites: set[int], delai_s: float,
    enregistrer: Callable[[ResultatEtape], Awaitable[None]],
) -> None:
    async def une(n: int) -> None:
        if n in deja_faites:
            return
        try:
            res = await asyncio.wait_for(executer(n), timeout=delai_s)
        except asyncio.TimeoutError:
            res = resultat_panne(n, f"étape trop longue (plus de {int(delai_s)} s)")
            await enregistrer(res)
        except Exception as e:  # une étape en panne n'arrête pas les autres
            log.exception("étape %s en panne", n)
            res = resultat_panne(n, f"étape en panne ({type(e).__name__})")
            await enregistrer(res)

    async def quatre_puis_cinq() -> None:
        await une(4)
        await une(5)

    await asyncio.gather(une(3), quatre_puis_cinq(), une(6))
