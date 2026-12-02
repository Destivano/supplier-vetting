"""Tests sur la vraie base PostgreSQL 16 + pgvector (marqueur « postgres »).

Ils utilisent une base à part, `supplier_test`, créée si besoin dans le serveur de Docker Compose
(port 127.0.0.1:5433, voir docker-compose.yml) : la base de l'application n'est jamais touchée.
Adresse modifiable avec TEST_DATABASE_URL. Si le serveur ne répond pas, les tests sont ignorés.
"""

import os
import uuid
from datetime import datetime, timezone

import pytest

from app.db import DepotPostgres
from app.modeles import ActionAcheteur, DemandeEvaluation, ReponseBrute

pytestmark = pytest.mark.postgres

URL_TEST = os.environ.get("TEST_DATABASE_URL", "postgresql://supplier:supplier@127.0.0.1:5433/supplier_test")


async def _preparer_base() -> None:
    """Crée la base de test si elle n'existe pas (connexion à la base « supplier » du même serveur)."""
    import asyncpg
    base, nom = URL_TEST.rsplit("/", 1)
    conn = await asyncpg.connect(f"{base}/supplier", timeout=3)
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname=$1", nom):
            await conn.execute(f'CREATE DATABASE "{nom}"')
    finally:
        await conn.close()


@pytest.fixture
async def depot():
    try:
        await _preparer_base()
        d = await DepotPostgres.connecter(URL_TEST)
    except Exception as e:  # serveur arrêté, port fermé, mot de passe…
        pytest.skip(f"PostgreSQL de test indisponible ({type(e).__name__})")
    yield d
    await d.pool.close()


async def test_schema_applique_deux_fois_sans_erreur(depot):
    second = await DepotPostgres.connecter(URL_TEST)  # le schéma est appliqué à chaque connexion
    await second.pool.close()
    tables = {r["tablename"] for r in await depot.pool.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public'")}
    assert {"evaluations", "sources_cache", "faits", "resultats_etapes", "actions_acheteur",
            "traces_llm", "liste_sanctions", "cpv", "embeddings_textes"} <= tables


async def test_actions_acheteur_ajout_seulement(depot):
    import asyncpg
    id_ = await depot.evaluation_creer(DemandeEvaluation(nom="Etngroup", pays="FR"))
    await depot.action_ajouter(ActionAcheteur(evaluation_id=id_, type="examen", etape=3,
                                              valeur={"cle": "3:domaine_recent"}, commentaire="vu"))
    actions = await depot.actions_lire(id_)
    assert len(actions) == 1 and actions[0].valeur == {"cle": "3:domaine_recent"}
    with pytest.raises(asyncpg.PostgresError):
        await depot.pool.execute("UPDATE actions_acheteur SET commentaire='modifié' WHERE evaluation_id=$1", id_)
    with pytest.raises(asyncpg.PostgresError):
        await depot.pool.execute("DELETE FROM actions_acheteur WHERE evaluation_id=$1", id_)
    assert (await depot.actions_lire(id_))[0].commentaire == "vu"


async def test_sources_cache_ecrit_puis_relu(depot):
    cle = f"test-{uuid.uuid4()}"
    rep = ReponseBrute(source="recherche_entreprises", cle=cle, url="https://recherche-entreprises.test/search",
                       statut_http=200, recupere_le=datetime(2026, 12, 2, 10, tzinfo=timezone.utc),
                       hash="h", contenu='{"results": [{"siren": "670500412"}]}', texte_nettoye="Etngroup")
    ecrite = await depot.cache_ecrire(rep)
    relue = await depot.cache_lire("recherche_entreprises", cle)
    assert relue.id == ecrite.id and relue.contenu == rep.contenu and relue.texte_nettoye == "Etngroup"
    assert relue.recupere_le == rep.recupere_le
    assert (await depot.cache_par_id(ecrite.id)).cle == cle


async def test_cpv_plus_proche_avec_trois_vecteurs(depot):
    def un_hot(i):
        v = [0.0] * 384
        v[i] = 1.0
        return v
    codes = [f"T{n}{uuid.uuid4().hex[:6]}" for n in range(3)]
    try:
        await depot.cpv_inserer([(codes[0], "Disjoncteurs (test)", un_hot(0)),
                                 (codes[1], "Convertisseurs (test)", un_hot(1)),
                                 (codes[2], "Câbles (test)", un_hot(2))])
        presque_1 = un_hot(1)
        presque_1[0] = 0.2
        assert (await depot.cpv_plus_proche(presque_1))[0] == codes[1]
        proches = await depot.cpv_plus_proches(presque_1, 2)
        assert [p[0] for p in proches] == [codes[1], codes[0]]
    finally:
        await depot.pool.execute("DELETE FROM cpv WHERE code = ANY($1::text[])", codes)


async def test_resultat_avec_preuves_datees_ecrit_puis_relu(depot):
    """Erreur observée le 02/12/2026 (Rexel France, étape 6) : une alerte avec une preuve datée
    n'était pas sérialisable en JSON (DataError) → étape en panne."""
    from app.modeles import Alerte, Preuve, ResultatEtape, Statut
    id_ = await depot.evaluation_creer(DemandeEvaluation(nom="Rexel France", pays="FR"))
    preuve = Preuve(source_cache_id=1, url="https://www.rexel.com/fr/article", citation="amende",
                    recupere_le=datetime(2026, 12, 2, 10, tzinfo=timezone.utc), ouvrir="https://www.rexel.com/fr/article")
    res = ResultatEtape(etape=6, statut=Statut.VERIFIE, regle="R6.7", alertes=[
        Alerte(code="evenement_groupe_1", regle="R6.7", message="amende", preuves=[preuve])],
        details={"indicateurs": [{"nom": "Événement", "preuves": [preuve.model_dump(mode="json")]}]})
    await depot.resultat_ecrire(id_, res)
    relu = (await depot.resultats_lire(id_))[6]
    assert relu.alertes[0].preuves[0].recupere_le == preuve.recupere_le
