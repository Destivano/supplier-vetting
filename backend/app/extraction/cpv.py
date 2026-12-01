"""Recherche CPV : donne un code CPV à un texte (embeddings multilingues locaux + pgvector).

Les ~9 450 libellés CPV sont transformés en vecteurs une seule fois et rangés dans la table cpv.
Les vecteurs des textes (familles de produits, produit recherché) sont gardés par texte.
"""

from __future__ import annotations

import asyncio
import logging

from ..config import reglages
from ..referentiels import lignes_cpv

log = logging.getLogger(__name__)


class RechercheCPV:
    def __init__(self, depot, modele: str | None = None):
        self.depot = depot
        self.nom_modele = modele or reglages.modele_embeddings
        self._modele = None
        self.pret = asyncio.Event()
        self.erreur: str | None = None

    def _charger_modele(self):
        if self._modele is None:
            from fastembed import TextEmbedding
            self._modele = TextEmbedding(self.nom_modele)
        return self._modele

    def _vecteurs_sync(self, textes: list[str]) -> list[list[float]]:
        modele = self._charger_modele()
        return [list(map(float, v)) for v in modele.embed(textes, batch_size=128)]

    async def charger(self) -> None:
        """Calcule les vecteurs des libellés CPV si la table est vide (une seule fois)."""
        try:
            if await self.depot.cpv_compter() < 9000:
                lignes = lignes_cpv()
                log.info("recherche CPV : calcul de %s vecteurs (une seule fois)…", len(lignes))
                vecteurs = await asyncio.to_thread(self._vecteurs_sync, [l["libelle_fr"] for l in lignes])
                await self.depot.cpv_inserer([(l["code"], l["libelle_fr"], v) for l, v in zip(lignes, vecteurs)])
                log.info("recherche CPV prête")
        except Exception as e:  # pas de modèle, pas de réseau… l'étape 4 le dira
            log.exception("recherche CPV indisponible")
            self.erreur = f"{type(e).__name__}"
        finally:
            self.pret.set()

    async def codes(self, textes: list[str], attente_s: float = 300) -> dict[str, tuple[str, str, float]]:
        """Texte → (code CPV, libellé, similarité). Un seul calcul groupé pour les textes nouveaux."""
        try:
            await asyncio.wait_for(self.pret.wait(), attente_s)
        except asyncio.TimeoutError:
            return {}
        if self.erreur:
            return {}
        textes = [t for t in dict.fromkeys(t.strip() for t in textes) if t]
        vecteurs = {}
        nouveaux = []
        for t in textes:
            v = await self.depot.embedding_lire(t)
            if v is None:
                nouveaux.append(t)
            else:
                vecteurs[t] = v
        if nouveaux:
            calcules = await asyncio.to_thread(self._vecteurs_sync, nouveaux)
            for t, v in zip(nouveaux, calcules):
                vecteurs[t] = v
                await self.depot.embedding_ecrire(t, v)
        res = {}
        for t in textes:
            proche = await self.depot.cpv_plus_proche(vecteurs[t])
            if proche:
                res[t] = proche
        return res
