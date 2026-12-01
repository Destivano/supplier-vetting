"""Finlande : registre PRH (YTJ, données ouvertes) et comptes annuels iXBRL du PRH."""

from __future__ import annotations

import re

from ..modeles import Candidat, EntiteRetenue, ReponseBrute, SourceUtilisee
from .client_http import ClientHTTP, SourceIndisponible, cle_requete

URL_YTJ = "https://avoindata.prh.fi/opendata-ytj-api/v3/companies"
URL_XBRL = "https://avoindata.prh.fi/opendata-xbrl-api/v3"
SOURCE = "PRH (registre finlandais)"
# Membres de la taxonomie finlandaise (fi_MC) repérés dans les comptes iXBRL :
# x673 = chiffre d'affaires (liikevaihto), x740 = résultat de l'exercice (tilikauden voitto/tappio).
# Vérifié sur Convertwell : le résultat est le même au compte de résultat et au bilan.
MEMBRE_CA, MEMBRE_RESULTAT = "x673", "x740"


async def chercher_nom(http: ClientHTTP, nom: str) -> tuple[list[dict], ReponseBrute]:
    rep = await http.obtenir("prh", cle_requete("nom", nom), URL_YTJ, params={"name": nom})
    if rep.statut_http != 200:
        return [], rep
    return rep.json_contenu().get("companies", []), rep


async def chercher_ytunnus(http: ClientHTTP, ytunnus: str) -> tuple[dict | None, ReponseBrute]:
    rep = await http.obtenir("prh", cle_requete("ytunnus", ytunnus), URL_YTJ, params={"businessId": ytunnus})
    if rep.statut_http != 200:
        return None, rep
    cs = rep.json_contenu().get("companies", [])
    return (cs[0] if cs else None), rep


def _nom(c: dict) -> str:
    noms = [n for n in c.get("names", []) if n.get("type") == "1" and not n.get("endDate")]
    return (noms or c.get("names") or [{"name": ""}])[0]["name"]


def _adresse(c: dict) -> tuple[str, str, str]:
    a = next((x for x in c.get("addresses", []) if x.get("type") == 1), (c.get("addresses") or [{}])[0])
    ville = ((a.get("postOffices") or [{}])[0]).get("city", "")
    rue = " ".join(x for x in (a.get("street"), a.get("buildingNumber")) if x)
    return f"{rue}, {a.get('postCode', '')} {ville}".strip(", "), a.get("postCode", ""), ville


def cessee(c: dict) -> bool:
    return any(not e.get("endDate") and any(d.get("description") == "Ceased" for d in e.get("descriptions", []))
               for e in c.get("registeredEntries", []))


def procedures(c: dict) -> list[dict]:
    res = []
    for s in c.get("companySituations", []):
        if s.get("endDate"):
            continue
        t = (s.get("type") or "").upper()
        if "SANE" in t:
            nature = "redressement (saneeraus)"
        elif "KONK" in t:
            nature = "liquidation : faillite (konkurssi)"
        elif "SELT" in t:
            nature = "liquidation (selvitystila)"
        else:
            nature = f"situation {t}"
        res.append({"nature": nature, "famille": "", "date": s.get("registrationDate")})
    return res


def candidat(c: dict, rep: ReponseBrute) -> Candidat:
    adresse, cp, ville = _adresse(c)
    return Candidat(schema_id="ytunnus", numero=c["businessId"]["value"], nom_legal=_nom(c), adresse=adresse,
                    code_postal=cp, ville=ville, actif=not cessee(c), source_url=rep.url,
                    source_cache_id=rep.id, recupere_le=rep.recupere_le)


def entite(c: dict, rep: ReponseBrute, *, niveau, site, domaine) -> EntiteRetenue:
    adresse, cp, ville = _adresse(c)
    ligne = c.get("mainBusinessLine") or {}
    libelle = next((d["description"] for d in ligne.get("descriptions", []) if d.get("languageCode") == "3"), None)
    numero = c["businessId"]["value"]
    return EntiteRetenue(
        cle=f"fi:ytunnus:{numero}", pays="FI", schema_id="ytunnus", numero=numero, nom_legal=_nom(c),
        adresse=adresse, code_postal=cp, ville=ville, site=site, domaine=domaine, niveau_preuve=niveau,
        code_activite=ligne.get("type"), libelle_activite=libelle,
        date_creation=c.get("registrationDate") or (c.get("businessId") or {}).get("registrationDate"),
        registre={"source": SOURCE, "etat": "cessee" if cessee(c) else "active", "procedures": procedures(c),
                  "site_declare": (c.get("website") or {}).get("url")},
        source_registre_id=rep.id,
    )


def lire_xbrl(xml: str) -> dict[str, dict]:
    """Comptes iXBRL → {année: {"ca": …, "resultat_net": …}} (exercice et exercice précédent)."""
    contextes = {}
    for m in re.finditer(r'<context id="([^"]+)">(.*?)</context>', xml, re.S):
        fin = re.search(r"<(?:\w+:)?(?:endDate|instant)>(\d{4})-\d{2}-\d{2}<", m.group(2))
        membre = re.search(r"fi_MC:(x\d+)", m.group(2))
        if fin and membre:
            contextes[m.group(1)] = (fin.group(1), membre.group(1))
    res: dict[str, dict] = {}
    for m in re.finditer(r'<fi_met:md103[^>]*contextRef="([^"]+)"[^>]*>(-?[\d.]+)<', xml):
        annee, membre = contextes.get(m.group(1), (None, None))
        cle = {MEMBRE_CA: "ca", MEMBRE_RESULTAT: "resultat_net"}.get(membre)
        if annee and cle:
            res.setdefault(annee, {})[cle] = float(m.group(2))
    return res


async def comptes(http: ClientHTTP, ytunnus: str) -> tuple[dict, list[SourceUtilisee]]:
    """Derniers comptes iXBRL déposés (données ouvertes du PRH)."""
    sources = []
    try:
        rep = await http.obtenir("comptes", cle_requete("liste", ytunnus), f"{URL_XBRL}/financials",
                                 params={"businessId": ytunnus})
        sources.append(rep.source_utilisee("PRH : liste des comptes iXBRL").model_dump(mode="json"))
        dates = sorted(f["financialDate"] for f in rep.json_contenu().get("financials", [])) if rep.statut_http == 200 else []
        if not dates:
            return {}, sources
        rep2 = await http.obtenir("comptes", cle_requete("compte", ytunnus, dates[-1]), f"{URL_XBRL}/financial",
                                  params={"businessId": ytunnus, "financialDate": dates[-1]})
        sources.append(rep2.source_utilisee(f"PRH : comptes iXBRL au {dates[-1]}").model_dump(mode="json"))
        return lire_xbrl(rep2.contenu) if rep2.statut_http == 200 else {}, sources
    except SourceIndisponible as e:
        sources.append(SourceUtilisee(nom="PRH : comptes iXBRL", url=URL_XBRL, erreur=e.raison).model_dump(mode="json"))
        return {}, sources
