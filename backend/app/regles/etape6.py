"""Règles de l'étape 6 · Événements négatifs (sans LLM, fonctions pures).

Rattachement : faits de chaque article comparés à l'identité de l'étape 0.
- même SIREN → rattaché ;
- SIREN différent → écarté (raison gardée) ;
- nom + même ville ou même dirigeant → rattaché ;
- l'article vise le GROUPE (sans le SIREN de l'entité) : le nom cité est celui de la société mère
  (GLEIF) ou le nom du groupe (le nom de l'entité sans « France » : « Rexel » pour « Rexel France »)
  → « rattaché au groupe » : affiché avec l'alerte À EXAMINER, jamais NON SATISFAIT ;
- nom seul → « articles non rattachés (homonymes possibles) », sans alerte ;
- le « fabricant » (ou importateur) d'un produit est traité comme le nom de l'entreprise ;
- marque ou fabricant IDENTIQUE au nom du fournisseur après normalisation (comme RappelConso) →
  rattaché, « homonyme possible : à vérifier » (À EXAMINER) ; un nom seulement proche ne suffit pas ;
- aucun nom d'entreprise extrait → pas de rattachement, pas d'alerte.
Statut : un événement rattaché (à l'entité ou au groupe) → À EXAMINER ; rien → VÉRIFIÉ + sources
consultées ; une source en panne → INFORMATION INSUFFISANTE.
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
    groupe: list[str] = field(default_factory=list)  # société mère (GLEIF) et nom du groupe


MOTS_GROUPE = {"groupe", "group", "le", "la"}
PAYS_DANS_LE_NOM = {"france"}


def _nom_groupe(nom: str) -> str:
    """« Groupe Rexel » → « rexel » ; « REXEL S.A. » → « rexel »."""
    return " ".join(m for m in normaliser_nom(nom).split() if m not in MOTS_GROUPE)


def noms_groupe(noms_entite: list[str], societes_meres: list[str]) -> list[str]:
    """Noms qui désignent le groupe : sociétés mères (GLEIF) et nom de l'entité sans « France »
    (« Rexel France » → « Rexel »). Rien si le nom ne contient pas « France »."""
    res = [m for m in societes_meres if m]
    for n in noms_entite:
        mots = normaliser_nom(n).split()
        sans_pays = [m for m in mots if m not in PAYS_DANS_LE_NOM]
        if sans_pays and len(sans_pays) < len(mots):
            res.append(" ".join(sans_pays))
    return list(dict.fromkeys(res))


def _vise_le_groupe(nom: str, ident: Identite) -> bool:
    n = _nom_groupe(nom)
    if not n or any(_nom_groupe(x) == n for x in ident.noms):
        return False  # c'est le nom de l'entité elle-même
    return any(n == _nom_groupe(g) or fuzz.token_sort_ratio(n, _nom_groupe(g)) >= 90 for g in ident.groupe)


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

    décision : « rattache », « groupe », « ecarte » ou « non_rattache ».
    """
    sirens = {re.sub(r"\D", "", v) for v in faits.get("siren", []) if len(re.sub(r"\D", "", v)) in (9, 14)}
    sirens = {s[:9] for s in sirens}
    if ident.numero and sirens:
        if ident.numero in sirens:
            return "rattache", f"même SIREN ({ident.numero})"
        return "ecarte", f"SIREN différent ({', '.join(sorted(sirens))})"
    noms = faits.get("nom_entreprise", []) + faits.get("fabricant", [])
    groupe = next((n for n in noms if _vise_le_groupe(n, ident)), None)
    nom_ok = any(_proche(n, x) for n in noms for x in ident.noms if not _vise_le_groupe(n, ident))
    if nom_ok:
        if ident.ville and any(normaliser_nom(v) == normaliser_nom(ident.ville) for v in faits.get("ville", [])):
            return "rattache", f"même nom et même ville ({ident.ville})"
        if any(_proche(d, x, 90) for d in faits.get("dirigeant", []) for x in ident.dirigeants):
            return "rattache", "même nom et même dirigeant"
    cibles = {normaliser_nom(x) for x in ident.noms if len(normaliser_nom(x)) >= 3}
    for champ in ("marque", "fabricant"):
        if any(normaliser_nom(v) in cibles for v in faits.get(champ, [])):
            return "rattache", f"{champ} identique au nom du fournisseur (homonyme possible : à vérifier)"
    if groupe:
        return "groupe", f"l'article vise le groupe « {groupe} » (société mère), pas l'entité elle-même"
    if nom_ok:
        return "non_rattache", "nom seul (homonyme possible)"
    return "non_rattache", "nom de l'entreprise non cité"


@dataclass
class ConclusionEtape6:
    statut: Statut
    regle: str
    raisons: list[str]
    alertes: list[Alerte]
    manque: list[str]


def regle_etape6(evenements: list[dict], sources_consultees: list[str], pannes: list[str],
                 date_jour: str, evenements_groupe: list[dict] | None = None) -> ConclusionEtape6:
    evenements_groupe = evenements_groupe or []
    if evenements or evenements_groupe:
        alertes = [Alerte(code=f"evenement_{i}", regle="R6.5",
                          message=f"{e['type']} ({e.get('date') or 'date inconnue'}) : {e['raison']} — {e['url']}",
                          preuves=e.get("preuves", []))
                   for i, e in enumerate(evenements, start=1)]
        alertes += [Alerte(code=f"evenement_groupe_{i}", regle="R6.7",
                           message=f"événement visant le groupe (société mère) : {e['type']} "
                                   f"({e.get('date') or 'date inconnue'}) : {e['raison']} — {e['url']}",
                           preuves=e.get("preuves", []))
                    for i, e in enumerate(evenements_groupe, start=1)]
        raisons = []
        if evenements:
            raisons.append(f"{len(evenements)} événement(s) négatif(s) rattaché(s) au fournisseur")
        if evenements_groupe:
            raisons.append(f"{len(evenements_groupe)} événement(s) négatif(s) visant le groupe (société mère)")
        manque = [f"source indisponible : {p}" for p in pannes]
        return ConclusionEtape6(Statut.VERIFIE, "R6.5" if evenements else "R6.7", raisons, alertes, manque)
    if pannes:
        return ConclusionEtape6(Statut.INFO_INSUFFISANTE, "R6.6",
                                ["recherche incomplète : " + ", ".join(pannes)],
                                [], [f"source indisponible : {p}" for p in pannes])
    return ConclusionEtape6(Statut.VERIFIE, "R6.0",
                            [f"aucun événement trouvé dans : {', '.join(sources_consultees)}, le {date_jour}"],
                            [], [])
