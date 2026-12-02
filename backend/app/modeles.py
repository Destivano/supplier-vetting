"""Objets échangés entre les briques (Pydantic v2). Voir DESIGN.md § 7."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

VERSION_REGLES = "2026-12-01.1"


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


class Statut(str, Enum):
    # Statuts des étapes 1 à 6
    VERIFIE = "VÉRIFIÉ"
    DECLARE = "DÉCLARÉ"
    NON_SATISFAIT = "NON SATISFAIT"
    CONTRADICTOIRE = "CONTRADICTOIRE"
    INFO_INSUFFISANTE = "INFORMATION INSUFFISANTE"
    # Statuts propres à l'étape 0
    IDENTIFIE = "IDENTIFIÉ"
    AMBIGU = "AMBIGU"
    NON_VERIFIABLE = "NON VÉRIFIABLE"
    INTROUVABLE = "INTROUVABLE"


A_EXAMINER = "À EXAMINER"


class Etat(str, Enum):
    CREEE = "creee"
    IDENTIFICATION = "identification"
    PAUSE_IDENTIFICATION = "pause_identification"
    EXISTENCE = "existence"
    PAUSE_EXISTENCE = "pause_existence"
    SANCTIONS = "sanctions"
    PAUSE_SANCTIONS = "pause_sanctions"
    ETAPES_PARALLELES = "etapes_paralleles"
    SYNTHESE = "synthese"
    EN_ATTENTE_DECISION = "en_attente_decision"
    DECIDEE = "decidee"
    ERREUR = "erreur"


ETATS_PAUSE = {Etat.PAUSE_IDENTIFICATION, Etat.PAUSE_EXISTENCE, Etat.PAUSE_SANCTIONS}


# ---------------------------------------------------------------------------
# Demande
# ---------------------------------------------------------------------------

class DemandeEvaluation(BaseModel):
    nom: str = Field(min_length=1, max_length=200)
    pays: str = Field(description="Code ISO à 2 lettres (FR, PL, FI…) ou « inconnu »")
    site: str | None = None
    produit: str | None = None
    montant: float | None = Field(default=None, gt=0)
    acheteur_id: str = "acheteur-demo"
    parent_id: int | None = None

    @field_validator("nom")
    @classmethod
    def _nom(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("le nom est obligatoire")
        return v

    @field_validator("pays")
    @classmethod
    def _pays(cls, v: str) -> str:
        v = (v or "").strip()
        if not v or v.lower() in {"inconnu", "non précisé", "non precise", "?"}:
            return "inconnu"
        return NOMS_PAYS_VERS_CODE.get(v.lower(), v.upper()[:2])

    @field_validator("site", "produit")
    @classmethod
    def _vide(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


NOMS_PAYS_VERS_CODE = {
    "france": "FR", "pologne": "PL", "poland": "PL", "finlande": "FI", "finland": "FI",
    "chine": "CN", "china": "CN", "turquie": "TR", "turkey": "TR", "italie": "IT",
    "italy": "IT", "allemagne": "DE", "germany": "DE", "espagne": "ES", "spain": "ES",
    "belgique": "BE", "belgium": "BE", "royaume-uni": "GB", "united kingdom": "GB",
    "états-unis": "US", "etats-unis": "US", "usa": "US", "suisse": "CH",
}

NOMS_PAYS = {
    "FR": "France", "PL": "Pologne", "FI": "Finlande", "CN": "Chine", "TR": "Turquie",
    "IT": "Italie", "DE": "Allemagne", "ES": "Espagne", "BE": "Belgique", "GB": "Royaume-Uni",
    "US": "États-Unis", "CH": "Suisse", "NL": "Pays-Bas", "PT": "Portugal", "SE": "Suède",
    "inconnu": "inconnu",
}

NOMS_PAYS_EN = {
    "FR": "France", "PL": "Poland", "FI": "Finland", "CN": "China", "TR": "Turkey",
    "IT": "Italy", "DE": "Germany", "ES": "Spain", "BE": "Belgium", "GB": "United Kingdom",
    "US": "United States", "CH": "Switzerland", "NL": "Netherlands", "PT": "Portugal",
    "SE": "Sweden",
}


# ---------------------------------------------------------------------------
# Sources et faits
# ---------------------------------------------------------------------------

class ReponseBrute(BaseModel):
    id: int | None = None
    source: str
    cle: str
    url: str
    statut_http: int
    recupere_le: datetime
    hash: str
    contenu: str
    texte_nettoye: str | None = None
    depuis_cache: bool = False
    perimee: bool = False  # nouvel appel en panne : ancienne réponse gardée

    def json_contenu(self) -> Any:
        return json.loads(self.contenu)

    def source_utilisee(self, nom: str | None = None) -> "SourceUtilisee":
        return SourceUtilisee(
            nom=nom or self.source, url=self.url, recupere_le=self.recupere_le,
            source_cache_id=self.id, perimee=self.perimee, statut_http=self.statut_http,
        )


class SourceUtilisee(BaseModel):
    nom: str
    url: str
    recupere_le: datetime | None = None
    source_cache_id: int | None = None
    perimee: bool = False
    statut_http: int | None = None
    erreur: str | None = None


class Preuve(BaseModel):
    """L'endroit exact d'une source qui prouve une ligne affichée.

    Soit une citation (le passage tel qu'il est écrit), soit un champ JSON (chemin + valeur).
    « ouvrir » : page d'origine surlignée (#:~:text=…) ou page publique officielle ;
    source_cache_id : la copie enregistrée, qui fait foi.
    """
    libelle: str | None = None  # ex. « CA lu dans les comptes » (renvoi vers une valeur utilisée)
    source_cache_id: int | None = None
    url: str = ""
    recupere_le: datetime | None = None
    citation: str | None = None
    champ_json: str | None = None  # ex. « valid », « results.0.siren »
    valeur: str | None = None
    lien_officiel: str | None = None
    ouvrir: str | None = None


class TextePage(BaseModel):
    url: str
    hash: str
    texte: str
    source_cache_id: int | None = None
    recupere_le: datetime | None = None
    champ_json: str | None = None  # texte lu dans un champ d'une réponse JSON (ex. article Tavily)


class FaitExtrait(BaseModel):
    """Sortie brute du LLM : jamais un statut."""
    champ: str
    valeur: str
    citation: str
    url: str = ""

    @field_validator("valeur", "citation", mode="before")
    @classmethod
    def _texte(cls, v: Any) -> str:
        return "" if v is None else str(v)


class FaitVerifie(FaitExtrait):
    etape: int = 0
    hash_texte: str = ""
    version_prompt: str = ""
    modele: str = ""
    source_cache_id: int | None = None
    recupere_le: datetime | None = None
    id: int | None = None
    passage: str = ""  # la citation telle qu'elle est écrite dans le texte de la page
    preuve: Preuve | None = None


# ---------------------------------------------------------------------------
# Identité
# ---------------------------------------------------------------------------

class Dirigeant(BaseModel):
    nom: str
    prenoms: str = ""
    annee_naissance: int | None = None
    qualite: str = ""
    type: Literal["physique", "morale"] = "physique"

    @property
    def nom_complet(self) -> str:
        return f"{self.prenoms} {self.nom}".strip()


class Candidat(BaseModel):
    schema_id: str  # siren, krs, ytunnus
    numero: str
    nom_legal: str
    adresse: str = ""
    code_postal: str = ""
    ville: str = ""
    actif: bool | None = None
    niveau: str = "D"  # A, B, C, D
    raisons: list[str] = []
    source_url: str = ""
    source_cache_id: int | None = None
    recupere_le: datetime | None = None
    site: str | None = None  # site qui a permis le lien (niveaux A et B)
    categorie: str = ""  # GE, ETI, PME… (registre français)
    nb_etablissements: int | None = None
    preuves: list[Preuve] = []

    @property
    def cle(self) -> str:
        return f"{self.schema_id}:{self.numero}"


class EntiteRetenue(BaseModel):
    cle: str  # ex. fr:siren:670500412, ou cn:nom:moore-automation
    pays: str
    schema_id: str | None = None
    numero: str | None = None
    nom_legal: str
    adresse: str = ""
    code_postal: str = ""
    ville: str = ""
    dirigeants: list[Dirigeant] = []
    lei: str | None = None
    societe_mere: list[dict] = []
    site: str | None = None
    domaine: str | None = None
    niveau_preuve: str | None = None
    plafond: Statut | None = None
    code_activite: str | None = None  # code NACE / NAF / PKD / TOL
    libelle_activite: str | None = None
    date_creation: str | None = None
    registre: dict = {}  # données du registre utiles aux étapes suivantes
    source_registre_id: int | None = None


# ---------------------------------------------------------------------------
# Résultats
# ---------------------------------------------------------------------------

class Alerte(BaseModel):
    code: str
    message: str
    regle: str = ""
    preuves: list[Preuve] = []


class ResultatEtape(BaseModel):
    etape: int
    statut: Statut
    alertes: list[Alerte] = []
    regle: str = ""
    raisons: list[str] = []
    faits: list[FaitVerifie] = []
    manque: list[str] = []
    sources: list[SourceUtilisee] = []
    details: dict = {}
    details_internes: dict = {}  # enregistré, jamais montré (ex. score rapidfuzz)
    version_regles: str = VERSION_REGLES
    duree_ms: int | None = None
    cree_le: datetime = Field(default_factory=maintenant)


class DecisionControle(BaseModel):
    decision: Literal["ARRET", "PAUSE", "CONTINUER"]
    raison: str
    plafond: Statut | None = None
    type_pause: str | None = None  # identification, existence, sanctions


class PointExamen(BaseModel):
    cle: str
    etape: int
    type: str  # À EXAMINER, CONTRADICTOIRE, NON SATISFAIT
    message: str
    regle: str = ""
    preuves: list[Preuve] = []


class Synthese(BaseModel):
    statuts: dict[int, str]
    points: list[PointExamen]
    manques: list[str]
    plafond: Statut | None = None
    arret: dict | None = None
    etapes_non_lancees: list[int] = []


class ProjetDecision(BaseModel):
    libelle: Literal["Favorable", "Favorable avec réserves", "À approfondir", "Arrêté"]
    phrases: list[str]
    points: list[PointExamen]
    valider_possible: bool
    version_regles: str = VERSION_REGLES


class ActionAcheteur(BaseModel):
    id: int | None = None
    evaluation_id: int | None = None
    acheteur_id: str = "acheteur-demo"
    type: Literal["choix_pause", "examen", "decision", "correction"]
    etape: int | None = None
    affiche: dict = {}
    valeur: Any = None
    commentaire: str | None = None
    version_regles: str = VERSION_REGLES
    cree_le: datetime | None = None
