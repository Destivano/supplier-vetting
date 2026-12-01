"""Étape 2 : sanctions, avec un extrait réel de la liste consolidée UE (réponse connue)."""

from pathlib import Path

from app.modeles import Statut
from app.regles.etape2 import IndexListe, NomCompare, apres_reponse, comparer
from app.sources.sanctions_ue import lire_csv
from app.modeles import ResultatEtape

EXTRAIT = Path(__file__).parent / "donnees" / "liste_ue_extrait.csv"


def index():
    date_liste, entrees = lire_csv(EXTRAIT.read_text(encoding="utf-8"))
    return date_liste, IndexListe(entrees)


def test_lecture_de_la_liste():
    date_liste, entrees = lire_csv(EXTRAIT.read_text(encoding="utf-8"))
    assert date_liste == "27/11/2026"
    raad = next(e for e in entrees if e["entree_id"] == "6396")
    assert raad["type_sujet"] == "enterprise" and len(raad["alias"]) >= 5


def test_entree_reelle_donne_a_examiner():
    date_liste, idx = index()
    c = comparer([NomCompare("Raad Automation Co.", "entreprise")], idx, date_liste)
    assert c.statut == Statut.INFO_INSUFFISANTE and c.alertes[0].code == "correspondance_sanction"
    assert c.correspondances[0]["entree_id"] == "6396"
    # le score est gardé à part (jamais montré)
    assert "score" not in c.correspondances[0] and c.scores


def test_ordre_des_mots_et_cyrillique():
    date_liste, idx = index()
    c = comparer([NomCompare("KAKIDZYANOV Igor", "dirigeant", personne=True)], idx, date_liste)
    assert len(c.correspondances) == 1


def test_homonyme_autre_annee_de_naissance_ecarte():
    date_liste, idx = index()
    c = comparer([NomCompare("Igor Kakidzyanov", "dirigeant", personne=True, annee_naissance=1962)],
                 idx, date_liste)
    assert c.statut == Statut.VERIFIE and not c.correspondances
    assert "1962" in c.ecartees[0]["raison_ecartee"] and "1980" in c.ecartees[0]["raison_ecartee"]


def test_personne_pas_comparee_aux_entreprises():
    date_liste, idx = index()
    c = comparer([NomCompare("Raad Automation", "dirigeant", personne=True)], idx, date_liste)
    assert not c.correspondances


def test_fournisseur_sans_correspondance_verifie():
    date_liste, idx = index()
    c = comparer([NomCompare("Electrotechnique de Normandie", "entreprise"),
                  NomCompare("Bertrand Bidard", "dirigeant", personne=True, annee_naissance=1968)],
                 idx, date_liste)
    assert c.statut == Statut.VERIFIE and c.regle == "R2.1"


def r2_en_pause():
    date_liste, idx = index()
    c = comparer([NomCompare("Raad Automation Co.", "entreprise")], idx, date_liste)
    return ResultatEtape(etape=2, statut=c.statut, alertes=c.alertes, regle=c.regle,
                         raisons=c.raisons, details={"correspondances": c.correspondances}), c


def test_apres_reponse():
    r2, c = r2_en_pause()
    cid = c.correspondances[0]["id"]
    assert apres_reponse(r2, {"reponses": {cid: "meme"}}).statut == Statut.NON_SATISFAIT
    assert apres_reponse(r2, {"reponses": {cid: "ne_sait_pas"}}).statut == Statut.INFO_INSUFFISANTE
    ok = apres_reponse(r2, {"reponses": {cid: "pas_meme"}, "acheteur_id": "a.martin"})
    assert ok.statut == Statut.VERIFIE and not ok.alertes
    assert any("écartée par l'acheteur a.martin" in x for x in ok.raisons)
