"""Routes FastAPI : httpx.AsyncClient + ASGITransport, DepotMemoire et étapes simulées.

Le lifespan (PostgreSQL) n'est pas lancé : on remplit nous-mêmes `main.services`.
On vérifie surtout la fin du parcours : « J'ai examiné » obligatoire avant Valider, le statut
qui ne change jamais après l'examen, Modifier, les pauses et la demande corrigée.
"""

from datetime import date

import httpx
import pytest

from app import main
from app.db import DepotMemoire
from app.modeles import Alerte, Candidat, EntiteRetenue, ResultatEtape, Statut
from app.orchestrateur import Orchestrateur

V = Statut.VERIFIE
ENTITE = EntiteRetenue(cle="fr:siren:670500412", pays="FR", nom_legal="ELECTROTECHNIQUE DE NORMANDIE")


def fixe(n, statut, alertes=(), details=None, entite=None):
    async def etape(ctx):
        if entite is not None:
            ctx.entite = entite
        return ResultatEtape(etape=n, statut=statut, regle=f"R{n}",
                             alertes=[Alerte(code=a, message=a) for a in alertes], details=details or {})
    return etape


def etapes(**remplace):
    e = {0: fixe(0, Statut.IDENTIFIE, entite=ENTITE), 1: fixe(1, V), 2: fixe(2, V),
         3: fixe(3, V), 4: fixe(4, V), 5: fixe(5, V), 6: fixe(6, V)}
    e.update({int(k[1:]): v for k, v in remplace.items()})
    return e


async def entite_pour_candidat(ctx, c, r0):
    return EntiteRetenue(cle=f"fr:siren:{c.numero}", pays="FR", nom_legal=c.nom_legal)


@pytest.fixture
async def api(monkeypatch):
    """Renvoie une fonction : étapes simulées → client HTTP de l'API."""
    clients = []

    def fabriquer(etapes_simulees):
        depot = DepotMemoire()
        orch = Orchestrateur(depot, None, None, etapes_simulees, entite_pour_candidat=entite_pour_candidat,
                             aujourdhui=lambda: date(2026, 12, 2))
        monkeypatch.setattr(main.services, "depot", depot)
        monkeypatch.setattr(main.services, "orchestrateur", orch)
        monkeypatch.setattr(main.services, "assistant", None)
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://api.test")
        clients.append(client)
        return client

    yield fabriquer
    for client in clients:
        await client.aclose()


async def attendre(id_):
    """Attend la fin de l'exécution lancée en tâche de fond par l'API."""
    tache = main.services.orchestrateur.taches.get(id_)
    if tache:
        await tache


async def creer(client, **demande):
    r = await client.post("/evaluations", json={"nom": "Etngroup", "pays": "FR", **demande})
    assert r.status_code == 200
    id_ = r.json()["id"]
    await attendre(id_)
    return id_


async def lire(client, id_):
    r = await client.get(f"/evaluations/{id_}")
    assert r.status_code == 200
    return r.json()


async def test_creer_puis_lire_projet_et_sept_etapes(api):
    client = api(etapes())
    id_ = await creer(client)
    ev = await lire(client, id_)
    assert ev["etat"] == "en_attente_decision"
    assert ev["projet"]["libelle"] == "Favorable"
    assert sorted(ev["resultats"]) == [str(n) for n in range(7)]
    assert ev["valider_possible"] is True
    assert (await client.get("/evaluations/9999")).status_code == 404


@pytest.mark.parametrize("remplace, cle, statut", [
    ({"e3": fixe(3, V, ["domaine_recent"])}, "3:domaine_recent", "VÉRIFIÉ"),  # alerte À EXAMINER
    ({"e4": fixe(4, Statut.CONTRADICTOIRE)}, "4:statut", "CONTRADICTOIRE"),
    ({"e5": fixe(5, Statut.NON_SATISFAIT)}, "5:statut", "NON SATISFAIT"),
])
async def test_jai_examine_obligatoire_avant_valider(api, remplace, cle, statut):
    client = api(etapes(**remplace))
    id_ = await creer(client)
    etape = cle.split(":")[0]
    avant = await lire(client, id_)
    assert avant["resultats"][etape]["statut"] == statut
    assert cle in avant["points_restants"] and avant["valider_possible"] is False

    r = await client.post(f"/evaluations/{id_}/decision", json={"decision": "valider"})
    assert r.status_code == 409

    r = await client.post(f"/evaluations/{id_}/examen", json={"cle": cle, "commentaire": "vu avec le service qualité"})
    assert r.status_code == 200
    apres = await lire(client, id_)
    assert apres["points_restants"] == [] and apres["valider_possible"] is True
    assert apres["resultats"][etape]["statut"] == statut  # le statut ne change jamais après l'examen

    r = await client.post(f"/evaluations/{id_}/decision", json={"decision": "valider"})
    assert r.status_code == 200
    fin = await lire(client, id_)
    assert fin["etat"] == "decidee"
    assert [a["type"] for a in fin["actions"]] == ["examen", "decision"]


async def test_projet_arrete_valider_impossible_refuser_possible(api):
    client = api(etapes(e1=fixe(1, Statut.NON_SATISFAIT)))  # entreprise cessée → arrêt
    id_ = await creer(client)
    ev = await lire(client, id_)
    assert ev["projet"]["libelle"] == "Arrêté"
    assert (await client.post(f"/evaluations/{id_}/decision", json={"decision": "valider"})).status_code == 409
    assert (await client.post(f"/evaluations/{id_}/decision", json={"decision": "refuser"})).status_code == 200


async def test_modifier_demande_une_decision_ou_une_condition(api):
    client = api(etapes())
    id_ = await creer(client)
    r = await client.post(f"/evaluations/{id_}/decision", json={"decision": "modifier"})
    assert r.status_code == 422
    r = await client.post(f"/evaluations/{id_}/decision",
                          json={"decision": "modifier", "condition": "commande limitée à 50 000 €"})
    assert r.status_code == 200
    action = (await lire(client, id_))["actions"][-1]
    assert action["valeur"]["condition"] == "commande limitée à 50 000 €"


async def test_examen_cle_inconnue(api):
    client = api(etapes())
    id_ = await creer(client)
    r = await client.post(f"/evaluations/{id_}/examen", json={"cle": "9:inconnue"})
    assert r.status_code == 422


def etapes_ambigu():
    cands = [Candidat(schema_id="siren", numero="309304616", nom_legal="REXEL FRANCE", niveau="D"),
             Candidat(schema_id="siren", numero="479973513", nom_legal="REXEL", niveau="D")]
    return etapes(e0=fixe(0, Statut.AMBIGU, details={"candidats": [c.model_dump(mode="json") for c in cands]}))


async def test_pause_ambigu_choix_d_un_candidat_puis_reprise(api):
    client = api(etapes_ambigu())
    id_ = await creer(client, nom="Rexel")
    ev = await lire(client, id_)
    assert ev["etat"] == "pause_identification"
    r = await client.post(f"/evaluations/{id_}/choix", json={"type": "identification", "candidat": "siren:000000000"})
    assert r.status_code == 422  # candidat inconnu
    r = await client.post(f"/evaluations/{id_}/choix", json={"type": "identification", "candidat": "siren:309304616"})
    assert r.status_code == 200
    await attendre(id_)
    ev = await lire(client, id_)
    assert ev["etat"] == "en_attente_decision"
    assert ev["entite_retenue"]["cle"] == "fr:siren:309304616"
    # Une seconde réponse à une pause déjà passée est refusée.
    r = await client.post(f"/evaluations/{id_}/choix", json={"type": "identification", "candidat": "aucun"})
    assert r.status_code == 409


async def test_pause_ambigu_aucun_candidat_arrete(api):
    client = api(etapes_ambigu())
    id_ = await creer(client, nom="Rexel")
    r = await client.post(f"/evaluations/{id_}/choix", json={"type": "identification", "candidat": "aucun"})
    assert r.status_code == 200
    await attendre(id_)
    ev = await lire(client, id_)
    assert ev["projet"]["libelle"] == "Arrêté"


async def test_demande_corrigee_reliee_a_l_ancienne(api):
    client = api(etapes())
    ancien = await creer(client, nom="Rexel")
    nouveau = await creer(client, nom="Rexel France", site="rexel.fr", parent_id=ancien)
    assert nouveau != ancien
    ev_ancien = await lire(client, ancien)
    ev_nouveau = await lire(client, nouveau)
    assert ev_ancien["evaluations_reliees"]["enfants"] == [nouveau]
    assert ev_nouveau["evaluations_reliees"]["parent"] == ancien
    correction = [a for a in ev_ancien["actions"] if a["type"] == "correction"]
    assert len(correction) == 1 and correction[0]["valeur"]["nouvelle_evaluation"] == nouveau
    # Parent inconnu → 404
    r = await client.post("/evaluations", json={"nom": "X", "pays": "FR", "parent_id": 9999})
    assert r.status_code == 404


async def test_copie_enregistree_surlignee(api):
    from app.modeles import ReponseBrute
    from datetime import datetime, timezone
    client = api(etapes())
    rep = await main.services.depot.cache_ecrire(ReponseBrute(
        source="vies", cle="k", url="https://ec.europa.eu/taxation_customs/vies/rest-api/ms/FR/vat/63197513214",
        statut_http=200, recupere_le=datetime(2026, 12, 2, tzinfo=timezone.utc), hash="h",
        contenu='{"isValid": true, "valid": true, "name": "ENSTA"}'))
    r = await client.get(f"/sources/{rep.id}", params={"champ": "valid"})
    assert r.status_code == 200
    a = r.json()["affichage"]
    d, f = a["surlignage"]
    assert a["format"] == "json" and a["texte"][d:f] == '  "valid": true,' and a["trouve"] is True
    assert (await client.get("/sources/999")).status_code == 404
