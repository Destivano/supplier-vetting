"""Registre français : API Recherche d'entreprises (recherche-entreprises.api.gouv.fr)."""

from __future__ import annotations

from ..modeles import Candidat, Dirigeant, EntiteRetenue, ReponseBrute
from .client_http import ClientHTTP, cle_requete

URL = "https://recherche-entreprises.api.gouv.fr/search"
SOURCE = "recherche_entreprises"


async def chercher_nom(http: ClientHTTP, nom: str,
                      code_postal: str | None = None) -> tuple[list[dict], ReponseBrute]:
    params = {"q": nom, "per_page": 15, "page": 1}
    if code_postal:
        params["code_postal"] = code_postal
    rep = await http.obtenir(SOURCE, cle_requete("nom", nom, code_postal), URL, params=params)
    if rep.statut_http != 200:
        return [], rep
    return rep.json_contenu().get("results", []), rep


async def chercher_siren(http: ClientHTTP, siren: str) -> tuple[dict | None, ReponseBrute]:
    rep = await http.obtenir(SOURCE, cle_requete("siren", siren), URL,
                             params={"q": siren, "per_page": 5, "page": 1})
    if rep.statut_http != 200:
        return None, rep
    for r in rep.json_contenu().get("results", []):
        if r.get("siren") == siren:
            return r, rep
    return None, rep


async def etablissement_au_code_postal(http: ClientHTTP, siren: str,
                                       code_postal: str) -> tuple[bool, ReponseBrute]:
    """Existe-t-il un établissement de cette entreprise à ce code postal ?"""
    rep = await http.obtenir(SOURCE, cle_requete("etab", siren, code_postal), URL,
                             params={"q": siren, "code_postal": code_postal, "per_page": 5})
    if rep.statut_http != 200:
        return False, rep
    for r in rep.json_contenu().get("results", []):
        if r.get("siren") == siren:
            etabs = r.get("matching_etablissements") or []
            siege = r.get("siege") or {}
            if any(e.get("code_postal") == code_postal for e in etabs) or siege.get("code_postal") == code_postal:
                return True, rep
    return False, rep


def candidat(resultat: dict, rep: ReponseBrute) -> Candidat:
    siege = resultat.get("siege") or {}
    return Candidat(
        schema_id="siren", numero=resultat["siren"],
        nom_legal=resultat.get("nom_raison_sociale") or resultat.get("nom_complet") or "",
        adresse=siege.get("adresse") or "", code_postal=siege.get("code_postal") or "",
        ville=siege.get("libelle_commune") or "",
        actif=resultat.get("etat_administratif") == "A",
        source_url=rep.url, source_cache_id=rep.id, recupere_le=rep.recupere_le,
        categorie=resultat.get("categorie_entreprise") or "",
        nb_etablissements=resultat.get("nombre_etablissements_ouverts"),
    )


def entite(resultat: dict, rep: ReponseBrute, *, niveau: str | None, site: str | None,
           domaine: str | None) -> EntiteRetenue:
    siege = resultat.get("siege") or {}
    dirigeants = []
    for d in resultat.get("dirigeants") or []:
        if d.get("type_dirigeant") == "personne morale":
            dirigeants.append(Dirigeant(nom=d.get("denomination") or "", qualite=d.get("qualite") or "",
                                        type="morale"))
        else:
            annee = d.get("annee_de_naissance")
            dirigeants.append(Dirigeant(
                nom=d.get("nom") or "", prenoms=d.get("prenoms") or "",
                annee_naissance=int(annee) if annee and str(annee).isdigit() else None,
                qualite=d.get("qualite") or ""))
    naf = resultat.get("activite_principale") or ""
    return EntiteRetenue(
        cle=f"fr:siren:{resultat['siren']}", pays="FR", schema_id="siren", numero=resultat["siren"],
        nom_legal=resultat.get("nom_raison_sociale") or resultat.get("nom_complet") or "",
        adresse=siege.get("adresse") or "", code_postal=siege.get("code_postal") or "",
        ville=siege.get("libelle_commune") or "", dirigeants=dirigeants, site=site, domaine=domaine,
        niveau_preuve=niveau, code_activite=naf, libelle_activite=None,
        date_creation=resultat.get("date_creation"),
        registre={
            "source": "API Recherche d'entreprises",
            "etat_administratif": resultat.get("etat_administratif"),
            "date_fermeture": resultat.get("date_fermeture"),
            "section_activite": resultat.get("section_activite_principale"),
            "tranche_effectif": resultat.get("tranche_effectif_salarie"),
            "annee_tranche_effectif": resultat.get("annee_tranche_effectif_salarie"),
            "categorie": resultat.get("categorie_entreprise"),
            "finances": resultat.get("finances") or {},
            "nombre_etablissements_ouverts": resultat.get("nombre_etablissements_ouverts"),
            "sigle": resultat.get("sigle"),
            "cedex": siege.get("cedex"),
            "nom_complet": resultat.get("nom_complet"),
        },
        source_registre_id=rep.id,
    )


def division_naf(code: str | None) -> str | None:
    """« 46.69A » → « 46 » ; « 28.11Z » → « 28 »."""
    if not code:
        return None
    chiffres = "".join(c for c in code if c.isdigit())
    return chiffres[:2] if len(chiffres) >= 2 else None
