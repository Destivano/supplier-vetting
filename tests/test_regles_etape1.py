"""Étape 1 : existence légale."""

from app.modeles import Statut
from app.regles.etape1 import classer_procedure, procedure_en_cours, regle_etape1

R = "API Recherche d'entreprises"


def avis(nature, date="2025-01-10"):
    return {"nature": nature, "famille": "", "date": date}


def test_active_sans_procedure_verifie():
    c = regle_etape1("active", [], registre=R)
    assert c.statut == Statut.VERIFIE and c.regle == "R1.1" and not c.alertes


def test_cessee_non_satisfait():
    assert regle_etape1("cessee", [], registre=R).statut == Statut.NON_SATISFAIT


def test_site_en_ligne_mais_registre_cessee_le_registre_fait_foi():
    # Le site répond (il semble actif), mais le registre dit « cessée » : le registre l'emporte.
    c = regle_etape1("cessee", [], registre=R, site_en_ligne=True)
    assert c.statut == Statut.NON_SATISFAIT and c.regle == "R1.2"
    assert "le registre fait foi" in c.raisons[0]


def test_redressement_alerte_et_pause():
    c = regle_etape1("active", [avis("Jugement d'ouverture d'une procédure de redressement judiciaire")], registre=R)
    assert c.statut == Statut.VERIFIE and c.alertes[0].code == "procedure_collective"


def test_liquidation_comme_cessee():
    c = regle_etape1("active", [avis("Jugement d'ouverture de liquidation judiciaire")], registre=R)
    assert c.statut == Statut.NON_SATISFAIT and c.regle == "R1.3"


def test_procedure_close_ne_compte_plus():
    liste = [avis("Jugement de clôture pour extinction du passif", "2020-01-01"),
             avis("Jugement d'ouverture d'une procédure de redressement judiciaire", "2015-01-01")]
    assert procedure_en_cours(liste) is None
    assert regle_etape1("active", liste, registre=R).statut == Statut.VERIFIE


def test_avis_sans_effet_ignore():
    liste = [avis("Dépôt de l'état des créances"), avis("Jugement arrêtant le plan de redressement")]
    assert procedure_en_cours(liste)["type"] == "redressement"
    assert classer_procedure("Dépôt de l'état des créances") is None


def test_bodacc_en_panne_information_insuffisante():
    assert regle_etape1("active", None, registre=R).statut == Statut.INFO_INSUFFISANTE


def test_sans_registre():
    assert regle_etape1(None, [], registre="", site_en_ligne=True).statut == Statut.DECLARE
    assert regle_etape1(None, [], registre="").statut == Statut.INFO_INSUFFISANTE
