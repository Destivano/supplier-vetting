"""Règles de l'étape 3 · Signaux de fraude (sans LLM, fonctions pures).

- R3.1 identifiant du site ≠ identifiant du registre → CONTRADICTOIRE ;
- R3.2 code postal du site sans établissement correspondant → CONTRADICTOIRE ;
- R3.3 domaine de moins de 12 mois pour une entreprise de plus de 3 ans → À EXAMINER ;
- R3.4 TVA « non valide » dans VIES → À EXAMINER ;
- R3.5 entreprise créée il y a moins de 12 mois → À EXAMINER.
Statut : un CONTRADICTOIRE → CONTRADICTOIRE ; sinon une alerte → VÉRIFIÉ + À EXAMINER ;
sinon VÉRIFIÉ. Aucun site → signaux du site : INFORMATION INSUFFISANTE.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ..modeles import Alerte, Statut

MOIS_DOMAINE = 12
ANS_ENTREPRISE = 3
MOIS_CREATION = 12


def _date(s: str | None) -> date | None:
    try:
        return date.fromisoformat(s[:10]) if s else None
    except ValueError:
        return None


def age_jours(d: date | None, aujourdhui: date) -> int | None:
    return (aujourdhui - d).days if d else None


def mois(jours: int) -> int:
    return max(0, round(jours / 30.44))


@dataclass
class EntreeSignaux:
    aujourdhui: date
    site: str | None
    numero_registre: str | None
    numeros_site: list[str] = field(default_factory=list)  # identifiants valides lus sur le site
    code_postal_site: str | None = None
    etablissement_au_code_postal: bool | None = None  # None : pas vérifié
    date_domaine: str | None = None
    date_creation: str | None = None
    tva_valide: bool | None = None  # None : VIES indisponible ou pas de numéro
    plafond_non_verifiable: bool = False


@dataclass
class ConclusionEtape3:
    statut: Statut
    regle: str
    raisons: list[str]
    alertes: list[Alerte]
    manque: list[str]
    indicateurs: list[dict]


def regle_etape3(e: EntreeSignaux) -> ConclusionEtape3:
    contradictions, alertes, raisons, manque, ind = [], [], [], [], []

    # R3.1 identifiant du site ≠ registre
    autres = [n for n in e.numeros_site if e.numero_registre and n != e.numero_registre]
    if autres:
        contradictions.append(f"identifiant du site ({', '.join(autres)}) ≠ registre ({e.numero_registre})")
        ind.append({"nom": "Identifiant du site", "valeur": ", ".join(autres), "statut": "CONTRADICTOIRE", "regle": "R3.1"})
    elif e.numeros_site and e.numero_registre:
        ind.append({"nom": "Identifiant du site", "valeur": e.numero_registre, "statut": "VÉRIFIÉ", "regle": "R3.1"})

    # R3.2 adresse du site
    if e.code_postal_site and e.etablissement_au_code_postal is False:
        contradictions.append(f"code postal du site ({e.code_postal_site}) : aucun établissement du registre")
        ind.append({"nom": "Adresse du site", "valeur": e.code_postal_site, "statut": "CONTRADICTOIRE", "regle": "R3.2"})
    elif e.code_postal_site and e.etablissement_au_code_postal:
        ind.append({"nom": "Adresse du site", "valeur": e.code_postal_site, "statut": "VÉRIFIÉ", "regle": "R3.2"})

    # R3.3 âge du domaine
    j_dom = age_jours(_date(e.date_domaine), e.aujourdhui)
    j_ent = age_jours(_date(e.date_creation), e.aujourdhui)
    if j_dom is not None:
        recent = j_dom < MOIS_DOMAINE * 30.44
        ancienne = j_ent is not None and j_ent > ANS_ENTREPRISE * 365.25
        if recent and ancienne:
            alertes.append(Alerte(code="domaine_recent", regle="R3.3",
                                  message=f"domaine créé il y a {mois(j_dom)} mois (règle : moins de "
                                          f"{MOIS_DOMAINE} mois) pour une entreprise de plus de {ANS_ENTREPRISE} ans"))
        ind.append({"nom": "Date de création du domaine", "valeur": e.date_domaine,
                    "statut": "VÉRIFIÉ", "alerte": recent and ancienne, "regle": "R3.3"})
    elif e.site:
        manque.append("date de création du domaine (RDAP)")

    # R3.4 TVA
    if e.tva_valide is False:
        alertes.append(Alerte(code="tva_non_valide", regle="R3.4", message="numéro de TVA « non valide » dans VIES"))
        ind.append({"nom": "TVA (VIES)", "valeur": "non valide", "statut": "VÉRIFIÉ", "alerte": True, "regle": "R3.4"})
    elif e.tva_valide:
        ind.append({"nom": "TVA (VIES)", "valeur": "valide", "statut": "VÉRIFIÉ", "regle": "R3.4"})
    elif e.numero_registre:
        manque.append("validité de la TVA (VIES indisponible ou numéro inconnu)")

    # R3.5 entreprise récente
    if j_ent is not None and j_ent < MOIS_CREATION * 30.44:
        alertes.append(Alerte(code="entreprise_recente", regle="R3.5",
                              message=f"entreprise créée il y a {mois(j_ent)} mois (règle : moins de {MOIS_CREATION} mois)"))
    if e.date_creation:
        ind.append({"nom": "Date de création de l'entreprise", "valeur": e.date_creation, "statut": "VÉRIFIÉ",
                    "alerte": j_ent is not None and j_ent < MOIS_CREATION * 30.44, "regle": "R3.5"})

    if contradictions:
        statut, regle = Statut.CONTRADICTOIRE, "R3.1" if autres else "R3.2"
        raisons += contradictions
    elif not e.site:
        statut, regle = Statut.INFO_INSUFFISANTE, "R3.6"
        raisons.append("aucun site retenu : les signaux du site ne sont pas vérifiés")
        manque.append("site du fournisseur")
    elif e.numero_registre is None and not alertes and j_dom is None:
        statut, regle = Statut.INFO_INSUFFISANTE, "R3.6"
        raisons.append("pas de registre ni de date de domaine : aucun signal vérifiable")
    else:
        statut, regle = Statut.VERIFIE, (alertes[0].regle if alertes else "R3.0")
        raisons.append("aucune contradiction entre le site et les sources officielles"
                       if e.numero_registre else "aucune source officielle à comparer")
    return ConclusionEtape3(statut, regle, raisons, alertes, manque, ind)
