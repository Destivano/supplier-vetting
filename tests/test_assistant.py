"""Assistant de correction : la proposition passe par le vérificateur ; jamais de statut."""

import json

from app.assistant import construire_assistant, verifier_proposition
from app.db import DepotMemoire
from app.modeles import Candidat, ResultatEtape, Statut

SOURCES = [{"url": "https://www.rexel.fr/", "texte": "Rexel France : distributeur de matériel électrique — rexel.fr"},
           {"url": "https://registre", "texte": "REXEL FRANCE — SIREN 309304616 — 13 BD DU FORT DE VAUX 75017 PARIS"}]


def test_verifier_proposition():
    assert verifier_proposition({"nom": "Rexel France", "source": 1, "citation": "Rexel France : distributeur"}, SOURCES)[0]
    assert verifier_proposition({"nom": "X", "site": "rexel.fr", "source": 1, "citation": "rexel.fr"}, SOURCES)[0]
    assert not verifier_proposition({"nom": "Rexel France", "source": 1, "citation": "Rexel France, leader mondial"}, SOURCES)[0]
    assert not verifier_proposition({"nom": "Sonepar", "source": 2, "citation": "REXEL FRANCE"}, SOURCES)[0]
    assert not verifier_proposition({"nom": "Rexel", "source": 9, "citation": "Rexel"}, SOURCES)[0]


class FauxLLM:
    def __init__(self, reponse):
        self.reponse = reponse

    async def completer_json(self, **kw):
        return self.reponse


def r0():
    c = Candidat(schema_id="siren", numero="309304616", nom_legal="REXEL FRANCE",
                 adresse="13 BD DU FORT DE VAUX 75017 PARIS", source_url="https://registre")
    return ResultatEtape(etape=0, statut=Statut.AMBIGU, details={"candidats": [c.model_dump(mode="json")]})


EV = {"id": 1, "demande": {"nom": "Rexel", "pays": "FR"}}


async def test_assistant_propose_une_demande_verifiee():
    a = construire_assistant(DepotMemoire(), FauxLLM({"nom": "Rexel France", "pays": "FR", "site": None,
                                                       "source": 1, "citation": "REXEL FRANCE — SIREN 309304616"}))
    p = await a(EV, {0: r0()})
    assert p["demande"] == {"nom": "Rexel France", "pays": "FR", "site": None}
    assert "statut" not in json.dumps(p)


async def test_assistant_citation_inventee_rejetee():
    a = construire_assistant(DepotMemoire(), FauxLLM({"nom": "Rexel France", "pays": "FR", "source": 1,
                                                       "citation": "Rexel France, filiale certifiée"}))
    p = await a(EV, {0: r0()})
    assert "demande" not in p and "rejetée" in p["message"]


async def test_assistant_reflechit_puis_resume_son_raisonnement():
    a = construire_assistant(DepotMemoire(), FauxLLM({
        "reflexion": "« Rexel » désigne un groupe ; le registre donne REXEL FRANCE en France.",
        "nom": "Rexel France", "pays": "FR", "site": None, "source": 1,
        "citation": "REXEL FRANCE — SIREN 309304616",
        "resume": "La demande « Rexel » vise le groupe. Le registre montre la filiale française."}))
    p = await a(EV, {0: r0()})
    assert p["demande"]["nom"] == "Rexel France"
    assert p["resume"].startswith("La demande « Rexel »") and "groupe" in p["reflexion"]


async def test_resume_garde_meme_si_la_proposition_est_rejetee():
    a = construire_assistant(DepotMemoire(), FauxLLM({
        "reflexion": "…", "nom": "Rexel France", "pays": "FR", "source": 1,
        "citation": "Rexel France, filiale certifiée", "resume": "Je propose la filiale française."}))
    p = await a(EV, {0: r0()})
    assert "demande" not in p and "rejetée" in p["message"]
    assert p["resume"] == "Je propose la filiale française."


async def test_sans_raisonnement_les_champs_sont_vides():
    a = construire_assistant(DepotMemoire(), FauxLLM({"aucune": True}))
    p = await a(EV, {0: r0()})
    assert p["resume"] is None and p["reflexion"] is None
