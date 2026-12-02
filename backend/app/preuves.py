"""Preuves : chaque ligne affichée renvoie à l'endroit exact de sa source.

Une preuve a deux liens :
1. « Ouvrir » : la page d'origine, surlignée à la phrase exacte (fragment de texte
   « #:~:text=… »), ou la page publique officielle quand la source est une API ;
2. « Copie enregistrée » : notre copie dans sources_cache, surlignée à la phrase citée ou au champ
   JSON. C'est elle qui fait foi : la page en ligne peut changer.

Fonctions pures en haut (testées) ; en bas, un petit lecteur qui relit les réponses enregistrées.
"""

from __future__ import annotations

import json
import unicodedata
from typing import Any
from urllib.parse import quote

from .modeles import FaitVerifie, Preuve, ReponseBrute

# Mêmes équivalences que le vérificateur de citation (apostrophes, guillemets, tirets, espaces).
_EQUIVALENCES = str.maketrans({"’": "'", "‘": "'", "`": "'", "´": "'", "ʼ": "'",
                               "“": '"', "”": '"', "«": '"', "»": '"',
                               "–": "-", "—": "-", "‑": "-", " ": " ", " ": " "})
MOTS_MAX_FRAGMENT = 8  # au-delà : forme « début,fin »
MOTS_BORD = 4

# Liens publics vérifiés à la main le 02/12/2026 (HTTP 200). Pas de lien sans vérification :
# la fiche annuaire-entreprises.data.gouv.fr refuse les vérifications automatiques (HTTP 403),
# elle n'est donc pas utilisée ; le KRS n'a pas de fiche publique par numéro (sauf l'API).
VIES_FORMULAIRE = "https://ec.europa.eu/taxation_customs/vies/#/vat-validation"


def _normaliser_avec_positions(texte: str) -> tuple[str, list[int]]:
    """Texte normalisé (comme le vérificateur) + position d'origine de chaque caractère."""
    sortie: list[str] = []
    positions: list[int] = []
    for i, c in enumerate(texte):
        n = unicodedata.normalize("NFKC", c).translate(_EQUIVALENCES).lower()
        for x in n:
            if x.isspace():
                if sortie and sortie[-1] != " ":
                    sortie.append(" ")
                    positions.append(i)
            else:
                sortie.append(x)
                positions.append(i)
    return "".join(sortie), positions


def normaliser(s: str) -> str:
    return _normaliser_avec_positions(s or "")[0].strip()


def trouver_position(citation: str, texte: str) -> tuple[int, int] | None:
    """Position (début, fin) dans le texte ORIGINAL du passage qui correspond à la citation,
    malgré les espaces, la casse, les apostrophes et les tirets différents."""
    cible = normaliser(citation).strip(" .\"'")
    if not cible or not texte:
        return None
    norm, positions = _normaliser_avec_positions(texte)
    i = norm.find(cible)
    if i < 0:
        return None
    return positions[i], positions[i + len(cible) - 1] + 1


def trouver_passage(citation: str, texte: str) -> str | None:
    """Le passage tel qu'il est écrit dans le texte (pas la citation normalisée)."""
    pos = trouver_position(citation, texte)
    return texte[pos[0]:pos[1]] if pos else None


def _encoder(s: str) -> str:
    # quote() laisse « - . _ ~ » : « - » a un sens dans un fragment de texte, on l'encode aussi.
    return quote(s, safe="").replace("-", "%2D")


def lien_fragment(url: str, passage: str | None) -> str:
    """URL + « #:~:text=… » : le navigateur ouvre la page surlignée à ce passage.

    Passage long (plus de 8 mots) → forme « début,fin » (4 premiers et 4 derniers mots).
    Si la page a changé, le navigateur ouvre simplement la page en haut.
    """
    base = (url or "").split("#", 1)[0]
    if not base or not passage or not passage.strip():
        return base
    mots = passage.split()
    if len(mots) > MOTS_MAX_FRAGMENT:
        fragment = f"{_encoder(' '.join(mots[:MOTS_BORD]))},{_encoder(' '.join(mots[-MOTS_BORD:]))}"
    else:
        fragment = _encoder(" ".join(mots))
    return f"{base}#:~:text={fragment}"


def _morceaux(chemin: str) -> list[str]:
    return [m for m in chemin.split(".") if m != ""] if chemin else []


def valeur_chemin(obj: Any, chemin: str) -> Any:
    """Valeur au chemin « results.0.siren ». Lève KeyError si le chemin n'existe pas."""
    for m in _morceaux(chemin):
        if isinstance(obj, list):
            if not m.isdigit() or int(m) >= len(obj):
                raise KeyError(chemin)
            obj = obj[int(m)]
        elif isinstance(obj, dict) and m in obj:
            obj = obj[m]
        else:
            raise KeyError(chemin)
    return obj


def chemin_json(obj: Any, cle: str | None, valeur: Any = None, dans: str = "") -> str | None:
    """Premier chemin (parcours en profondeur) où la clé vaut `valeur` (ou existe, si None),
    à l'intérieur du chemin `dans`. cle=None : n'importe quelle clé dont la valeur est `valeur`."""
    try:
        depart = valeur_chemin(obj, dans)
    except KeyError:
        return None

    def egal(v: Any) -> bool:
        return valeur is None or str(v).strip().lower() == str(valeur).strip().lower()

    def parcourir(o: Any, prefixe: list[str]) -> str | None:
        if isinstance(o, dict):
            if cle is None:
                for k, v in o.items():
                    if not isinstance(v, (dict, list)) and v is not None and egal(v):
                        return ".".join(prefixe + [str(k)])
            elif cle in o and egal(o[cle]):
                return ".".join(prefixe + [cle])
            for k, v in o.items():
                r = parcourir(v, prefixe + [str(k)])
                if r:
                    return r
        elif isinstance(o, list):
            for i, v in enumerate(o):
                r = parcourir(v, prefixe + [str(i)])
                if r:
                    return r
        return None

    return parcourir(depart, _morceaux(dans))


def lien_officiel(schema_id: str | None, numero: str | None) -> str | None:
    """Page publique du registre pour cet identifiant (liens vérifiés)."""
    if not numero:
        return None
    if schema_id == "siren":
        return f"https://recherche-entreprises.api.gouv.fr/search?q={numero}"
    if schema_id == "krs":
        return f"https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/{numero}?rejestr=P&format=json"
    if schema_id == "ytunnus":
        return f"https://tietopalvelu.ytj.fi/yritys/{numero}"
    return None


def preuve_texte(*, url: str, texte: str, citation: str, source_cache_id: int | None,
                 recupere_le=None, champ_json: str | None = None, libelle: str | None = None) -> Preuve:
    """Preuve par citation : on garde le passage tel qu'il est écrit dans le texte enregistré."""
    passage = trouver_passage(citation, texte) or citation
    return Preuve(libelle=libelle, source_cache_id=source_cache_id, url=url, recupere_le=recupere_le,
                  citation=passage, champ_json=champ_json, ouvrir=lien_fragment(url, passage))


def preuve_de_fait(f: FaitVerifie, libelle: str | None = None) -> Preuve:
    """Preuve d'un fait vérifié (déjà calculée par le vérificateur, sinon reconstruite)."""
    if f.preuve:
        return f.preuve.model_copy(update={"libelle": libelle}) if libelle else f.preuve
    passage = f.passage or f.citation
    return Preuve(libelle=libelle, source_cache_id=f.source_cache_id, url=f.url, recupere_le=f.recupere_le,
                  citation=passage, ouvrir=lien_fragment(f.url, passage))


def preuve_json(rep: ReponseBrute, obj: Any, cle: str, valeur: Any = None, dans: str = "",
                lien: str | None = None, libelle: str | None = None) -> Preuve:
    """Preuve par champ JSON d'une réponse enregistrée (chemin vérifié dans la réponse)."""
    chemin = chemin_json(obj, cle, valeur, dans) if obj is not None else None
    v = None
    if chemin:
        v = valeur_chemin(obj, chemin)
    return Preuve(libelle=libelle, source_cache_id=rep.id, url=rep.url, recupere_le=rep.recupere_le,
                  champ_json=chemin, valeur=None if v is None else str(v), lien_officiel=lien,
                  ouvrir=lien)


def preuves_dump(*preuves: Preuve | None) -> list[dict]:
    return [p.model_dump(mode="json") for p in preuves if p is not None]


class LecteurPreuves:
    """Relit les réponses enregistrées (sources_cache) pour construire des preuves par champ JSON."""

    def __init__(self, depot):
        self.depot = depot
        self._cache: dict[int, tuple[ReponseBrute | None, Any]] = {}

    async def reponse(self, source_cache_id: int | None) -> tuple[ReponseBrute | None, Any]:
        if not source_cache_id:
            return None, None
        if source_cache_id not in self._cache:
            rep = await self.depot.cache_par_id(source_cache_id)
            obj = None
            if rep is not None:
                try:
                    obj = json.loads(rep.contenu)
                except ValueError:
                    obj = None
            self._cache[source_cache_id] = (rep, obj)
        return self._cache[source_cache_id]

    async def champ(self, source_cache_id: int | None, cle: str, valeur: Any = None, dans: str = "",
                    lien: str | None = None, libelle: str | None = None) -> Preuve | None:
        rep, obj = await self.reponse(source_cache_id)
        if rep is None:
            return None
        return preuve_json(rep, obj, cle, valeur, dans, lien, libelle)

    async def dans_resultat(self, source_cache_id: int | None, cle_id: str, valeur_id: Any) -> str:
        """Chemin de l'objet qui porte cet identifiant (ex. le résultat dont siren = 670500412)."""
        _, obj = await self.reponse(source_cache_id)
        chemin = chemin_json(obj, cle_id, valeur_id) if obj is not None else None
        return chemin.rsplit(".", 1)[0] if chemin and "." in chemin else ""

    async def texte(self, source_cache_id: int | None, citation: str, libelle: str | None = None,
                    lien: str | None = None) -> Preuve | None:
        """Preuve par citation dans le contenu brut (ex. un membre iXBRL dans un fichier XML)."""
        rep, _ = await self.reponse(source_cache_id)
        if rep is None:
            return None
        return Preuve(libelle=libelle, source_cache_id=rep.id, url=rep.url, recupere_le=rep.recupere_le,
                      citation=citation, lien_officiel=lien, ouvrir=lien)
