"""Normaliseur de noms : la même fonction des deux côtés (fournisseur et listes).

Minuscules, sans accents ni ponctuation, sans formes juridiques, translittération (cyrillique,
grec… → latin).
"""

from __future__ import annotations

import re

from unidecode import unidecode

FORMES_JURIDIQUES = {
    # France
    "sas", "sasu", "sarl", "sa", "eurl", "snc", "sca", "sci", "scop", "selarl", "ste", "societe",
    # Allemagne, Suisse, Autriche
    "gmbh", "ag", "kg", "ohg", "ug", "mbh", "co",
    # Royaume-Uni, États-Unis, Chine, Hong Kong
    "ltd", "limited", "llc", "inc", "corp", "corporation", "plc", "llp", "company", "the",
    # Pays nordiques
    "oy", "oyj", "ab", "as", "asa", "aps",
    # Italie, Espagne, Portugal
    "spa", "srl", "srls", "sl", "sau", "lda",
    # Pays-Bas, Belgique
    "bv", "nv", "bvba", "sprl", "srl",
    # Pologne
    "sp", "z", "o", "oo", "spolka", "ograniczona", "ograniczonej", "odpowiedzialnoscia",
    "akcyjna", "komandytowa", "jawna",
    # Turquie
    "sti", "sirketi", "as", "ticaret", "sanayi", "ve",
}


def normaliser_nom(nom: str | None) -> str:
    if not nom:
        return ""
    s = unidecode(nom).lower()
    s = s.replace("&", " ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    mots = [m for m in s.split() if m not in FORMES_JURIDIQUES]
    return " ".join(mots)


def nom_present(nom: str, texte: str) -> bool:
    """Le nom normalisé apparaît-il (mots entiers) dans le texte normalisé ?"""
    n = normaliser_nom(nom)
    if not n:
        return False
    t = " " + normaliser_nom(texte) + " "
    return f" {n} " in t
