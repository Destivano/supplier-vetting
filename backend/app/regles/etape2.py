"""Règles de l'étape 2 · Sanctions (sans LLM, fonctions pures).

Comparaison : rapidfuzz, ordre des mots ignoré, seuil 85, sur l'entreprise, chaque dirigeant et la
société mère. Le score est enregistré mais jamais montré.
- aucune correspondance → VÉRIFIÉ, avec la liste et sa date ;
- année de naissance différente → correspondance écartée, raison gardée ;
- correspondance restante → À EXAMINER → pause.
Après la réponse de l'acheteur :
- même personne → NON SATISFAIT (arrêt, pas de passage outre) ;
- pas la même personne → VÉRIFIÉ + « écartée par l'acheteur X le … » ;
- je ne sais pas → INFORMATION INSUFFISANTE.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from rapidfuzz import fuzz, process

from ..extraction.normaliseur import normaliser_nom
from ..modeles import Alerte, ResultatEtape, Statut

SEUIL = 85


@dataclass
class NomCompare:
    nom: str
    type_nom: str  # entreprise, dirigeant, société mère
    personne: bool = False
    annee_naissance: int | None = None
    nationalite: str | None = None


def score_personne(a: str, b: str, **kwargs) -> float:
    """Personnes : ordre des mots ignoré, et le patronyme peut manquer d'un côté
    (« Igor Kakidzyanov » = « Igor Evgenevich Kakidzyanov »), si chaque nom a au moins 2 mots."""
    score = fuzz.token_sort_ratio(a, b)
    if len(a.split()) >= 2 and len(b.split()) >= 2:
        score = max(score, fuzz.token_set_ratio(a, b))
    return score


class IndexListe:
    """Index des alias normalisés (personnes et entreprises séparées)."""

    def __init__(self, entrees: list[dict]):
        self.entrees = entrees
        self.alias: dict[bool, list[tuple[str, int, str]]] = {True: [], False: []}
        for i, e in enumerate(entrees):
            personne = e.get("type_sujet") == "person"
            for a in e["alias"]:
                if a["nom_normalise"]:
                    self.alias[personne].append((a["nom_normalise"], i, a["nom"]))

    def chercher(self, n: NomCompare) -> list[tuple[dict, str, float]]:
        cible = normaliser_nom(n.nom)
        if len(cible) < 3:
            return []
        choix = self.alias[n.personne]
        trouves = process.extract(cible, [c[0] for c in choix],
                                  scorer=score_personne if n.personne else fuzz.token_sort_ratio,
                                  score_cutoff=SEUIL, limit=None)
        meilleurs: dict[int, tuple[dict, str, float]] = {}
        for _, score, k in trouves:
            _, i, alias = choix[k]
            if i not in meilleurs or score > meilleurs[i][2]:
                meilleurs[i] = (self.entrees[i], alias, float(score))
        return list(meilleurs.values())


def annees(naissances: list[str]) -> set[int]:
    res = set()
    for n in naissances:
        s = str(n)[:4]
        if s.isdigit():
            res.add(int(s))
    return res


@dataclass
class ConclusionEtape2:
    statut: Statut
    regle: str
    raisons: list[str]
    alertes: list[Alerte] = field(default_factory=list)
    correspondances: list[dict] = field(default_factory=list)
    ecartees: list[dict] = field(default_factory=list)
    scores: dict = field(default_factory=dict)


def comparer(noms: list[NomCompare], index: IndexListe, date_liste: str | None) -> ConclusionEtape2:
    correspondances, ecartees, scores = [], [], {}
    for n in noms:
        for entree, alias, score in index.chercher(n):
            cid = f"{entree['entree_id']}:{normaliser_nom(n.nom).replace(' ', '-')}"
            if any(c["id"] == cid for c in correspondances + ecartees):
                continue
            c = {
                "id": cid, "entree_id": entree["entree_id"], "nom_compare": n.nom,
                "type_nom": n.type_nom, "nom_liste": alias,
                "alias": [a["nom"] for a in entree["alias"]][:15],
                "naissance_liste": entree.get("naissance", []),
                "nationalite_liste": entree.get("nationalite", []),
                "reglement": entree.get("reglement"), "reference": entree.get("reference"),
                "naissance_fournisseur": str(n.annee_naissance) if n.annee_naissance else None,
                "nationalite_fournisseur": n.nationalite, "date_liste": date_liste,
            }
            scores[cid] = score
            ans = annees(entree.get("naissance", []))
            if n.personne and n.annee_naissance and ans and n.annee_naissance not in ans:
                c["raison_ecartee"] = (f"année de naissance différente : {n.annee_naissance} "
                                       f"≠ {', '.join(str(a) for a in sorted(ans))}")
                ecartees.append(c)
            else:
                correspondances.append(c)
    compares = ", ".join(f"{n.nom} ({n.type_nom})" for n in noms)
    raisons = [f"noms comparés à la liste UE du {date_liste} : {compares}"]
    raisons += [f"correspondance écartée : {c['nom_compare']} / {c['nom_liste']} — {c['raison_ecartee']}"
                for c in ecartees]
    if not correspondances:
        return ConclusionEtape2(Statut.VERIFIE, "R2.1", raisons + ["aucune correspondance"],
                                correspondances=[], ecartees=ecartees, scores=scores)
    alertes = [Alerte(code="correspondance_sanction", regle="R2.2",
                      message=f"{len(correspondances)} correspondance(s) possible(s) avec la liste UE : "
                              + "; ".join(f"{c['nom_compare']} / {c['nom_liste']}" for c in correspondances))]
    return ConclusionEtape2(Statut.INFO_INSUFFISANTE, "R2.2",
                            raisons + ["correspondance possible : réponse de l'acheteur attendue"],
                            alertes, correspondances, ecartees, scores)


def apres_reponse(r2: ResultatEtape, choix: dict, quand: datetime | None = None) -> ResultatEtape:
    """Statut final de l'étape 2 après la réponse de l'acheteur (une par correspondance)."""
    reponses: dict = choix.get("reponses", {})
    acheteur = choix.get("acheteur_id", "acheteur")
    quand = quand or datetime.now()
    res = r2.model_copy(deep=True)
    res.alertes = []
    res.details["reponses_acheteur"] = reponses
    valeurs = set(reponses.values())
    corr = {c["id"]: c for c in r2.details.get("correspondances", [])}
    if "meme" in valeurs:
        res.statut, res.regle = Statut.NON_SATISFAIT, "R2.3"
        res.raisons.append("sanction confirmée par l'acheteur (même personne) : interdiction légale, "
                           "pas de passage outre")
    elif "ne_sait_pas" in valeurs:
        res.statut, res.regle = Statut.INFO_INSUFFISANTE, "R2.5"
        res.raisons.append("l'acheteur ne sait pas si c'est la même personne")
        res.manque = res.manque + ["confirmation de la correspondance avec la liste UE"]
    else:
        res.statut, res.regle = Statut.VERIFIE, "R2.4"
        for cid in reponses:
            c = corr.get(cid, {})
            res.raisons.append(f"correspondance {c.get('nom_compare')} / {c.get('nom_liste')} écartée "
                               f"par l'acheteur {acheteur} le {quand:%d/%m/%Y}")
    for i in res.details.get("indicateurs", []):  # la ligne de la liste suit le statut final
        if i.get("nom") == "Liste UE des sanctions":
            i["statut"], i["regle"] = res.statut.value, res.regle
    return res
