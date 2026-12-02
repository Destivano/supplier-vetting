"""Synthèse (règles, sans LLM) : range les statuts, les points à examiner et ce qui manque."""

from __future__ import annotations

from .modeles import A_EXAMINER, PointExamen, ResultatEtape, Statut, Synthese

NOMS_ETAPES = {
    0: "Identité", 1: "Existence légale", 2: "Sanctions", 3: "Signaux de fraude",
    4: "Type et produits", 5: "Solidité", 6: "Événements négatifs",
}


def points_a_examiner(resultats: dict[int, ResultatEtape]) -> list[PointExamen]:
    """Chaque À EXAMINER, CONTRADICTOIRE et NON SATISFAIT demande « J'ai examiné »."""
    points = []
    for n in sorted(resultats):
        r = resultats[n]
        if r.statut in (Statut.CONTRADICTOIRE, Statut.NON_SATISFAIT):
            # Preuves : celles des lignes qui portent ce statut (ex. l'identifiant du site).
            preuves = [pr for i in (r.details or {}).get("indicateurs", []) or []
                       if i.get("statut") == r.statut.value for pr in i.get("preuves", [])]
            points.append(PointExamen(
                cle=f"{n}:statut", etape=n, type=r.statut.value, regle=r.regle,
                message=r.raisons[0] if r.raisons else r.statut.value, preuves=preuves))
        for a in r.alertes:
            points.append(PointExamen(cle=f"{n}:{a.code}", etape=n, type=A_EXAMINER,
                                      message=a.message, regle=a.regle, preuves=a.preuves))
    return points


def synthese(resultats: dict[int, ResultatEtape], arret: dict | None = None,
             plafond: Statut | None = None) -> Synthese:
    manques = []
    for n in sorted(resultats):
        for m in resultats[n].manque:
            manques.append(f"Étape {n} · {NOMS_ETAPES[n]} : {m}")
    return Synthese(
        statuts={n: resultats[n].statut.value for n in sorted(resultats)},
        points=points_a_examiner(resultats),
        manques=manques,
        plafond=plafond,
        arret=arret,
        etapes_non_lancees=[n for n in range(7) if n not in resultats],
    )
