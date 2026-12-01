"""Règles de l'étape 1 · Existence légale (sans LLM, fonctions pures).

- active + aucune procédure → VÉRIFIÉ ;
- cessée → NON SATISFAIT (arrêt) ;
- liquidation judiciaire en cours → NON SATISFAIT (même traitement qu'une entreprise cessée) ;
- active + redressement (ou sauvegarde, ou plan) → VÉRIFIÉ + À EXAMINER (pause) ;
- le registre fait foi sur le site.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..modeles import Alerte, Statut


def classer_procedure(nature: str, famille: str = "") -> str | None:
    t = f"{nature} {famille}".lower()
    if "clôture" in t or "cloture" in t or "mettant fin" in t or "fin de la procédure" in t:
        return "cloture"
    if "liquidation" in t:
        return "liquidation"
    if "redressement" in t or "sauvegarde" in t or "plan" in t:
        return "redressement"
    return None  # avis sans effet sur l'état (ex. dépôt de l'état des créances)


def procedure_en_cours(avis: list[dict]) -> dict | None:
    """Le dernier avis qui change l'état (liste triée du plus récent au plus ancien)."""
    for a in avis:
        type_ = classer_procedure(a.get("nature", ""), a.get("famille", ""))
        if type_ is None:
            continue
        return None if type_ == "cloture" else {**a, "type": type_}
    return None


@dataclass
class ConclusionEtape1:
    statut: Statut
    regle: str
    raisons: list[str]
    alertes: list[Alerte] = field(default_factory=list)
    manque: list[str] = field(default_factory=list)


def regle_etape1(etat: str | None, avis: list[dict] | None, *, registre: str,
                 site_en_ligne: bool = False) -> ConclusionEtape1:
    """etat : « active », « cessee » ou None (pas de registre) ; avis None = source en panne."""
    if etat is None:
        if site_en_ligne:
            return ConclusionEtape1(Statut.DECLARE, "R1.6",
                                    ["aucun registre accessible : seul le site montre une activité"],
                                    manque=["état administratif officiel"])
        return ConclusionEtape1(Statut.INFO_INSUFFISANTE, "R1.5",
                                ["aucun registre accessible et aucun site en ligne"],
                                manque=["état administratif officiel"])
    if etat == "cessee":
        return ConclusionEtape1(Statut.NON_SATISFAIT, "R1.2",
                                [f"{registre} : entreprise cessée (le registre fait foi)"])
    if avis is None:
        return ConclusionEtape1(Statut.INFO_INSUFFISANTE, "R1.7",
                                [f"{registre} : entreprise active",
                                 "procédures collectives non vérifiées (source indisponible)"],
                                manque=["procédures collectives"])
    proc = procedure_en_cours(avis)
    if proc and proc["type"] == "liquidation":
        return ConclusionEtape1(Statut.NON_SATISFAIT, "R1.3",
                                [f"liquidation judiciaire : {proc['nature']} (publié le {proc['date']})"])
    if proc and proc["type"] == "redressement":
        return ConclusionEtape1(
            Statut.VERIFIE, "R1.4", [f"{registre} : entreprise active"],
            alertes=[Alerte(code="procedure_collective", regle="R1.4",
                            message=f"procédure collective en cours : {proc['nature']} "
                                    f"(publié le {proc['date']})")])
    raisons = [f"{registre} : entreprise active", "aucune procédure collective en cours"]
    if avis:
        raisons.append(f"{len(avis)} avis de procédure collective anciens, clos")
    return ConclusionEtape1(Statut.VERIFIE, "R1.1", raisons)
