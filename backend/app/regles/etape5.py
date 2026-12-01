"""Règles de l'étape 5 · Solidité (sans nouvel appel LLM, fonctions pures).

- effectif du site dans la tranche du registre → VÉRIFIÉ ; hors de la tranche → CONTRADICTOIRE ;
- sans montant : résultat négatif 2 années de suite → À EXAMINER ;
- avec montant : ≤ 20 % du CA → capacité suffisante ; 20 à 100 % → À EXAMINER ;
  > CA → NON SATISFAIT (ce n'est pas un refus) ;
- ISO 9001 sur le site → DÉCLARÉ (lu sur le site, pas vérifié dans une base).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..modeles import Alerte, Statut
from . import combiner

SEUIL_CAPACITE = 0.20

# Tranches d'effectif salarié de l'INSEE : code → (min, max)
TRANCHES_INSEE = {
    "00": (0, 0), "01": (1, 2), "02": (3, 5), "03": (6, 9), "11": (10, 19), "12": (20, 49),
    "21": (50, 99), "22": (100, 199), "31": (200, 249), "32": (250, 499), "41": (500, 999),
    "42": (1000, 1999), "51": (2000, 4999), "52": (5000, 9999), "53": (10000, 10**9),
}


def nombre(texte: str) -> int | None:
    """« plus de 1 200 collaborateurs » → 1200 ; « 8,000 employees » → 8000."""
    m = re.search(r"\d{1,3}(?:[  .,’']\d{3})+|\d+", texte or "")
    if not m:
        return None
    return int(re.sub(r"\D", "", m.group(0)))


def montant(texte: str) -> float | None:
    """« 45 M€ » → 45e6 ; « 1,2 milliard d'euros » → 1.2e9 ; « €38.5 million » → 38.5e6."""
    t = (texte or "").lower().replace(" ", " ").replace(" ", " ")
    m = re.search(r"(\d+(?:[ .]\d{3})*(?:[.,]\d+)?)\s*(milliards?|mds?|billion|bn|millions?|mio|m€|m\b|k€|k\b)?", t)
    if not m:
        return None
    brut = m.group(1)
    if re.fullmatch(r"\d+(?:[ .]\d{3})+", brut):
        valeur = float(re.sub(r"\D", "", brut))
    else:
        valeur = float(brut.replace(" ", "").replace(",", "."))
    unite = m.group(2) or ""
    if unite.startswith(("milliard", "md", "billion", "bn")):
        valeur *= 1e9
    elif unite.startswith(("million", "mio", "m")):
        valeur *= 1e6
    elif unite.startswith("k"):
        valeur *= 1e3
    return valeur


def euros(v: float) -> str:
    if v >= 1e6:
        return f"{v / 1e6:.1f} M€".replace(".", ",")
    return f"{v:,.0f} €".replace(",", " ")


@dataclass
class EntreeSolidite:
    tranche: str | None = None  # code INSEE
    effectif_site: int | None = None
    effectif_site_citation: str | None = None
    finances: dict = field(default_factory=dict)  # {"2024": {"ca": …, "resultat_net": …}}
    source_finances: str | None = None
    ca_site: float | None = None
    iso9001_site: bool = False
    montant: float | None = None
    finances_inaccessibles: str | None = None  # ex. « Pologne : pas d'accès automatique gratuit »


@dataclass
class ConclusionEtape5:
    statut: Statut
    regle: str
    raisons: list[str]
    alertes: list[Alerte]
    manque: list[str]
    indicateurs: list[dict]


def regle_etape5(e: EntreeSolidite) -> ConclusionEtape5:
    statuts, alertes, raisons, manque, ind = [], [], [], [], []

    # Effectif
    tranche = TRANCHES_INSEE.get(e.tranche or "")
    if e.effectif_site is not None and tranche:
        lo, hi = tranche
        dedans = lo <= e.effectif_site <= hi
        st = Statut.VERIFIE if dedans else Statut.CONTRADICTOIRE
        statuts.append(st)
        txt = f"{e.effectif_site} (site) ; tranche du registre : {lo} à {hi if hi < 10**9 else '…'}"
        ind.append({"nom": "Effectif", "valeur": txt, "statut": st.value, "regle": "R5.1"})
        if not dedans:
            raisons.append(f"effectif du site ({e.effectif_site}) hors de la tranche du registre ({lo} à {hi})")
    elif tranche:
        lo, hi = tranche
        statuts.append(Statut.VERIFIE)
        ind.append({"nom": "Effectif", "valeur": f"{lo} à {hi if hi < 10**9 else '…'} salariés (registre)",
                    "statut": "VÉRIFIÉ", "regle": "R5.1"})
    elif e.effectif_site is not None:
        statuts.append(Statut.DECLARE)
        ind.append({"nom": "Effectif", "valeur": f"{e.effectif_site} (site seulement)", "statut": "DÉCLARÉ", "regle": "R5.1"})
    else:
        manque.append("effectif")
        ind.append({"nom": "Effectif", "valeur": "inconnu", "statut": "INFORMATION INSUFFISANTE", "regle": "R5.1"})

    # Finances officielles
    annees = sorted((a for a, v in e.finances.items() if isinstance(v, dict)), reverse=True)
    ca_officiel = None
    for a in annees:
        if e.finances[a].get("ca") is not None:
            ca_officiel = float(e.finances[a]["ca"])
            break
    if annees:
        statuts.append(Statut.VERIFIE)
        txt = " ; ".join(
            f"{a} : CA {euros(float(e.finances[a]['ca'])) if e.finances[a].get('ca') is not None else '?'}, "
            f"résultat {euros(float(e.finances[a]['resultat_net'])) if e.finances[a].get('resultat_net') is not None else '?'}"
            for a in annees[:3])
        ind.append({"nom": "Finances", "valeur": txt, "statut": "VÉRIFIÉ", "regle": "R5.2",
                    "source": e.source_finances})
        negatifs = [a for a in annees[:2] if (e.finances[a].get("resultat_net") or 0) < 0]
        if e.montant is None and len(annees) >= 2 and len(negatifs) == 2:
            alertes.append(Alerte(code="resultats_negatifs", regle="R5.3",
                                  message=f"résultat net négatif deux années de suite ({annees[1]} et {annees[0]})"))
    elif e.ca_site is not None:
        statuts.append(Statut.DECLARE)
        ind.append({"nom": "Finances", "valeur": f"CA {euros(e.ca_site)} (site seulement)", "statut": "DÉCLARÉ", "regle": "R5.2"})
    else:
        statuts.append(Statut.INFO_INSUFFISANTE)
        motif = e.finances_inaccessibles or "comptes non publiés ou confidentiels"
        manque.append(f"chiffre d'affaires et résultat ({motif})")
        ind.append({"nom": "Finances", "valeur": motif, "statut": "INFORMATION INSUFFISANTE", "regle": "R5.2"})

    # Capacité pour la commande
    if e.montant is not None:
        if ca_officiel:
            part = e.montant / ca_officiel
            pct = ("moins de 0,1" if part < 0.001 else f"{part * 100:.1f}".replace(".", ",")
                   if part < 0.1 else f"{part * 100:.0f}")
            txt = f"{euros(e.montant)} = {pct} % du CA ({euros(ca_officiel)})"
            if part <= SEUIL_CAPACITE:
                statuts.append(Statut.VERIFIE)
                ind.append({"nom": "Capacité pour la commande", "valeur": txt + " : capacité suffisante",
                            "statut": "VÉRIFIÉ", "regle": "R5.4"})
            elif part <= 1:
                statuts.append(Statut.VERIFIE)
                alertes.append(Alerte(code="montant_eleve", regle="R5.5",
                                      message=f"montant de la commande : {txt} (règle : plus de 20 %)"))
                ind.append({"nom": "Capacité pour la commande", "valeur": txt, "statut": "VÉRIFIÉ",
                            "alerte": True, "regle": "R5.5"})
            else:
                statuts.append(Statut.NON_SATISFAIT)
                raisons.append(f"montant de la commande supérieur au chiffre d'affaires : {txt} "
                               "(ce n'est pas un refus)")
                ind.append({"nom": "Capacité pour la commande", "valeur": txt, "statut": "NON SATISFAIT", "regle": "R5.6"})
        else:
            statuts.append(Statut.INFO_INSUFFISANTE)
            manque.append("capacité pour la commande (pas de chiffre d'affaires officiel)")
            ind.append({"nom": "Capacité pour la commande", "valeur": "pas de chiffre d'affaires officiel",
                        "statut": "INFORMATION INSUFFISANTE", "regle": "R5.4"})

    # Certification : affichée, sans effet sur le statut de l'étape
    ind.append({"nom": "ISO 9001", "valeur": "affichée sur le site (non vérifiée dans une base)" if e.iso9001_site
                else "non trouvée sur le site", "statut": "DÉCLARÉ" if e.iso9001_site else None, "regle": "R5.7"})

    statut = combiner(statuts)
    regle = {Statut.NON_SATISFAIT: "R5.6", Statut.CONTRADICTOIRE: "R5.1"}.get(statut, alertes[0].regle if alertes else "R5.0")
    if not raisons:
        raisons.append("indicateurs : " + ", ".join(f"{i['nom'].lower()} {i['statut'] or '—'}" for i in ind))
    return ConclusionEtape5(statut, regle, raisons, alertes, manque, ind)
