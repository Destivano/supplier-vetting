"""Règles des étapes 3 à 6 (fonctions pures)."""

from datetime import date

import pytest

from app.modeles import Statut
from app.regles.etape3 import EntreeSignaux, regle_etape3
from app.regles.etape4 import categorie_type, division_nace, meme_famille_cpv, regle_produit, regle_type
from app.regles.etape5 import EntreeSolidite, montant, nombre, regle_etape5
from app.regles.etape6 import Identite, noms_groupe, rattacher, regle_etape6, type_evenement

AUJ = date(2026, 12, 1)


# --- Étape 3 -----------------------------------------------------------------------------------

def signaux(**kw):
    base = dict(aujourdhui=AUJ, site="https://etngroup.com", numero_registre="670500412",
                date_creation="1967-01-01", date_domaine="1999-10-08", tva_valide=True)
    base.update(kw)
    return regle_etape3(EntreeSignaux(**base))


def test_etape3_rien_a_signaler():
    c = signaux()
    assert c.statut == Statut.VERIFIE and not c.alertes


def test_etape3_domaine_recent_entreprise_ancienne():
    c = signaux(date_domaine="2026-04-01")  # 8 mois
    assert c.statut == Statut.VERIFIE and c.alertes[0].code == "domaine_recent"
    assert "8 mois" in c.alertes[0].message


def test_etape3_domaine_recent_entreprise_recente_pas_d_alerte_domaine():
    c = signaux(date_domaine="2026-04-01", date_creation="2022-01-01")  # entreprise < 3 ans ? non : 4 ans
    assert any(a.code == "domaine_recent" for a in c.alertes)
    c = signaux(date_domaine="2026-04-01", date_creation="2025-01-01")  # 2 ans
    assert not any(a.code == "domaine_recent" for a in c.alertes)


def test_etape3_domaine_de_13_mois_pas_d_alerte():
    assert not signaux(date_domaine="2025-11-01").alertes


def test_etape3_siren_du_site_different():
    c = signaux(numeros_site=["552100554"])
    assert c.statut == Statut.CONTRADICTOIRE and c.regle == "R3.1"


def test_etape3_adresse_sans_etablissement():
    c = signaux(code_postal_site="75008", etablissement_au_code_postal=False)
    assert c.statut == Statut.CONTRADICTOIRE and c.regle == "R3.2"


def test_etape3_tva_non_valide_et_entreprise_recente():
    c = signaux(tva_valide=False, date_creation="2026-06-01")
    assert {a.code for a in c.alertes} == {"tva_non_valide", "entreprise_recente"}


def test_etape3_sans_site():
    assert signaux(site=None).statut == Statut.INFO_INSUFFISANTE


# --- Étape 4 -----------------------------------------------------------------------------------

def test_categorie_type():
    assert categorie_type("Nous concevons et fabriquons des armoires") == "fabricant"
    assert categorie_type("leading manufacturer of drives") == "fabricant"
    assert categorie_type("distributeur indépendant de matériel électrique") == "distributeur"
    assert categorie_type("bienvenue") is None


def test_division_nace():
    assert division_nace("46.69A") == 46 and division_nace("46.69.Z") == 46 and division_nace("71202") == 71


@pytest.mark.parametrize("declares, code, statut, regle", [
    ({"fabricant"}, "27.12Z", Statut.VERIFIE, "R4.1"),
    ({"fabricant"}, "46.69A", Statut.CONTRADICTOIRE, "R4.2"),
    ({"fabricant"}, None, Statut.DECLARE, "R4.3"),
    (set(), "28.11Z", Statut.VERIFIE, "R4.4"),
    ({"distributeur"}, "46.69A", Statut.VERIFIE, "R4.5"),
    (set(), None, Statut.INFO_INSUFFISANTE, "R4.6"),
])
def test_regle_type(declares, code, statut, regle):
    c = regle_type(declares, code)
    assert (c.statut, c.regle) == (statut, regle)


def test_regle_produit():
    assert meme_famille_cpv("31682000-0", "31600000-2")
    trouve = regle_produit(("32552420-7", "Convertisseur de fréquence"),
                           [("convertisseurs de fréquence", "32552420-7", "Convertisseur de fréquence")])
    assert trouve.statut == Statut.DECLARE  # au mieux DÉCLARÉ : seul le site le dit
    absent = regle_produit(("32552420-7", "x"), [("disjoncteurs", "31212000-5", "Disjoncteurs")])
    assert absent.statut == Statut.INFO_INSUFFISANTE and "non trouvé" in absent.raison


# --- Étape 5 -----------------------------------------------------------------------------------

def test_lecture_des_nombres():
    assert nombre("plus de 1 200 collaborateurs") == 1200
    assert nombre("8,000 employees") == 8000
    assert montant("45 M€") == 45e6
    assert montant("1,2 milliard d'euros") == 1.2e9
    assert montant("€38.5 million") == 38.5e6
    assert montant("41 734 410 €") == 41734410


FIN = {"2025": {"ca": 1_000_000, "resultat_net": 50_000}}


def test_effectif_dans_et_hors_tranche():
    assert regle_etape5(EntreeSolidite(tranche="12", effectif_site=35, finances=FIN)).statut == Statut.VERIFIE
    c = regle_etape5(EntreeSolidite(tranche="12", effectif_site=300, finances=FIN))
    assert c.statut == Statut.CONTRADICTOIRE


@pytest.mark.parametrize("montant_cde, statut, alerte", [
    (200_000, Statut.VERIFIE, False),   # 20 % : capacité suffisante
    (200_001, Statut.VERIFIE, True),    # un peu plus de 20 % : À EXAMINER
    (1_000_000, Statut.VERIFIE, True),  # 100 % : À EXAMINER
    (1_000_001, Statut.NON_SATISFAIT, False),  # supérieur au CA : NON SATISFAIT (pas un refus)
])
def test_seuils_20_et_100_pourcent(montant_cde, statut, alerte):
    c = regle_etape5(EntreeSolidite(tranche="12", finances=FIN, montant=montant_cde))
    assert c.statut == statut
    assert any(a.code == "montant_eleve" for a in c.alertes) == alerte


def test_resultats_negatifs_deux_ans_sans_montant():
    fin = {"2024": {"ca": 1e6, "resultat_net": -10}, "2025": {"ca": 1e6, "resultat_net": -5}}
    assert regle_etape5(EntreeSolidite(finances=fin)).alertes[0].code == "resultats_negatifs"
    assert not regle_etape5(EntreeSolidite(finances=fin, montant=1000)).alertes


def test_comptes_confidentiels_et_pologne():
    c = regle_etape5(EntreeSolidite(finances_inaccessibles="Pologne : pas d'accès automatique gratuit"))
    assert c.statut == Statut.INFO_INSUFFISANTE and any("Pologne" in m for m in c.manque)


def test_iso9001_affichee_sans_effet_sur_le_statut():
    c = regle_etape5(EntreeSolidite(tranche="12", finances=FIN, iso9001_site=True))
    assert c.statut == Statut.VERIFIE
    assert any(i["nom"] == "ISO 9001" and i["statut"] == "DÉCLARÉ" for i in c.indicateurs)


# --- Étape 6 -----------------------------------------------------------------------------------

ID = Identite(numero="670500412", noms=["Etngroup", "ELECTROTECHNIQUE DE NORMANDIE"],
              ville="Saint-Etienne-du-Rouvray", dirigeants=["Bertrand Bidard"])


def test_rattachement_meme_siren():
    assert rattacher({"siren": ["670 500 412"]}, ID)[0] == "rattache"


def test_rattachement_siren_different_ecarte():
    d, raison = rattacher({"siren": ["552100554"], "nom_entreprise": ["Electrotechnique de Normandie"]}, ID)
    assert d == "ecarte" and "552100554" in raison


def test_rattachement_nom_et_ville_ou_dirigeant():
    assert rattacher({"nom_entreprise": ["Électrotechnique de Normandie"],
                      "ville": ["Saint-Étienne-du-Rouvray"]}, ID)[0] == "rattache"
    assert rattacher({"nom_entreprise": ["ETNGROUP"], "dirigeant": ["Bertrand BIDARD"]}, ID)[0] == "rattache"


def test_rattachement_nom_seul_homonyme_possible():
    assert rattacher({"nom_entreprise": ["Etngroup"], "ville": ["Lyon"]}, ID) == \
        ("non_rattache", "nom seul (homonyme possible)")


def test_type_evenement():
    assert type_evenement("condamnée à une amende de 2 M€") == "condamnation"
    assert type_evenement("product recall of breakers") == "rappel"


def test_statut_etape6():
    ev = [{"type": "rappel", "date": "2024-03-01", "raison": "RappelConso", "url": "u"}]
    c = regle_etape6(ev, ["RappelConso"], [], "01/12/2026")
    assert c.alertes and c.regle == "R6.5"
    assert regle_etape6([], ["RappelConso", "40 résultats de recherche"], [], "01/12/2026").statut == Statut.VERIFIE
    assert regle_etape6([], ["RappelConso"], ["moteur de recherche (HTTP 503)"], "x").statut == Statut.INFO_INSUFFISANTE


# Rattachement au groupe. Erreur observée : une amende visant le groupe Rexel n'était pas
# rattachée à Rexel France (affichée parmi les homonymes possibles, sans alerte).
NOMS_REXEL_FR = ["Rexel France", "REXEL FRANCE"]
ID_REXEL_FR = Identite(numero="309304616", noms=NOMS_REXEL_FR, ville="Paris", dirigeants=[],
                       groupe=noms_groupe(NOMS_REXEL_FR, ["REXEL"]))


def test_noms_du_groupe():
    assert noms_groupe(NOMS_REXEL_FR, []) == ["rexel"]  # le nom sans « France »
    assert noms_groupe(["ABB France"], ["ABB Ltd"]) == ["ABB Ltd", "abb"]
    assert noms_groupe(["Etngroup", "ELECTROTECHNIQUE DE NORMANDIE"], []) == []  # pas de « France »


def test_amende_du_groupe_rexel_rattachee_au_groupe():
    faits = {"nom_entreprise": ["le groupe Rexel"], "type_evenement": ["le groupe Rexel condamné à une amende"]}
    decision, raison = rattacher(faits, ID_REXEL_FR)
    assert decision == "groupe" and "groupe" in raison
    c = regle_etape6([], ["40 résultats de recherche"], [], "02/12/2026",
                     [{"type": "condamnation", "date": "2024", "raison": raison, "url": "https://presse.test/rexel"}])
    assert c.statut != Statut.NON_SATISFAIT and c.regle == "R6.7"
    assert len(c.alertes) == 1 and "événement visant le groupe (société mère)" in c.alertes[0].message


def test_groupe_avec_la_societe_mere_gleif():
    ident = Identite(numero="1", noms=["ABB France"], ville=None, groupe=noms_groupe(["ABB France"], ["ABB Ltd"]))
    assert rattacher({"nom_entreprise": ["ABB Ltd"]}, ident)[0] == "groupe"


def test_quatre_cas_inchanges_pour_rexel_france():
    assert rattacher({"siren": ["309 304 616"], "nom_entreprise": ["Rexel"]}, ID_REXEL_FR)[0] == "rattache"
    assert rattacher({"siren": ["479973513"], "nom_entreprise": ["Rexel"]}, ID_REXEL_FR)[0] == "ecarte"
    assert rattacher({"nom_entreprise": ["Rexel France"], "ville": ["Paris"]}, ID_REXEL_FR)[0] == "rattache"
    assert rattacher({"nom_entreprise": ["Rexel France"], "ville": ["Lille"]}, ID_REXEL_FR)[0] == "non_rattache"


def test_homonyme_etngroup_reste_non_rattache_et_autre_siren_ecarte():
    ident = Identite(numero=ID.numero, noms=ID.noms, ville=ID.ville, dirigeants=ID.dirigeants,
                     groupe=noms_groupe(ID.noms, []))
    assert rattacher({"nom_entreprise": ["Etngroup"], "ville": ["Lyon"]}, ident)[0] == "non_rattache"
    assert rattacher({"siren": ["552100554"], "nom_entreprise": ["Etngroup"]}, ident)[0] == "ecarte"
