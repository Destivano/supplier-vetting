"""Règles de l'étape 0 · Identité (fonctions pures, sans réseau ni base).

Niveaux de preuve d'un candidat du registre :
- A : lien direct (le site affiche l'identifiant officiel et le registre le confirme) ;
- B : nom légal et code postal identiques entre le site et le registre ;
- C : lien fait seulement par une source tierce (annuaire) ;
- D : seulement un nom proche.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz
from stdnum.fi import ytunnus
from stdnum.fr import siren as std_siren
from stdnum.fr import siret as std_siret
from stdnum.pl import nip as std_nip
from stdnum.pl import regon as std_regon

from ..extraction.normaliseur import normaliser_nom
from ..modeles import Candidat, FaitVerifie, Statut

SEUIL_NOM_PROCHE = 85


@dataclass
class Identifiant:
    schema_id: str  # siren, krs, nip, regon, ytunnus
    numero: str
    valide: bool
    url: str = ""
    citation: str = ""


@dataclass
class EntiteSite:
    """Une entreprise citée par le site : nom légal suivi de son adresse."""
    nom_legal: str
    code_postal: str | None = None
    ville: str | None = None
    adresse: str | None = None


@dataclass
class FaitsSite:
    url: str
    identifiants: list[Identifiant] = field(default_factory=list)
    nom_legal: str | None = None
    code_postal: str | None = None
    ville: str | None = None
    adresse: str | None = None
    entites: list[EntiteSite] = field(default_factory=list)


def _chiffres(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def numero_valide(schema_id: str, numero: str) -> bool:
    """Chiffre de contrôle (python-stdnum). Le KRS n'en a pas : 10 chiffres suffisent."""
    try:
        if schema_id == "siren":
            return std_siren.is_valid(numero)
        if schema_id == "siret":
            return std_siret.is_valid(numero)
        if schema_id == "nip":
            return std_nip.is_valid(numero)
        if schema_id == "regon":
            return std_regon.is_valid(numero)
        if schema_id == "ytunnus":
            return ytunnus.is_valid(numero)
        if schema_id == "krs":
            return len(_chiffres(numero)) == 10
    except Exception:
        return False
    return False


def identifiants_depuis_faits(faits: list[FaitVerifie]) -> list[Identifiant]:
    """Transforme les faits vérifiés du site en identifiants officiels normalisés."""
    res: list[Identifiant] = []

    def ajouter(schema_id: str, numero: str, f: FaitVerifie) -> None:
        if not numero:
            return
        ident = Identifiant(schema_id, numero, numero_valide(schema_id, numero), f.url, f.citation)
        if not any(i.schema_id == ident.schema_id and i.numero == ident.numero for i in res):
            res.append(ident)

    for f in faits:
        champ = f.champ.lower().replace("-", "_").replace(" ", "_")
        brut = f.valeur.strip()
        ch = _chiffres(brut)
        if champ in ("siren", "rcs", "siret") or (champ == "tva" and brut.upper().startswith("FR")):
            if champ == "tva" and len(ch) == 11:
                ajouter("siren", ch[2:], f)
            elif len(ch) == 14:
                ajouter("siren", ch[:9], f)
            elif len(ch) >= 9:
                ajouter("siren", ch[-9:] if champ == "rcs" else ch[:9], f)
        elif champ == "krs" and 1 <= len(ch) <= 10:
            ajouter("krs", ch.zfill(10), f)
        elif champ == "nip" or (champ == "tva" and brut.upper().startswith("PL")):
            if len(ch) == 10:
                ajouter("nip", ch, f)
        elif champ == "regon" and len(ch) in (9, 14):
            ajouter("regon", ch, f)
        elif champ in ("y_tunnus", "ytunnus", "business_id") or (
                champ == "tva" and brut.upper().startswith("FI")):
            m = re.search(r"(\d{7})-?(\d)", brut)
            if m:
                ajouter("ytunnus", f"{m.group(1)}-{m.group(2)}", f)
    return res


def _code_postal(adresse: str | None) -> str | None:
    if not adresse:
        return None
    m = re.search(r"\b(\d{2}[\s-]?\d{3})\b", adresse)
    return re.sub(r"\s", "", m.group(1)) if m else None


def faits_site(url: str, faits: list[FaitVerifie], nom_demande: str = "") -> FaitsSite:
    """Regroupe les faits du site par entreprise citée.

    Les mentions légales citent souvent plusieurs entreprises (éditeur, hébergeur, agence web) :
    un nom légal ouvre une entreprise, l'adresse et le code postal qui suivent lui appartiennent.
    L'éditeur retenu est l'entreprise dont le nom ressemble le plus au nom demandé (à défaut, la
    première citée).
    """
    fs = FaitsSite(url=url, identifiants=identifiants_depuis_faits(faits))
    courante: EntiteSite | None = None
    for f in faits:
        champ = f.champ.lower()
        if champ == "nom_legal":
            courante = EntiteSite(nom_legal=f.valeur)
            fs.entites.append(courante)
            continue
        if courante is None:
            courante = EntiteSite(nom_legal="")
            fs.entites.append(courante)
        if champ == "code_postal" and not courante.code_postal:
            courante.code_postal = re.sub(r"\s", "", f.valeur)
        elif champ == "ville" and not courante.ville:
            courante.ville = f.valeur
        elif champ == "adresse" and not courante.adresse:
            courante.adresse = f.valeur
    for e in fs.entites:
        e.code_postal = e.code_postal or _code_postal(e.adresse)
    nommees = [e for e in fs.entites if e.nom_legal]
    if nommees:
        editeur = max(nommees, key=lambda e: (similarite_nom(nom_demande, e.nom_legal), -nommees.index(e)))
        fs.nom_legal, fs.code_postal = editeur.nom_legal, editeur.code_postal
        fs.ville, fs.adresse = editeur.ville, editeur.adresse
    elif fs.entites:
        e = fs.entites[0]
        fs.code_postal, fs.ville, fs.adresse = e.code_postal, e.ville, e.adresse
    return fs


MOTIFS_TIERS = {
    "siren": re.compile(r"(?<!\d)(\d{3}[ .]?\d{3}[ .]?\d{3})(?![\d])"),
    "krs": re.compile(r"KRS[:\s]*?(\d{10})", re.I),
    "ytunnus": re.compile(r"(?<!\d)(\d{7}-\d)(?!\d)"),
}


def numeros_tiers(textes: list[str], schema_id: str) -> set[str]:
    """Numéros officiels cités par des sources tierces (annuaires) : servent au niveau C."""
    motif = MOTIFS_TIERS.get(schema_id)
    if not motif:
        return set()
    res = set()
    for t in textes:
        for m in motif.finditer(t or ""):
            n = _chiffres(m.group(1)) if schema_id != "ytunnus" else m.group(1)
            if numero_valide(schema_id, n):
                res.add(n)
    return res


def similarite_nom(a: str, b: str) -> float:
    na, nb = normaliser_nom(a), normaliser_nom(b)
    if not na or not nb:
        return 0.0
    return float(fuzz.token_set_ratio(na, nb))


def noms_identiques(a: str, b: str) -> bool:
    """Noms légaux identiques après normalisation ; un sigle en plus est toléré
    (« ETN – Électrotechnique de Normandie » = « ELECTROTECHNIQUE DE NORMANDIE »)."""
    na, nb = normaliser_nom(a), normaliser_nom(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    ta, tb = set(na.split()), set(nb.split())
    petit, grand = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    return len(petit) >= 2 and petit <= grand and len(grand - petit) <= 1


def site_porte_le_nom(url: str, nom_demande: str) -> bool:
    """« etngroup.com » porte « Etngroup » ; « entreprise.rexel.fr » porte « Rexel »."""
    from urllib.parse import urlparse
    hote = urlparse(url if "://" in url else "https://" + url).netloc.lower().replace("-", "")
    n = normaliser_nom(nom_demande).replace(" ", "")
    return len(n) >= 3 and n in hote


def niveau_candidat(candidat: Candidat, sites: list[FaitsSite], tiers: set[str],
                    nom_demande: str) -> tuple[str | None, list[str], str | None]:
    """Niveau de preuve A–D d'un candidat (None : pas un candidat).

    Un lien A ou B ne compte que si le site est pertinent : son domaine contient le nom demandé,
    ou le nom du candidat ressemble au nom demandé. Sinon, un site tiers (offres d'emploi, blog)
    qui affiche son propre SIREN serait pris pour le fournisseur.
    """
    nom_proche = similarite_nom(nom_demande, candidat.nom_legal) >= SEUIL_NOM_PROCHE
    sites = [s for s in sites if nom_proche or site_porte_le_nom(s.url, nom_demande)]
    for s in sites:
        for i in s.identifiants:
            if i.schema_id == candidat.schema_id and i.numero == candidat.numero:
                if i.valide:
                    return "A", [f"le site {s.url} affiche le numéro {i.numero}, confirmé par le registre"], s.url
    for s in sites:
        if any(e.nom_legal and e.code_postal == candidat.code_postal
               and noms_identiques(e.nom_legal, candidat.nom_legal) for e in s.entites):
            return "B", [f"nom légal et code postal identiques entre {s.url} et le registre"], s.url
    if candidat.numero in tiers:
        return "C", ["lien fait seulement par un annuaire (source tierce)"], None
    sim = similarite_nom(nom_demande, candidat.nom_legal)
    if sim >= SEUIL_NOM_PROCHE:
        return "D", ["seulement un nom proche"], None
    return None, [], None


RAISON_NOM_TROP_COURT = ("nom trop court pour le registre (3 lettres minimum par mot) : corrigez la demande "
                         "avec le nom légal complet, par exemple STMicroelectronics au lieu de ST")


@dataclass
class ConclusionEtape0:
    statut: Statut
    regle: str
    raisons: list[str]
    manque: list[str]
    retenu: Candidat | None = None


def statut_etape0(candidats: list[Candidat], registre_accessible: bool, traces: list[str],
                  numeros_invalides: list[str], nom_trop_court: bool = False) -> ConclusionEtape0:
    """Règles de l'étape 0.

    - un seul candidat de niveau A ou B → IDENTIFIÉ ;
    - plusieurs candidats possibles → AMBIGU (l'acheteur choisit) ;
    - R0.5 : le registre a refusé le nom (trop court) et aucun candidat → INTROUVABLE, même avec
      une trace web (l'acheteur corrige la demande avec le nom légal complet) ;
    - une trace mais aucune preuve officielle → NON VÉRIFIABLE (plafond DÉCLARÉ) ;
    - aucun candidat nulle part → INTROUVABLE.
    """
    forts = [c for c in candidats if c.niveau in ("A", "B")]
    raisons = [f"numéro au chiffre de contrôle faux (ne peut pas servir de preuve) : {n}"
               for n in numeros_invalides]
    if len(forts) == 1:
        c = forts[0]
        return ConclusionEtape0(
            Statut.IDENTIFIE, "R0.1",
            raisons + [f"un seul candidat de niveau {c.niveau} : {c.nom_legal} ({c.schema_id} {c.numero})"]
            + c.raisons, [], c)
    if len(forts) > 1:
        return ConclusionEtape0(
            Statut.AMBIGU, "R0.2",
            raisons + [f"{len(forts)} candidats de niveau A ou B : l'acheteur choisit"], [])
    if candidats:
        return ConclusionEtape0(
            Statut.AMBIGU, "R0.2",
            raisons + [f"{len(candidats)} candidat(s) au nom proche dans le registre, sans lien prouvé "
                       "avec un site : l'acheteur choisit"],
            ["aucun site ne confirme l'identifiant officiel"])
    if nom_trop_court:
        return ConclusionEtape0(Statut.INTROUVABLE, "R0.5", raisons + [RAISON_NOM_TROP_COURT],
                                ["nom légal complet du fournisseur"])
    if traces:
        manque = (["registre officiel du pays non accessible"] if not registre_accessible
                  else ["aucune entrée du registre ne correspond"])
        return ConclusionEtape0(
            Statut.NON_VERIFIABLE, "R0.3",
            raisons + ["une trace existe, mais aucune preuve officielle : " + "; ".join(traces)],
            manque)
    return ConclusionEtape0(
        Statut.INTROUVABLE, "R0.4", raisons + ["aucun candidat dans les sources consultées"],
        ["aucun résultat dans le registre, la recherche web et GLEIF"])
