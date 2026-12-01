"""Synthèse et table du projet de décision (DESIGN.md § 3)."""

from app.modeles import Alerte, ResultatEtape, Statut
from app.projet_decision import projet_decision
from app.synthese import synthese

V, D, I = Statut.VERIFIE, Statut.DECLARE, Statut.INFO_INSUFFISANTE


def r(n, statut, *alertes, raisons=None, manque=None):
    return ResultatEtape(etape=n, statut=statut, regle=f"R{n}.x", raisons=raisons or ["raison"],
                         manque=manque or [], alertes=[Alerte(code=a, message=a, regle="Rz") for a in alertes])


def base(remplace=None):
    res = {0: r(0, Statut.IDENTIFIE), 1: r(1, V), 2: r(2, V), 3: r(3, V), 4: r(4, V), 5: r(5, V), 6: r(6, V)}
    res.update(remplace or {})
    return res


def test_favorable():
    p = projet_decision(synthese(base()))
    assert p.libelle == "Favorable" and p.valider_possible and not p.points


def test_reserves_a_examiner():
    s = synthese(base({3: r(3, V, "domaine_recent")}))
    p = projet_decision(s)
    assert p.libelle == "Favorable avec réserves"
    assert [x.cle for x in p.points] == ["3:domaine_recent"]


def test_reserves_information_insuffisante():
    p = projet_decision(synthese(base({5: r(5, I, manque=["comptes confidentiels"])})))
    assert p.libelle == "Favorable avec réserves" and not p.points
    assert any("comptes confidentiels" in m for m in synthese(base({5: r(5, I, manque=["comptes confidentiels"])})).manques)


def test_a_approfondir():
    for st in (Statut.CONTRADICTOIRE, Statut.NON_SATISFAIT):
        p = projet_decision(synthese(base({4: r(4, st)})))
        assert p.libelle == "À approfondir"
        assert p.points[0].cle == "4:statut" and p.points[0].type == st.value


def test_arrete_sans_valider():
    res = {0: r(0, Statut.IDENTIFIE), 1: r(1, Statut.NON_SATISFAIT)}
    s = synthese(res, arret={"raison": "entreprise cessée", "etape": 1})
    p = projet_decision(s)
    assert p.libelle == "Arrêté" and not p.valider_possible
    assert s.etapes_non_lancees == [2, 3, 4, 5, 6]
    assert p.phrases[0].startswith("Évaluation arrêtée")


def test_non_verifiable_est_une_reserve():
    res = base({0: r(0, Statut.NON_VERIFIABLE), 1: r(1, D), 2: r(2, D)})
    assert projet_decision(synthese(res, plafond=D)).libelle == "Favorable avec réserves"


def test_jamais_defavorable():
    pire = base({n: r(n, Statut.NON_SATISFAIT, "x") for n in range(1, 7)})
    assert projet_decision(synthese(pire)).libelle in {"À approfondir", "Arrêté"}
