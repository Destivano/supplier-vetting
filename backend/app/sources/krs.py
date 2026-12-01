"""Pologne : registre KRS (API officielle, par numéro seulement) et liste blanche TVA (NIP → KRS)."""

from __future__ import annotations

from datetime import date

from ..modeles import Candidat, EntiteRetenue, ReponseBrute
from .client_http import ClientHTTP, cle_requete

URL_KRS = "https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/{krs}?rejestr=P&format=json"
URL_WL = "https://wl-api.mf.gov.pl/api/search/{type}/{numero}?date={date}"
SOURCE = "KRS (Krajowy Rejestr Sądowy)"


async def odpis(http: ClientHTTP, krs: str) -> tuple[dict | None, ReponseBrute]:
    rep = await http.obtenir("krs", cle_requete(krs), URL_KRS.format(krs=krs))
    if rep.statut_http != 200:
        return None, rep
    return rep.json_contenu().get("odpis"), rep


async def krs_depuis(http: ClientHTTP, type_: str, numero: str, jour: date) -> tuple[str | None, ReponseBrute]:
    """Liste blanche du ministère des Finances : NIP ou REGON → numéro KRS."""
    rep = await http.obtenir("wl_mf", cle_requete(type_, numero),
                             URL_WL.format(type=type_, numero=numero, date=jour.isoformat()))
    if rep.statut_http != 200:
        return None, rep
    sujet = (rep.json_contenu().get("result") or {}).get("subject") or {}
    return sujet.get("krs"), rep


def _adresse(o: dict) -> tuple[str, str, str]:
    a = o["dane"]["dzial1"].get("siedzibaIAdres", {}).get("adres", {})
    rue = " ".join(x for x in (a.get("ulica"), a.get("nrDomu")) if x)
    cp, ville = a.get("kodPocztowy") or "", a.get("miejscowosc") or ""
    return f"{rue}, {cp} {ville}".strip(", "), cp, ville


def candidat(o: dict, rep: ReponseBrute) -> Candidat:
    d1 = o["dane"]["dzial1"]["danePodmiotu"]
    adresse, cp, ville = _adresse(o)
    return Candidat(schema_id="krs", numero=o["naglowekA"]["numerKRS"], nom_legal=d1.get("nazwa", ""),
                    adresse=adresse, code_postal=cp, ville=ville, actif=procedure_krs(o) is None,
                    source_url=rep.url, source_cache_id=rep.id, recupere_le=rep.recupere_le)


def procedure_krs(o: dict) -> dict | None:
    """Section 6 du KRS : liquidation, faillite, restructuration."""
    d6 = o["dane"].get("dzial6") or {}
    texte = " ".join(d6.keys()).lower()
    if not d6:
        return None
    if "likwid" in texte or "upadl" in texte or "rozwiaz" in texte:
        return {"nature": f"liquidation ou faillite (KRS section 6 : {', '.join(d6)})", "famille": "", "date": None}
    if "sanac" in texte or "restruktur" in texte:
        return {"nature": f"redressement (KRS section 6 : {', '.join(d6)})", "famille": "", "date": None}
    return None


def entite(o: dict, rep: ReponseBrute, *, niveau: str | None, site: str | None, domaine: str | None) -> EntiteRetenue:
    d1 = o["dane"]["dzial1"]["danePodmiotu"]
    ident = d1.get("identyfikatory", {})
    adresse, cp, ville = _adresse(o)
    activite = ((o["dane"].get("dzial3") or {}).get("przedmiotDzialalnosci") or {}).get(
        "przedmiotPrzewazajacejDzialalnosci") or [{}]
    a = activite[0]
    code = ".".join(x for x in (a.get("kodDzial"), a.get("kodKlasa"), a.get("kodPodklasa")) if x) or None
    morceaux = (o["naglowekA"].get("dataRejestracjiWKRS") or "").split(".")  # jj.mm.aaaa
    j, m, an = morceaux if len(morceaux) == 3 else ("", "", "")
    proc = procedure_krs(o)
    numero = o["naglowekA"]["numerKRS"]
    return EntiteRetenue(
        cle=f"pl:krs:{numero}", pays="PL", schema_id="krs", numero=numero, nom_legal=d1.get("nazwa", ""),
        adresse=adresse, code_postal=cp, ville=ville, site=site, domaine=domaine, niveau_preuve=niveau,
        code_activite=code, libelle_activite=(a.get("opis") or "").capitalize() or None,
        date_creation=f"{an}-{m}-{j}" if an else None,
        registre={
            "source": SOURCE, "etat": "cessee" if proc and "liquidation" in proc["nature"] else "active",
            "procedures": [proc] if proc else [], "nip": ident.get("nip"), "regon": ident.get("regon"),
            "forme": d1.get("formaPrawna"),
            "finances_inaccessibles": "Pologne : comptes déposés, mais pas d'accès automatique gratuit",
        },
        source_registre_id=rep.id,
    )
