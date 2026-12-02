"""Contrôle d'entrée : une ligne de test par cas."""

import pytest

from app.controle_entree import controle_entree
from app.modeles import Alerte, ResultatEtape, Statut


def r(etape, statut, *codes):
    return ResultatEtape(etape=etape, statut=statut,
                         alertes=[Alerte(code=c, message=c) for c in codes])


V = Statut.VERIFIE


@pytest.mark.parametrize("resultats, choix, decision, type_pause, plafond", [
    ({0: r(0, Statut.INTROUVABLE)}, {}, "ARRET", None, None),
    ({0: r(0, Statut.AMBIGU)}, {}, "PAUSE", "identification", None),
    ({0: r(0, Statut.AMBIGU)}, {"identification": {"candidat": "siren:1"}}, "CONTINUER", None, None),
    ({0: r(0, Statut.AMBIGU)}, {"identification": {"candidat": "aucun"}}, "ARRET", None, None),
    ({0: r(0, Statut.NON_VERIFIABLE)}, {}, "CONTINUER", None, Statut.DECLARE),
    ({0: r(0, Statut.IDENTIFIE)}, {}, "CONTINUER", None, None),
    ({0: r(0, Statut.IDENTIFIE), 1: r(1, Statut.NON_SATISFAIT)}, {}, "ARRET", None, None),
    ({0: r(0, Statut.IDENTIFIE), 1: r(1, V, "procedure_collective")}, {}, "PAUSE", "existence", None),
    ({0: r(0, Statut.IDENTIFIE), 1: r(1, V, "procedure_collective")},
     {"existence": {"continuer": True}}, "CONTINUER", None, None),
    ({0: r(0, Statut.IDENTIFIE), 1: r(1, V, "procedure_collective")},
     {"existence": {"continuer": False}}, "ARRET", None, None),
    ({0: r(0, Statut.IDENTIFIE), 1: r(1, V), 2: r(2, V, "correspondance_sanction")}, {},
     "PAUSE", "sanctions", None),
    ({0: r(0, Statut.IDENTIFIE), 1: r(1, V), 2: r(2, Statut.NON_SATISFAIT)},
     {"sanctions": {"reponses": {}}}, "ARRET", None, None),
    ({0: r(0, Statut.IDENTIFIE), 1: r(1, V), 2: r(2, V)}, {}, "CONTINUER", None, None),
    ({0: r(0, Statut.NON_VERIFIABLE), 1: r(1, Statut.DECLARE), 2: r(2, Statut.DECLARE)}, {},
     "CONTINUER", None, Statut.DECLARE),
])
def test_controle_entree(resultats, choix, decision, type_pause, plafond):
    d = controle_entree(resultats, choix)
    assert d.decision == decision
    assert d.type_pause == type_pause
    assert d.plafond == plafond
    assert d.raison


def test_nom_trop_court_arret_avec_la_raison_a_suivre():
    r0 = ResultatEtape(etape=0, statut=Statut.INTROUVABLE, regle="R0.5",
                       raisons=["nom trop court pour le registre (3 lettres minimum par mot) : corrigez la demande"])
    d = controle_entree({0: r0})
    assert d.decision == "ARRET" and d.raison.startswith("nom trop court pour le registre")
