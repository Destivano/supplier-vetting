"""Règles de l'étape 4 · Type et produits (sans LLM, fonctions pures).

Type (toujours) : type déclaré sur le site comparé au code d'activité du registre (NACE).
- site « fabricant » + code de fabrication (section C, divisions 10 à 33) → VÉRIFIÉ ;
- site « fabricant » + commerce de gros (46) → CONTRADICTOIRE ;
- site seul → DÉCLARÉ ;
- code d'activité seul → VÉRIFIÉ (le registre suffit) ;
- rien → INFORMATION INSUFFISANTE.
Produit (si l'acheteur l'a donné) : codes CPV. Pour chaque texte (produit recherché, familles du
site), le LLM choisit un code parmi les 10 plus proches ; `choix_cpv` garde ce code seulement s'il
est dans la liste. Produit sans code (recherche CPV ou LLM indisponible, aucun code ne convient,
code hors liste) → INFORMATION INSUFFISANTE. Même code ou même groupe (3 premiers chiffres) qu'une
famille du site → produit trouvé, au mieux DÉCLARÉ (seul le site l'affirme) ; sinon INFORMATION
INSUFFISANTE « non trouvé sur le site ».
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..modeles import Statut

MOTS_FABRICANT = ("fabri", "manufactur", "produc", "usine", "factory", "fertig", "hersteller",
                  "produkuj", "producent", "valmista", "üretici", "uretici", "makers", "we make",
                  "conçoit et réalise", "conception et réalisation")
MOTS_DISTRIBUTEUR = ("distribu", "revend", "négoc", "negoc", "grossiste", "wholesale", "reseller",
                     "dealer", "dystrybut", "jälleenmyy", "importateur", "importer", "trading",
                     "stockiste", "fournisseur de", "supplier of")
CHIFFRES_PREFIXE_CPV = 3


def categorie_type(valeur: str) -> str | None:
    """« Nous concevons et fabriquons… » → « fabricant » ; « distributeur » → « distributeur »."""
    v = valeur.lower()
    if any(m in v for m in MOTS_FABRICANT):
        return "fabricant"
    if any(m in v for m in MOTS_DISTRIBUTEUR):
        return "distributeur"
    return None


def division_nace(code: str | None) -> int | None:
    """« 46.69A » (NAF), « 46.69.Z » (PKD), « 71202 » (TOL) → 46, 46, 71."""
    if not code:
        return None
    chiffres = re.sub(r"\D", "", code)
    return int(chiffres[:2]) if len(chiffres) >= 2 else None


def nature_code(division: int | None) -> str | None:
    if division is None:
        return None
    if 10 <= division <= 33:
        return "fabrication"
    if division == 46:
        return "commerce de gros"
    return "autre"


@dataclass
class ConclusionType:
    statut: Statut
    regle: str
    raison: str


def regle_type(declares: set[str], code_activite: str | None) -> ConclusionType:
    nature = nature_code(division_nace(code_activite))
    texte_declare = " et ".join(sorted(declares)) if declares else None
    if "fabricant" in declares and nature == "fabrication":
        return ConclusionType(Statut.VERIFIE, "R4.1", f"le site dit « fabricant » et le code d'activité "
                                                      f"{code_activite} est une fabrication")
    if "fabricant" in declares and nature == "commerce de gros":
        return ConclusionType(Statut.CONTRADICTOIRE, "R4.2", f"le site dit « fabricant » mais le code "
                                                             f"d'activité {code_activite} est du commerce de gros")
    if declares and nature is None:
        return ConclusionType(Statut.DECLARE, "R4.3", f"seul le site le dit : {texte_declare}")
    if declares == {"distributeur"} and nature == "commerce de gros":
        return ConclusionType(Statut.VERIFIE, "R4.5", f"le site dit « distributeur » et le code "
                                                      f"d'activité {code_activite} est du commerce de gros")
    if declares:
        return ConclusionType(Statut.DECLARE, "R4.3", f"le site dit : {texte_declare} ; le code "
                                                      f"d'activité {code_activite} ne le confirme pas")
    if nature in ("fabrication", "commerce de gros"):
        return ConclusionType(Statut.VERIFIE, "R4.4", f"rien sur le site ; le registre suffit : code "
                                                      f"{code_activite} ({nature})")
    if nature == "autre":
        return ConclusionType(Statut.INFO_INSUFFISANTE, "R4.6", f"rien sur le site ; code d'activité "
                                                                f"{code_activite} (ni fabrication ni commerce de gros)")
    return ConclusionType(Statut.INFO_INSUFFISANTE, "R4.6", "ni le site ni le registre ne disent le type")


def meme_famille_cpv(a: str, b: str) -> bool:
    ca, cb = re.sub(r"\D", "", a)[:8], re.sub(r"\D", "", b)[:8]
    return ca == cb or ca[:CHIFFRES_PREFIXE_CPV] == cb[:CHIFFRES_PREFIXE_CPV]


def _chiffres_cpv(code: str) -> str:
    return re.sub(r"\D", "", code or "")[:8]


def choix_cpv(code_choisi: str | None,
              candidats: list[tuple[str, str, float]]) -> tuple[tuple[str, str] | None, str | None]:
    """Garde le code choisi par le LLM seulement s'il est dans la liste des codes les plus proches.
    Renvoie ((code, libellé), None) si accepté, sinon (None, raison)."""
    if not code_choisi:
        return None, f"aucun des {len(candidats)} codes CPV les plus proches ne décrit ce produit"
    cible = _chiffres_cpv(code_choisi)
    for code, libelle, _ in candidats:
        if len(cible) == 8 and _chiffres_cpv(code) == cible:
            return (code, libelle), None
    return None, f"code CPV {code_choisi} rejeté : absent de la liste des {len(candidats)} codes les plus proches"


def regle_produit(code_produit: tuple[str, str] | None,
                  familles: list[tuple[str, str, str]], absence: str | None = None) -> ConclusionType:
    """code_produit : (code, libellé) ; familles : [(famille du site, code, libellé)] ;
    absence : pourquoi le produit recherché n'a pas de code."""
    if code_produit is None:
        return ConclusionType(Statut.INFO_INSUFFISANTE, "R4.8",
                              f"produit recherché sans code CPV : {absence or 'recherche CPV indisponible'}")
    code, libelle = code_produit
    for famille, c, l in familles:
        if meme_famille_cpv(code, c):
            return ConclusionType(Statut.DECLARE, "R4.7",
                                  f"produit trouvé sur le site : « {famille} » (CPV {c} {l}) ≈ produit "
                                  f"recherché (CPV {code} {libelle})")
    return ConclusionType(Statut.INFO_INSUFFISANTE, "R4.8",
                          f"produit non trouvé sur le site (produit recherché : CPV {code} {libelle})")
