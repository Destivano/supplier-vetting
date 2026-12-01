"""GLEIF : identifiant LEI et société mère (api.gleif.org)."""

from __future__ import annotations

import re

from ..modeles import ReponseBrute, SourceUtilisee
from .client_http import ClientHTTP, SourceIndisponible, cle_requete

URL = "https://api.gleif.org/api/v1/lei-records"


async def chercher(http: ClientHTTP, nom: str, pays: str | None) -> tuple[list[dict], ReponseBrute]:
    params = {"filter[fulltext]": nom, "page[size]": 20}
    if pays and pays != "inconnu":
        params["filter[entity.legalAddress.country]"] = pays
    rep = await http.obtenir("gleif", cle_requete("nom", nom, pays), URL, params=params)
    if rep.statut_http != 200:
        return [], rep
    return rep.json_contenu().get("data", []), rep


def resume(record: dict) -> dict:
    a = record.get("attributes", {})
    e = a.get("entity", {})
    adr = e.get("legalAddress", {})
    return {
        "lei": a.get("lei"), "nom": (e.get("legalName") or {}).get("name"),
        "pays": adr.get("country"), "ville": adr.get("city"), "statut": e.get("status"),
        "numero_registre": e.get("registeredAs"),
    }


def correspondance(records: list[dict], numero: str | None) -> dict | None:
    """Enregistrement GLEIF dont le numéro de registre est celui de l'entité."""
    if not numero:
        return None
    cible = re.sub(r"\W", "", numero).lower()
    for r in records:
        ra = (r.get("attributes", {}).get("entity", {}).get("registeredAs") or "")
        if re.sub(r"\W", "", ra).lower() == cible:
            return r
    return None


async def societes_meres(http: ClientHTTP, lei: str) -> tuple[list[dict], list[SourceUtilisee]]:
    """Parent direct et parent ultime (404 = pas de parent déclaré : c'est un fait)."""
    meres, sources = [], []
    for relation, libelle in (("direct-parent", "parent direct"), ("ultimate-parent", "parent ultime")):
        try:
            rep = await http.obtenir("gleif", cle_requete(relation, lei), f"{URL}/{lei}/{relation}")
        except SourceIndisponible as e:
            sources.append(SourceUtilisee(nom=f"GLEIF ({libelle})", url=f"{URL}/{lei}/{relation}",
                                          erreur=e.raison))
            continue
        sources.append(rep.source_utilisee(f"GLEIF ({libelle})"))
        if rep.statut_http == 200:
            data = rep.json_contenu().get("data")
            if data:
                r = resume(data)
                r["relation"] = libelle
                if not any(m["lei"] == r["lei"] for m in meres):
                    meres.append(r)
                else:
                    next(m for m in meres if m["lei"] == r["lei"])["relation"] += " et ultime"
    return meres, sources
