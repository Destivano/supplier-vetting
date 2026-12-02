"""Contrôle d'entrée : fonction pure, sans réseau ni base.

ResultatEtape des étapes 0 à 2 (+ choix de l'acheteur) → ARRÊT / PAUSE / CONTINUER,
avec la raison et le plafond.
"""

from __future__ import annotations

from .modeles import DecisionControle, ResultatEtape, Statut


def controle_entree(resultats: dict[int, ResultatEtape], choix: dict | None = None) -> DecisionControle:
    choix = choix or {}
    plafond = None

    r0 = resultats.get(0)
    if r0 is not None:
        if r0.statut == Statut.INTROUVABLE:
            if r0.regle == "R0.5" and r0.raisons:  # nom refusé par le registre : dire quoi faire
                return DecisionControle(decision="ARRET", raison=r0.raisons[-1])
            return DecisionControle(decision="ARRET", raison="entreprise introuvable (étape 0)")
        if r0.statut == Statut.AMBIGU:
            c = choix.get("identification")
            if c is None:
                return DecisionControle(decision="PAUSE", type_pause="identification",
                                        raison="plusieurs candidats possibles : l'acheteur choisit")
            if c.get("candidat") == "aucun":
                return DecisionControle(
                    decision="ARRET",
                    raison="aucun candidat retenu par l'acheteur : corriger la demande")
        if r0.statut == Statut.NON_VERIFIABLE:
            plafond = Statut.DECLARE

    r1 = resultats.get(1)
    if r1 is not None:
        if r1.statut == Statut.NON_SATISFAIT:
            return DecisionControle(decision="ARRET", plafond=plafond,
                                    raison="entreprise cessée ou en liquidation (étape 1)")
        if any(a.code == "procedure_collective" for a in r1.alertes):
            c = choix.get("existence")
            if c is None:
                return DecisionControle(decision="PAUSE", type_pause="existence", plafond=plafond,
                                        raison="procédure collective en cours : l'acheteur décide")
            if c.get("continuer") is False:
                return DecisionControle(decision="ARRET", plafond=plafond,
                                        raison="arrêt décidé par l'acheteur (procédure collective)")

    r2 = resultats.get(2)
    if r2 is not None:
        if r2.statut == Statut.NON_SATISFAIT:
            return DecisionControle(
                decision="ARRET", plafond=plafond,
                raison="sanction confirmée (étape 2) : interdiction légale, pas de passage outre")
        if any(a.code == "correspondance_sanction" for a in r2.alertes) and "sanctions" not in choix:
            return DecisionControle(decision="PAUSE", type_pause="sanctions", plafond=plafond,
                                    raison="correspondance possible avec la liste UE : même personne ?")

    raison = "continuer" if plafond is None else "continuer avec le plafond DÉCLARÉ (identité non vérifiable)"
    return DecisionControle(decision="CONTINUER", raison=raison, plafond=plafond)
