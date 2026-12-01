"""Vérificateur de citation.

Garde un fait seulement si :
1. la citation existe mot pour mot dans le texte (après normalisation des espaces, de la casse
   et des apostrophes) ;
2. la citation contient la valeur.
Il vérifie « le site l'a dit », pas « c'est vrai ».
"""

from __future__ import annotations

import re
import unicodedata

from ..modeles import FaitExtrait, FaitVerifie, TextePage

_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "`": "'", "´": "'", "ʼ": "'",
                              "“": '"', "”": '"', "«": '"', "»": '"',
                              "–": "-", "—": "-", "‑": "-", " ": " ", " ": " "})


def normaliser_texte(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").translate(_APOSTROPHES).lower()
    return re.sub(r"\s+", " ", s).strip()


def _sans_espaces(s: str) -> str:
    return re.sub(r"[\s.\-]", "", s)


def verifier_fait(fait: FaitExtrait, texte: str) -> tuple[bool, str]:
    citation = normaliser_texte(fait.citation).strip(" .\"'")
    valeur = normaliser_texte(fait.valeur).strip(" .\"'")
    if not citation or not valeur:
        return False, "citation ou valeur vide"
    if citation not in normaliser_texte(texte):
        return False, "citation absente du texte"
    if valeur not in citation and _sans_espaces(valeur) not in _sans_espaces(citation):
        return False, "valeur absente de la citation"
    return True, "citation trouvée mot pour mot"


def verifier_faits(faits: list[FaitExtrait], page: TextePage, *, etape: int, version_prompt: str,
                   modele: str) -> tuple[list[FaitVerifie], list[dict]]:
    """Renvoie (faits gardés, faits rejetés avec la raison)."""
    gardes, rejetes = [], []
    for f in faits:
        ok, raison = verifier_fait(f, page.texte)
        if ok:
            gardes.append(FaitVerifie(
                **f.model_dump(), etape=etape, hash_texte=page.hash, version_prompt=version_prompt,
                modele=modele, source_cache_id=page.source_cache_id, recupere_le=page.recupere_le))
        else:
            rejetes.append({"champ": f.champ, "valeur": f.valeur, "url": page.url, "raison": raison})
    return gardes, rejetes
