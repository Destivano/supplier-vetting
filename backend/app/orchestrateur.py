"""Orchestrateur : machine d'états d'une évaluation.

creee → identification → existence → sanctions → etapes_paralleles → synthese
      → en_attente_decision → decidee

Il applique les décisions du contrôle d'entrée (ARRÊT / PAUSE / CONTINUER) mais ne les calcule pas.
Après une pause, l'acheteur répond (table actions_acheteur) et l'évaluation reprend au même endroit :
les étapes déjà finies ne sont pas refaites.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import date
from typing import Awaitable, Callable

from .contexte import ContexteEvaluation
from .controle_entree import controle_entree
from .lanceur import lancer_paralleles
from .modeles import (
    Candidat, DemandeEvaluation, EntiteRetenue, Etat, ResultatEtape, Statut,
)
from .preuves import completer_preuves
from .projet_decision import projet_decision
from .regles import plafonner
from .synthese import synthese

log = logging.getLogger(__name__)

EtapeFn = Callable[[ContexteEvaluation], Awaitable[ResultatEtape]]
ETATS_ETAPES = {0: Etat.IDENTIFICATION, 1: Etat.EXISTENCE, 2: Etat.SANCTIONS}
PAUSES = {"identification": Etat.PAUSE_IDENTIFICATION, "existence": Etat.PAUSE_EXISTENCE,
          "sanctions": Etat.PAUSE_SANCTIONS}


class Orchestrateur:
    def __init__(self, depot, http, llm, etapes: dict[int, EtapeFn], *,
                 entite_pour_candidat=None, reprise_sanctions=None, cpv=None, sanctions=None,
                 delai_etape_s: float = 600, aujourdhui: Callable[[], date] | None = None):
        self.depot = depot
        self.http = http
        self.llm = llm
        self.etapes = etapes
        self.entite_pour_candidat = entite_pour_candidat
        self.reprise_sanctions = reprise_sanctions
        self.cpv = cpv
        self.sanctions = sanctions
        self.delai_etape_s = delai_etape_s
        self.aujourdhui = aujourdhui or date.today
        self.taches: dict[int, asyncio.Task] = {}

    # ------------------------------------------------------------------ lancement
    def lancer(self, evaluation_id: int) -> asyncio.Task:
        tache = asyncio.create_task(self._executer_protege(evaluation_id))
        self.taches[evaluation_id] = tache
        return tache

    async def _executer_protege(self, evaluation_id: int) -> None:
        try:
            await self.executer(evaluation_id)
        except Exception as e:
            log.exception("évaluation %s en erreur", evaluation_id)
            await self.depot.evaluation_maj(evaluation_id, etat=Etat.ERREUR,
                                            erreur=f"{type(e).__name__} : {e}")

    async def contexte(self, ev: dict) -> ContexteEvaluation:
        choix = {}
        for a in await self.depot.actions_lire(ev["id"]):
            if a.type == "choix_pause" and isinstance(a.valeur, dict):
                choix[a.valeur.get("pause")] = a.valeur
        return ContexteEvaluation(
            evaluation_id=ev["id"], demande=DemandeEvaluation(**ev["demande"]), depot=self.depot,
            http=self.http, llm=self.llm, aujourdhui=self.aujourdhui(), cpv=self.cpv,
            sanctions=self.sanctions,
            entite=EntiteRetenue(**ev["entite_retenue"]) if ev.get("entite_retenue") else None,
            plafond=Statut(ev["plafond"]) if ev.get("plafond") else None,
            resultats=await self.depot.resultats_lire(ev["id"]), choix=choix,
        )

    # ------------------------------------------------------------------ déroulé
    async def executer(self, evaluation_id: int) -> None:
        ev = await self.depot.evaluation_lire(evaluation_id)
        ctx = await self.contexte(ev)
        progression = dict(ev.get("progression") or {})

        async def marquer(n: int | str, etat: str) -> None:
            progression[str(n)] = etat
            await self.depot.evaluation_maj(evaluation_id, progression=progression)

        async def executer_etape(n: int) -> ResultatEtape:
            await marquer(n, "en cours")
            debut = time.monotonic()
            res = await self.etapes[n](ctx)
            res.duree_ms = int((time.monotonic() - debut) * 1000)
            await enregistrer(res)
            return res

        async def enregistrer(res: ResultatEtape) -> None:
            if res.etape >= 1 and ctx.plafond == Statut.DECLARE:
                avant = res.statut
                res.statut = plafonner(res.statut, ctx.plafond)
                if avant != res.statut:
                    res.raisons.append("plafond DÉCLARÉ appliqué : identité non vérifiable (étape 0)")
            completer_preuves(res)
            ctx.resultats[res.etape] = res
            await self.depot.resultat_ecrire(evaluation_id, res)
            await marquer(res.etape, "finie")

        # Étapes 0, 1 et 2 : l'une après l'autre, avec le contrôle d'entrée après chacune.
        for n in (0, 1, 2):
            if n not in self.etapes:
                break
            if n not in ctx.resultats:
                await self.depot.evaluation_maj(evaluation_id, etat=ETATS_ETAPES[n], pause=None)
                await executer_etape(n)
                if n == 0 and ctx.entite:
                    await self.depot.evaluation_maj(evaluation_id, entite_retenue=ctx.entite)
            await self._apres_reponse(ctx, n, enregistrer)
            decision = controle_entree(ctx.resultats, ctx.choix)
            if decision.decision == "PAUSE":
                await marquer(n, "en pause")
                await self.depot.evaluation_maj(
                    evaluation_id, etat=PAUSES[decision.type_pause],
                    pause={"type": decision.type_pause, "raison": decision.raison, "etape": n})
                return
            if decision.decision == "ARRET":
                await self._finir(ctx, arret={"raison": decision.raison, "etape": n})
                return
            if decision.plafond != ctx.plafond:
                ctx.plafond = decision.plafond
                await self.depot.evaluation_maj(evaluation_id, plafond=ctx.plafond.value if ctx.plafond else None)

        # Étapes 3 à 6 : jamais de pause ni d'arrêt.
        paralleles = {n for n in (3, 4, 5, 6) if n in self.etapes}
        if paralleles - set(ctx.resultats):
            await self.depot.evaluation_maj(evaluation_id, etat=Etat.ETAPES_PARALLELES, pause=None)
            await lancer_paralleles(executer_etape, set(ctx.resultats) | ({3, 4, 5, 6} - paralleles),
                                    self.delai_etape_s, enregistrer)
        await self._finir(ctx, arret=None)

    async def _apres_reponse(self, ctx: ContexteEvaluation, n: int, enregistrer) -> None:
        """Applique la réponse de l'acheteur à une pause (une seule fois)."""
        if n == 0:
            c = ctx.choix.get("identification")
            r0 = ctx.resultats.get(0)
            if (c and c.get("candidat") not in (None, "aucun") and ctx.entite is None
                    and r0 is not None and self.entite_pour_candidat):
                cand = next((Candidat(**x) for x in r0.details.get("candidats", [])
                             if f"{x['schema_id']}:{x['numero']}" == c["candidat"]), None)
                if cand is not None:
                    ctx.entite = await self.entite_pour_candidat(ctx, cand, r0)
                    r0.details["entite"] = ctx.entite.model_dump(mode="json")
                    r0.details["choix_acheteur"] = c["candidat"]
                    r0.raisons.append(f"candidat choisi par l'acheteur : {cand.nom_legal} "
                                      f"({cand.schema_id} {cand.numero}, niveau {cand.niveau})")
                    await self.depot.resultat_ecrire(ctx.evaluation_id, r0)
                    await self.depot.evaluation_maj(ctx.evaluation_id, entite_retenue=ctx.entite)
        elif n == 2:
            c = ctx.choix.get("sanctions")
            r2 = ctx.resultats.get(2)
            if (c and r2 is not None and "reponses_acheteur" not in r2.details
                    and self.reprise_sanctions):
                await enregistrer(self.reprise_sanctions(r2, c))

    async def _finir(self, ctx: ContexteEvaluation, arret: dict | None) -> None:
        await self.depot.evaluation_maj(ctx.evaluation_id, etat=Etat.SYNTHESE, pause=None)
        s = synthese(ctx.resultats, arret=arret, plafond=ctx.plafond)
        p = projet_decision(s)
        await self.depot.evaluation_maj(ctx.evaluation_id, synthese=s, projet=p, arret=arret,
                                        etat=Etat.EN_ATTENTE_DECISION)
