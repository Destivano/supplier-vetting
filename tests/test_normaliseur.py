"""Normaliseur de noms : accents, formes juridiques, ordre des mots, cyrillique."""

from rapidfuzz import fuzz

from app.extraction.normaliseur import nom_present, normaliser_nom


def test_accents_et_casse():
    assert normaliser_nom("Électrotechnique de Normandie") == "electrotechnique de normandie"


def test_formes_juridiques_retirees():
    assert normaliser_nom("Int Technics Sp. z o.o.") == "int technics"
    assert normaliser_nom("INT TECHNICS SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ") == "int technics"
    assert normaliser_nom("Convertwell Oy Ab") == "convertwell"
    assert normaliser_nom("Moore Automation Limited") == "moore automation"
    assert normaliser_nom("Shaanxi Jiarongze Energy Equipment Co., Ltd.") == "shaanxi jiarongze energy equipment"
    assert normaliser_nom("Tec Global Enerji Ltd. Şti.") == "tec global enerji"
    assert normaliser_nom("ABB SAS") == "abb"


def test_ordre_des_mots_ignore_par_le_comparateur():
    a, b = normaliser_nom("Ivan Petrov"), normaliser_nom("PETROV Ivan")
    assert fuzz.token_sort_ratio(a, b) == 100


def test_cyrillique_translittere():
    assert normaliser_nom("Иван Петров") == "ivan petrov"
    assert fuzz.token_sort_ratio(normaliser_nom("Иван Петров"), normaliser_nom("Petrov Ivan")) == 100


def test_nom_present_mots_entiers():
    assert nom_present("Rexel", "Rexel France, distributeur de matériel électrique")
    assert not nom_present("ABB", "abbaye de Fontenay")
