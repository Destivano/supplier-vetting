"""Accès aux données.

Deux implémentations de la même interface :
- DepotPostgres : PostgreSQL 16 + pgvector (application) ;
- DepotMemoire : en mémoire (tests, sans base).
"""

from __future__ import annotations

import copy
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from .modeles import (
    ActionAcheteur, DemandeEvaluation, Etat, FaitVerifie, ReponseBrute, ResultatEtape, maintenant,
)

CHAMPS_EVALUATION = {
    "etat", "entite_retenue", "plafond", "progression", "pause", "arret", "synthese", "projet",
    "erreur",
}
CHAMPS_JSON = {"entite_retenue", "progression", "pause", "arret", "synthese", "projet", "demande"}


def _json(v: Any) -> Any:
    """Objet Pydantic ou dict → valeur compatible JSON."""
    if hasattr(v, "model_dump"):
        return v.model_dump(mode="json")
    return v


class Depot:
    """Interface commune (documentation des méthodes)."""

    # sources_cache
    async def cache_lire(self, source: str, cle: str) -> ReponseBrute | None: ...
    async def cache_ecrire(self, rep: ReponseBrute) -> ReponseBrute: ...
    async def cache_par_id(self, id_: int) -> ReponseBrute | None: ...
    # evaluations
    async def evaluation_creer(self, demande: DemandeEvaluation) -> int: ...
    async def evaluation_lire(self, id_: int) -> dict | None: ...
    async def evaluation_maj(self, id_: int, **champs: Any) -> None: ...
    async def evaluations_lister(self, nom: str | None = None) -> list[dict]: ...
    # resultats_etapes et faits
    async def resultat_ecrire(self, evaluation_id: int, res: ResultatEtape) -> None: ...
    async def resultats_lire(self, evaluation_id: int) -> dict[int, ResultatEtape]: ...
    async def faits_ecrire(self, evaluation_id: int, faits: list[FaitVerifie]) -> list[int]: ...
    # actions_acheteur (ajout seulement)
    async def action_ajouter(self, action: ActionAcheteur) -> ActionAcheteur: ...
    async def actions_lire(self, evaluation_id: int) -> list[ActionAcheteur]: ...
    # traces_llm
    async def trace_ajouter(self, trace: dict) -> None: ...
    async def traces_lire(self, evaluation_id: int) -> list[dict]: ...
    # liste_sanctions
    async def sanctions_remplacer(self, date_liste: str, entrees: list[dict]) -> None: ...
    async def sanctions_lire(self) -> tuple[str | None, list[dict]]: ...
    # cpv
    async def cpv_compter(self) -> int: ...
    async def cpv_inserer(self, lignes: list[tuple[str, str, list[float]]]) -> None: ...
    async def cpv_plus_proche(self, vecteur: list[float]) -> tuple[str, str, float] | None: ...
    async def cpv_plus_proches(self, vecteur: list[float], n: int = 10) -> list[tuple[str, str, float]]: ...
    async def embedding_lire(self, texte: str) -> list[float] | None: ...
    async def embedding_ecrire(self, texte: str, vecteur: list[float]) -> None: ...


# ---------------------------------------------------------------------------
# En mémoire (tests)
# ---------------------------------------------------------------------------

class DepotMemoire(Depot):
    def __init__(self) -> None:
        self.cache: list[ReponseBrute] = []
        self.evaluations: dict[int, dict] = {}
        self.resultats: dict[tuple[int, int], ResultatEtape] = {}
        self.faits: list[FaitVerifie] = []
        self.actions: list[ActionAcheteur] = []
        self.traces: list[dict] = []
        self.sanctions: tuple[str | None, list[dict]] = (None, [])
        self.cpv: list[tuple[str, str, np.ndarray]] = []
        self.embeddings: dict[str, list[float]] = {}

    async def cache_lire(self, source, cle):
        reps = [r for r in self.cache if r.source == source and r.cle == cle]
        return max(reps, key=lambda r: r.recupere_le).model_copy() if reps else None

    async def cache_ecrire(self, rep):
        rep = rep.model_copy(update={"id": len(self.cache) + 1})
        self.cache.append(rep)
        return rep.model_copy()

    async def cache_par_id(self, id_):
        return self.cache[id_ - 1].model_copy() if 0 < id_ <= len(self.cache) else None

    async def evaluation_creer(self, demande):
        id_ = len(self.evaluations) + 1
        now = maintenant()
        self.evaluations[id_] = {
            "id": id_, "parent_id": demande.parent_id, "acheteur_id": demande.acheteur_id,
            "demande": demande.model_dump(mode="json"), "etat": Etat.CREEE.value,
            "entite_retenue": None, "plafond": None, "progression": {}, "pause": None,
            "arret": None, "synthese": None, "projet": None, "erreur": None,
            "cree_le": now, "maj_le": now,
        }
        return id_

    async def evaluation_lire(self, id_):
        ev = self.evaluations.get(id_)
        return copy.deepcopy(ev) if ev else None

    async def evaluation_maj(self, id_, **champs):
        for k, v in champs.items():
            assert k in CHAMPS_EVALUATION, k
            self.evaluations[id_][k] = _json(v.value if isinstance(v, Etat) else v)
        self.evaluations[id_]["maj_le"] = maintenant()

    async def evaluations_lister(self, nom=None):
        evs = sorted(self.evaluations.values(), key=lambda e: e["id"], reverse=True)
        if nom:
            evs = [e for e in evs if nom.lower() in e["demande"]["nom"].lower()]
        return [dict(e) for e in evs]

    async def resultat_ecrire(self, evaluation_id, res):
        self.resultats[(evaluation_id, res.etape)] = res.model_copy(deep=True)

    async def resultats_lire(self, evaluation_id):
        return {e: r.model_copy(deep=True) for (i, e), r in self.resultats.items() if i == evaluation_id}

    async def faits_ecrire(self, evaluation_id, faits):
        ids = []
        for f in faits:
            self.faits.append(f.model_copy(update={"id": len(self.faits) + 1}))
            ids.append(len(self.faits))
        return ids

    async def action_ajouter(self, action):
        action = action.model_copy(update={"id": len(self.actions) + 1, "cree_le": maintenant()})
        self.actions.append(action)
        return action

    async def actions_lire(self, evaluation_id):
        return [a for a in self.actions if a.evaluation_id == evaluation_id]

    async def trace_ajouter(self, trace):
        self.traces.append(dict(trace))

    async def traces_lire(self, evaluation_id):
        return [t for t in self.traces if t.get("evaluation_id") == evaluation_id]

    async def sanctions_remplacer(self, date_liste, entrees):
        self.sanctions = (date_liste, list(entrees))

    async def sanctions_lire(self):
        return self.sanctions

    async def cpv_compter(self):
        return len(self.cpv)

    async def cpv_inserer(self, lignes):
        for code, libelle, vec in lignes:
            self.cpv.append((code, libelle, np.asarray(vec, dtype=float)))

    async def cpv_plus_proches(self, vecteur, n=10):
        v = np.asarray(vecteur, dtype=float)
        v = v / (np.linalg.norm(v) or 1)
        sims = [(code, lib, float(vec @ v / (np.linalg.norm(vec) or 1))) for code, lib, vec in self.cpv]
        return sorted(sims, key=lambda x: -x[2])[:n]

    async def cpv_plus_proche(self, vecteur):
        proches = await self.cpv_plus_proches(vecteur, 1)
        return proches[0] if proches else None

    async def embedding_lire(self, texte):
        return self.embeddings.get(texte)

    async def embedding_ecrire(self, texte, vecteur):
        self.embeddings[texte] = list(vecteur)


# ---------------------------------------------------------------------------
# PostgreSQL
# ---------------------------------------------------------------------------

class DepotPostgres(Depot):
    def __init__(self, pool) -> None:
        self.pool = pool

    @classmethod
    async def connecter(cls, dsn: str) -> "DepotPostgres":
        import asyncpg
        from pgvector.asyncpg import register_vector

        async def init(conn):
            await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads,
                                      schema="pg_catalog")
            await register_vector(conn)

        # L'extension doit exister avant d'enregistrer le type vector.
        conn = await asyncpg.connect(dsn)
        try:
            await conn.execute((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))
        finally:
            await conn.close()
        pool = await asyncpg.create_pool(dsn, min_size=1, max_size=10, init=init)
        return cls(pool)

    @staticmethod
    def _rep(row) -> ReponseBrute | None:
        return ReponseBrute(**dict(row)) if row else None

    async def cache_lire(self, source, cle):
        row = await self.pool.fetchrow(
            "SELECT * FROM sources_cache WHERE source=$1 AND cle=$2 ORDER BY recupere_le DESC LIMIT 1",
            source, cle)
        return self._rep(row)

    async def cache_ecrire(self, rep):
        id_ = await self.pool.fetchval(
            """INSERT INTO sources_cache (source, cle, url, statut_http, recupere_le, hash, contenu,
               texte_nettoye) VALUES ($1,$2,$3,$4,$5,$6,$7,$8) RETURNING id""",
            rep.source, rep.cle, rep.url, rep.statut_http, rep.recupere_le, rep.hash,
            rep.contenu.replace("\x00", ""), (rep.texte_nettoye or None) and rep.texte_nettoye.replace("\x00", ""))
        return rep.model_copy(update={"id": id_})

    async def cache_par_id(self, id_):
        return self._rep(await self.pool.fetchrow("SELECT * FROM sources_cache WHERE id=$1", id_))

    async def evaluation_creer(self, demande):
        return await self.pool.fetchval(
            """INSERT INTO evaluations (parent_id, acheteur_id, demande, etat)
               VALUES ($1,$2,$3,$4) RETURNING id""",
            demande.parent_id, demande.acheteur_id, demande.model_dump(mode="json"), Etat.CREEE.value)

    async def evaluation_lire(self, id_):
        row = await self.pool.fetchrow("SELECT * FROM evaluations WHERE id=$1", id_)
        return dict(row) if row else None

    async def evaluation_maj(self, id_, **champs):
        cols, vals = [], []
        for i, (k, v) in enumerate(champs.items(), start=2):
            assert k in CHAMPS_EVALUATION, k
            cols.append(f"{k}=${i}")
            v = v.value if isinstance(v, Etat) else v
            vals.append(_json(v))
        await self.pool.execute(
            f"UPDATE evaluations SET {', '.join(cols)}, maj_le=now() WHERE id=$1", id_, *vals)

    async def evaluations_lister(self, nom=None):
        if nom:
            rows = await self.pool.fetch(
                "SELECT * FROM evaluations WHERE demande->>'nom' ILIKE $1 ORDER BY id DESC LIMIT 500",
                f"%{nom}%")
        else:
            rows = await self.pool.fetch("SELECT * FROM evaluations ORDER BY id DESC LIMIT 500")
        return [dict(r) for r in rows]

    async def resultat_ecrire(self, evaluation_id, res):
        faits_ids = [f.id for f in res.faits if f.id]
        await self.pool.execute(
            """INSERT INTO resultats_etapes (evaluation_id, etape, statut, alertes, regle, raisons,
                 manque, faits_ids, resultat, version_regles, duree_ms)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
               ON CONFLICT (evaluation_id, etape) DO UPDATE SET statut=EXCLUDED.statut,
                 alertes=EXCLUDED.alertes, regle=EXCLUDED.regle, raisons=EXCLUDED.raisons,
                 manque=EXCLUDED.manque, faits_ids=EXCLUDED.faits_ids, resultat=EXCLUDED.resultat,
                 version_regles=EXCLUDED.version_regles, duree_ms=EXCLUDED.duree_ms, cree_le=now()""",
            evaluation_id, res.etape, res.statut.value, [a.model_dump() for a in res.alertes],
            res.regle, res.raisons, res.manque, faits_ids, res.model_dump(mode="json"),
            res.version_regles, res.duree_ms)

    async def resultats_lire(self, evaluation_id):
        rows = await self.pool.fetch(
            "SELECT etape, resultat FROM resultats_etapes WHERE evaluation_id=$1", evaluation_id)
        return {r["etape"]: ResultatEtape(**r["resultat"]) for r in rows}

    async def faits_ecrire(self, evaluation_id, faits):
        ids = []
        async with self.pool.acquire() as conn:
            for f in faits:
                ids.append(await conn.fetchval(
                    """INSERT INTO faits (evaluation_id, etape, champ, valeur, citation, url,
                         source_cache_id, hash_texte, version_prompt, modele)
                       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10) RETURNING id""",
                    evaluation_id, f.etape, f.champ, f.valeur, f.citation, f.url,
                    f.source_cache_id, f.hash_texte, f.version_prompt, f.modele))
        return ids

    async def action_ajouter(self, action):
        row = await self.pool.fetchrow(
            """INSERT INTO actions_acheteur (evaluation_id, acheteur_id, type, etape, affiche, valeur,
                 commentaire, version_regles) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
               RETURNING id, cree_le""",
            action.evaluation_id, action.acheteur_id, action.type, action.etape, action.affiche,
            action.valeur, action.commentaire, action.version_regles)
        return action.model_copy(update={"id": row["id"], "cree_le": row["cree_le"]})

    async def actions_lire(self, evaluation_id):
        rows = await self.pool.fetch(
            "SELECT * FROM actions_acheteur WHERE evaluation_id=$1 ORDER BY id", evaluation_id)
        return [ActionAcheteur(**dict(r)) for r in rows]

    async def trace_ajouter(self, trace):
        await self.pool.execute(
            """INSERT INTO traces_llm (evaluation_id, etape, modele, version_prompt, jetons_entree,
                 jetons_sortie, cout, duree_ms) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)""",
            trace.get("evaluation_id"), trace.get("etape"), trace["modele"], trace["version_prompt"],
            trace["jetons_entree"], trace["jetons_sortie"], trace["cout"], trace["duree_ms"])

    async def traces_lire(self, evaluation_id):
        rows = await self.pool.fetch(
            "SELECT * FROM traces_llm WHERE evaluation_id=$1 ORDER BY id", evaluation_id)
        return [dict(r) for r in rows]

    async def sanctions_remplacer(self, date_liste, entrees):
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute("DELETE FROM liste_sanctions")
                await conn.executemany(
                    """INSERT INTO liste_sanctions (date_liste, entree_id, type_sujet, nom,
                         nom_normalise, alias, naissance, nationalite, reglement)
                       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)""",
                    [(date_liste, e["entree_id"], e.get("type_sujet"), e["nom"], e["nom_normalise"],
                      e["alias"], e["naissance"], e["nationalite"], e.get("reglement"))
                     for e in entrees])

    async def sanctions_lire(self):
        rows = await self.pool.fetch("SELECT * FROM liste_sanctions")
        if not rows:
            return None, []
        return rows[0]["date_liste"], [dict(r) for r in rows]

    async def cpv_compter(self):
        return await self.pool.fetchval("SELECT count(*) FROM cpv WHERE embedding IS NOT NULL")

    async def cpv_inserer(self, lignes):
        await self.pool.executemany(
            """INSERT INTO cpv (code, libelle, embedding) VALUES ($1,$2,$3)
               ON CONFLICT (code) DO UPDATE SET libelle=EXCLUDED.libelle, embedding=EXCLUDED.embedding""",
            [(c, l, np.asarray(v, dtype=np.float32)) for c, l, v in lignes])

    async def cpv_plus_proches(self, vecteur, n=10):
        rows = await self.pool.fetch(
            "SELECT code, libelle, 1 - (embedding <=> $1) AS sim FROM cpv "
            "WHERE embedding IS NOT NULL ORDER BY embedding <=> $1 LIMIT $2",
            np.asarray(vecteur, dtype=np.float32), n)
        return [(r["code"], r["libelle"], float(r["sim"])) for r in rows]

    async def cpv_plus_proche(self, vecteur):
        proches = await self.cpv_plus_proches(vecteur, 1)
        return proches[0] if proches else None

    async def embedding_lire(self, texte):
        row = await self.pool.fetchrow("SELECT embedding FROM embeddings_textes WHERE texte=$1", texte)
        return list(row["embedding"]) if row else None

    async def embedding_ecrire(self, texte, vecteur):
        await self.pool.execute(
            "INSERT INTO embeddings_textes (texte, embedding) VALUES ($1,$2) ON CONFLICT DO NOTHING",
            texte, np.asarray(vecteur, dtype=np.float32))


def date_iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None
