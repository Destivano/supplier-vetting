"""Moteurs de règles : fonctions pures, sans réseau ni base de données, testées."""

from ..modeles import Statut


def plafonner(statut: Statut, plafond: Statut | None) -> Statut:
    """Étape 0 NON VÉRIFIABLE → aucun statut ne dépasse DÉCLARÉ."""
    if plafond == Statut.DECLARE and statut == Statut.VERIFIE:
        return Statut.DECLARE
    return statut


# Ordre de gravité pour combiner plusieurs indicateurs d'une même étape.
GRAVITE = {
    Statut.NON_SATISFAIT: 5, Statut.CONTRADICTOIRE: 4, Statut.INFO_INSUFFISANTE: 3,
    Statut.DECLARE: 2, Statut.VERIFIE: 1,
}


def combiner(statuts: list[Statut]) -> Statut:
    """Statut d'une étape à plusieurs indicateurs : le plus grave l'emporte."""
    if not statuts:
        return Statut.INFO_INSUFFISANTE
    return max(statuts, key=lambda s: GRAVITE.get(s, 0))
