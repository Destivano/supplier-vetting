"""Projet de décision (règles) : table de DESIGN.md § 3, texte fait de phrases fixes.

- Favorable : rien à examiner, aucun CONTRADICTOIRE ni NON SATISFAIT ;
- Favorable avec réserves : au moins un À EXAMINER ou INFORMATION INSUFFISANTE ;
- À approfondir : au moins un CONTRADICTOIRE ou NON SATISFAIT ;
- Arrêté : introuvable, cessée ou sanction confirmée ; pas de bouton « Valider ».
Jamais « défavorable » : aucun refus automatique.
"""

from __future__ import annotations

from .modeles import A_EXAMINER, ProjetDecision, Statut, Synthese
from .synthese import NOMS_ETAPES


def projet_decision(s: Synthese) -> ProjetDecision:
    graves = [p for p in s.points if p.type in (Statut.CONTRADICTOIRE.value, Statut.NON_SATISFAIT.value)]
    alertes = [p for p in s.points if p.type == A_EXAMINER]
    insuffisants = [n for n, st in s.statuts.items() if st == Statut.INFO_INSUFFISANTE.value]
    non_verifiable = s.statuts.get(0) == Statut.NON_VERIFIABLE.value

    if s.arret:
        libelle = "Arrêté"
    elif graves:
        libelle = "À approfondir"
    elif alertes or insuffisants or non_verifiable:
        libelle = "Favorable avec réserves"
    else:
        libelle = "Favorable"

    phrases = []
    if s.arret:
        phrases.append(f"Évaluation arrêtée : {s.arret.get('raison')}.")
    n = len(s.points)
    phrases.append(f"Projet de décision : {libelle}. Points à examiner : {n}.")
    if non_verifiable:
        phrases.append("Identité non vérifiable dans un registre officiel : aucun statut ne dépasse DÉCLARÉ.")
    for p in s.points:
        phrases.append(f"Étape {p.etape} · {NOMS_ETAPES[p.etape]} — {p.type} : {p.message}"
                       + (f" (règle {p.regle})." if p.regle else "."))
    for e in insuffisants:
        phrases.append(f"Étape {e} · {NOMS_ETAPES[e]} — INFORMATION INSUFFISANTE : voir « ce qui manque ».")
    if s.etapes_non_lancees and s.arret:
        phrases.append("Étapes non lancées après l'arrêt : "
                       + ", ".join(str(e) for e in s.etapes_non_lancees) + ".")
    if libelle == "Favorable":
        phrases.append("Aucun point à examiner dans les sources consultées. "
                       "« Rien trouvé » veut dire « rien trouvé dans les sources consultées ».")
    return ProjetDecision(libelle=libelle, phrases=phrases, points=s.points,
                          valider_possible=libelle != "Arrêté")
