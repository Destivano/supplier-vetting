"""Règles de l'étape 6 · Événements négatifs (sans LLM, fonctions pures).

Rattachement : faits de chaque article comparés à l'identité de l'étape 0.
- même SIREN → rattaché ;
- SIREN différent → écarté (raison gardée) ;
- nom + même ville ou même dirigeant → rattaché ;
- nom seul → « articles non rattachés (homonymes possibles) », sans alerte.
Statut : un événement rattaché → À EXAMINER ; rien → VÉRIFIÉ + sources consultées ;
une source en panne → INFORMATION INSUFFISANTE.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from ..extraction.normaliseur import normaliser_nom
from ..modeles import Alerte, Statut

TYPES = ("condamnation", "fraude", "litige", "rappel")


@dataclass
class Identite:
    numero: str | None
    noms: list[str]
    ville: str | None
    dirigeants: list[str] = field(default_factory=list)


def _proche(a: str, b: str, seuil: int = 85) -> bool:
    na, nb = normaliser_nom(a), normaliser_nom(b)
    return bool(na and nb) and fuzz.token_set_ratio(na, nb) >= seuil


def type_evenement(valeur: str) -> str | None:
    v = valeur.lower()
    for t, mots in (("condamnation", ("condamn", "convict", "sentenc", "amende", "fine", "sanction")),
                    ("fraude", ("fraud", "escroq", "corruption", "blanchi", "scam")),
                    ("litige", ("litige", "procès", "proces", "lawsuit", "plainte", "dispute", "contentieux", "tribunal", "court")),
                    ("rappel", ("rappel", "recall", "retrait"))):
        if any(m in v for m in mots):
            return t
    return None


def rattacher(faits: dict[str, list[str]], ident: Identite) -> tuple[str, str]:
    """faits : champ → valeurs vérifiées de l'article. Renvoie (décision, raison).

    décision : « rattache », « ecarte » ou « non_rattache ».
    """
    sirens = {re.sub(r"\D", "", v) for v in faits.get("siren", []) if len(re.sub(r"\D", "", v)) in (9, 14)}
    sirens = {s[:9] for s in sirens}
    if ident.numero and sirens:
        if ident.numero in sirens:
            return "rattache", f"même SIREN ({ident.numero})"
        return "ecarte", f"SIREN différent ({', '.join(sorted(sirens))})"
    noms = faits.get("nom_entreprise", [])
    nom_ok = any(_proche(n, x) for n in noms for x in ident.noms)
    if not nom_ok:
        return "non_rattache", "nom de l'entreprise non cité"
    if ident.ville and any(normaliser_nom(v) == normaliser_nom(ident.ville) for v in faits.get("ville", [])):
        return "rattache", f"même nom et même ville ({ident.ville})"
    if any(_proche(d, x, 90) for d in faits.get("dirigeant", []) for x in ident.dirigeants):
        return "rattache", "même nom et même dirigeant"
    return "non_rattache", "nom seul (homonyme possible)"


@dataclass
class ConclusionEtape6:
    statut: Statut
    regle: str
    raisons: list[str]
    alertes: list[Alerte]
    manque: list[str]


def regle_etape6(evenements: list[dict], sources_consultees: list[str], pannes: list[str],
                 date_jour: str) -> ConclusionEtape6:
    if evenements:
        alertes = [Alerte(code=f"evenement_{i}", regle="R6.5",
                          message=f"{e['type']} ({e.get('date') or 'date inconnue'}) : {e['raison']} — {e['url']}")
                   for i, e in enumerate(evenements, start=1)]
        manque = [f"source indisponible : {p}" for p in pannes]
        return ConclusionEtape6(Statut.VERIFIE, "R6.5",
                                [f"{len(evenements)} événement(s) négatif(s) rattaché(s) au fournisseur"],
                                alertes, manque)
    if pannes:
        return ConclusionEtape6(Statut.INFO_INSUFFISANTE, "R6.6",
                                ["recherche incomplète : " + ", ".join(pannes)],
                                [], [f"source indisponible : {p}" for p in pannes])
    return ConclusionEtape6(Statut.VERIFIE, "R6.0",
                            [f"aucun événement trouvé dans : {', '.join(sources_consultees)}, le {date_jour}"],
                            [], [])
