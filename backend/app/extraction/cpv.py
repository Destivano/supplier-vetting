"""Recherche CPV : donne un code CPV à un texte, en deux temps.

1. Embeddings multilingues locaux + pgvector : les 10 codes CPV les plus proches de chaque texte.
   Les ~9 450 libellés CPV sont transformés en vecteurs une seule fois (table cpv) ; les vecteurs
   des textes (familles de produits, produit recherché) sont gardés par texte.
2. Un seul appel LLM groupé choisit UN code dans la liste de chaque texte (ou aucun). La règle
   `regles.etape4.choix_cpv` vérifie ensuite que le code choisi est bien dans la liste.
Erreur corrigée : le plus proche de « variateur de vitesse » était « Limiteurs de vitesse ».
"""

from __future__ import annotations

import asyncio
import logging

from ..config import reglages
from .llm import LLMIndisponible
from ..referentiels import lignes_cpv

log = logging.getLogger(__name__)

NB_CANDIDATS = 10
VERSION_CHOIX = "cpv-choix-v1"
CONSIGNE_CHOIX = """Tu associes des produits industriels à des codes de la nomenclature européenne CPV.
Pour chaque texte numéroté, choisis dans SA liste le code dont le libellé désigne le même produit
(ou la catégorie qui le contient). Si aucun libellé de la liste ne convient, réponds null.
Ne choisis jamais un code absent de la liste du texte. Un mot commun ne suffit pas
(ex. une « boîte de vitesses » n'est pas un « indicateur de vitesse »).
Réponds uniquement avec un objet JSON : {"choix": [{"id": 1, "code": "31212000-5"}, {"id": 2, "code": null}]}"""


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

    async def candidats(self, textes: list[str], n: int = NB_CANDIDATS,
                        attente_s: float = 300) -> dict[str, list[tuple[str, str, float]]]:
        """Texte → les n codes CPV les plus proches [(code, libellé, similarité)].
        Dictionnaire vide si la recherche CPV est indisponible."""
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
            proches = await self.depot.cpv_plus_proches(vecteurs[t], n)
            if proches:
                res[t] = proches
        return res


async def choisir_codes(llm, candidats: dict[str, list[tuple[str, str, float]]], *,
                        evaluation_id: int | None) -> dict[str, str | None]:
    """Un seul appel LLM pour tous les textes : texte → code choisi par le LLM (non vérifié), ou None.
    Lève LLMIndisponible si le LLM ne répond pas."""
    textes = list(candidats)
    if not textes:
        return {}
    message = "\n\n".join(
        f"{i}. « {t} »\n" + "\n".join(f"   - {code} : {libelle}" for code, libelle, _ in candidats[t])
        for i, t in enumerate(textes, 1))
    rep = await llm.completer_json(consigne=CONSIGNE_CHOIX, message=message, version_prompt=VERSION_CHOIX,
                                   evaluation_id=evaluation_id, etape=4)
    choix: dict[str, str | None] = {t: None for t in textes}
    for c in rep.get("choix") or []:
        if not isinstance(c, dict):
            continue
        try:
            i = int(c.get("id"))
        except (TypeError, ValueError):
            continue
        if 1 <= i <= len(textes) and isinstance(c.get("code"), str):
            choix[textes[i - 1]] = c["code"]
    return choix


__all__ = ["RechercheCPV", "choisir_codes", "LLMIndisponible", "NB_CANDIDATS"]
