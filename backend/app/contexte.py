"""Contexte partagé par les étapes d'une évaluation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .modeles import DemandeEvaluation, EntiteRetenue, FaitVerifie, ResultatEtape, Statut


@dataclass
class ContexteEvaluation:
    evaluation_id: int
    demande: DemandeEvaluation
    depot: Any
    http: Any
    llm: Any
    aujourdhui: date
    cpv: Any = None  # recherche CPV (embeddings + pgvector)
    sanctions: Any = None  # chargeur de la liste UE
    entite: EntiteRetenue | None = None
    plafond: Statut | None = None
    resultats: dict[int, ResultatEtape] = field(default_factory=dict)
    choix: dict = field(default_factory=dict)

    async def enregistrer_faits(self, faits: list[FaitVerifie]) -> list[FaitVerifie]:
        """Écrit les faits vérifiés dans la table faits et renvoie les faits avec leur id."""
        if not faits:
            return []
        ids = await self.depot.faits_ecrire(self.evaluation_id, faits)
        return [f.model_copy(update={"id": i}) for f, i in zip(faits, ids)]
