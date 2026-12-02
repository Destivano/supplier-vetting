"""Étape 0 : python-stdnum, identifiants du site, niveaux A–D, statut."""

from app.modeles import Candidat, FaitVerifie, Statut
from app.regles.etape0 import (
    FaitsSite, Identifiant, faits_site, identifiants_depuis_faits, niveau_candidat, numero_valide,
    numeros_tiers, statut_etape0,
)


def f(champ, valeur, citation=None):
    return FaitVerifie(champ=champ, valeur=valeur, citation=citation or valeur, url="https://s.test")


def test_stdnum_siren_valide_et_faux():
    assert numero_valide("siren", "670500412")  # ETN (registre)
    assert not numero_valide("siren", "670500413")  # chiffre de contrôle faux


def test_stdnum_autres_pays():
    assert numero_valide("nip", "9930606747")  # Int Technics
    assert numero_valide("ytunnus", "2719467-7")  # Convertwell
    assert not numero_valide("ytunnus", "2719467-8")
    assert numero_valide("krs", "0000349516")


def test_identifiants_depuis_faits():
    ids = identifiants_depuis_faits([
        f("rcs", "RCS Rouen 670 500 412"), f("siret", "670 500 412 00119"),
        f("tva", "FR26670500412"), f("krs", "349516"), f("tva", "FI27194677"),
    ])
    couples = {(i.schema_id, i.numero) for i in ids}
    assert ("siren", "670500412") in couples
    assert ("krs", "0000349516") in couples
    assert ("ytunnus", "2719467-7") in couples
    assert sum(1 for i in ids if i.schema_id == "siren") == 1  # pas de doublon


def test_faits_site_code_postal_depuis_adresse():
    fs = faits_site("https://etn.test", [f("adresse", "115 rue Edmée Chandon 76800 Saint-Étienne")])
    assert fs.code_postal == "76800"


CAND = Candidat(schema_id="siren", numero="670500412", nom_legal="ELECTROTECHNIQUE DE NORMANDIE",
                code_postal="76800", actif=True)


def test_niveau_A_identifiant_du_site_confirme():
    site = FaitsSite(url="https://etngroup.fr", identifiants=[Identifiant("siren", "670500412", True)])
    assert niveau_candidat(CAND, [site], set(), "Etngroup")[0] == "A"


def test_niveau_pas_A_si_chiffre_de_controle_faux():
    site = FaitsSite(url="https://x.test", identifiants=[Identifiant("siren", "670500412", False)])
    assert niveau_candidat(CAND, [site], set(), "Electrotechnique de Normandie")[0] == "D"


def test_niveau_B_nom_et_code_postal():
    site = faits_site("https://www.etngroup.com/", [
        f("nom_legal", "Fx Com’Unik"), f("code_postal", "38100"),  # agence web
        f("nom_legal", "ETN – Électrotechnique de Normandie"), f("adresse", "115 rue Edmée Chandon – 76800"),
        f("nom_legal", "OVH"), f("code_postal", "59100"),  # hébergeur
    ], "Etngroup")
    assert [e.code_postal for e in site.entites] == ["38100", "76800", "59100"]
    assert niveau_candidat(CAND, [site], set(), "Etngroup")[0] == "B"


def test_niveau_C_annuaire():
    tiers = numeros_tiers(["https://www.pappers.fr/entreprise/etn-670500412 ETN"], "siren")
    assert niveau_candidat(CAND, [], tiers, "Etngroup")[0] == "C"


def test_niveau_D_et_pas_candidat():
    assert niveau_candidat(CAND, [], set(), "Electrotechnique Normandie")[0] == "D"
    assert niveau_candidat(CAND, [], set(), "Rexel")[0] is None


def c(niveau, numero="1"):
    return Candidat(schema_id="siren", numero=numero, nom_legal="X", niveau=niveau)


def test_statut_identifie():
    r = statut_etape0([c("A"), c("D", "2")], True, [], [])
    assert r.statut == Statut.IDENTIFIE and r.regle == "R0.1" and r.retenu.niveau == "A"


def test_statut_ambigu_plusieurs_forts():
    assert statut_etape0([c("A"), c("B", "2")], True, [], []).statut == Statut.AMBIGU


def test_statut_ambigu_noms_proches_seulement():
    assert statut_etape0([c("D"), c("D", "2")], True, [], []).statut == Statut.AMBIGU


def test_statut_non_verifiable_sans_registre():
    r = statut_etape0([], False, ["site https://mooredcs.com"], [])
    assert r.statut == Statut.NON_VERIFIABLE and "registre officiel du pays non accessible" in r.manque


def test_statut_non_verifiable_numero_faux():
    r = statut_etape0([], True, ["site https://x.test"], ["siren 670500413 (https://x.test)"])
    assert r.statut == Statut.NON_VERIFIABLE
    assert any("chiffre de contrôle faux" in x for x in r.raisons)


def test_statut_introuvable():
    assert statut_etape0([], True, [], []).statut == Statut.INTROUVABLE


def test_site_tiers_avec_son_propre_siren_ignore():
    # Un site d'offres d'emploi affiche son propre SIREN : ce n'est pas un lien vers Rexel.
    jungle = Candidat(schema_id="siren", numero="802162628", nom_legal="CORUSCANT", actif=True)
    site = FaitsSite(url="https://www.welcometothejungle.com/",
                     identifiants=[Identifiant("siren", "802162628", True)])
    assert niveau_candidat(jungle, [site], set(), "Rexel")[0] is None


def test_statut_nom_trop_court_introuvable_meme_avec_une_trace():
    """R0.5 : cas réel « st » (FR) — le registre refuse le nom ; un site sans rapport
    (abbreviationfinder.org) ne doit pas donner NON VÉRIFIABLE."""
    from app.regles.etape0 import RAISON_NOM_TROP_COURT
    r = statut_etape0([], True, ["site https://www.abbreviationfinder.org/"], [], nom_trop_court=True)
    assert (r.statut, r.regle) == (Statut.INTROUVABLE, "R0.5")
    assert RAISON_NOM_TROP_COURT in r.raisons
    assert RAISON_NOM_TROP_COURT.startswith("nom trop court pour le registre (3 lettres minimum par mot) : "
                                            "corrigez la demande avec le nom légal complet")
    assert "registre officiel du pays non accessible" not in r.manque


def test_statut_pays_sans_registre_avec_trace_reste_non_verifiable():
    r = statut_etape0([], False, ["site https://mooredcs.com"], [], nom_trop_court=False)
    assert (r.statut, r.regle) == (Statut.NON_VERIFIABLE, "R0.3")
