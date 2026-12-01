"""Étape 3 · Signaux de fraude : ce que montre le site est-il cohérent avec les sources officielles ?

Sources : registre de l'étape 0 (en cache), RDAP (âge du domaine), VIES (TVA). Pas de LLM :
on relit les faits vérifiés du site (étape 0).
"""

from __future__ import annotations

from ..contexte import ContexteEvaluation
from ..modeles import ResultatEtape, SourceUtilisee
from ..referentiels import libelle_naf
from ..regles.etape3 import EntreeSignaux, regle_etape3
from ..sources import rdap, recherche_entreprises as rne, vies
from ..sources.client_http import SourceIndisponible


async def etape3(ctx: ContexteEvaluation) -> ResultatEtape:
    e = ctx.entite
    sources: list[SourceUtilisee] = []
    r0 = ctx.resultats.get(0)
    site_info = next((s for s in (r0.details.get("sites", []) if r0 else []) if s["url"] == e.site), None)

    numeros_site, code_postal_site = [], None
    if site_info:
        numeros_site = sorted({i["numero"] for i in site_info["identifiants"]
                               if i["valide"] and i["schema"] == e.schema_id})
        code_postal_site = site_info.get("code_postal")

    # Adresse du site : existe-t-il un établissement à ce code postal ?
    etab = None
    raisons_adresse = []
    cedex_site = bool(site_info) and "cedex" in f"{site_info.get('adresse') or ''} {site_info.get('ville') or ''}".lower()
    if code_postal_site and e.numero:
        if code_postal_site in (e.code_postal, (e.registre or {}).get("cedex")):
            etab = True
        elif cedex_site and e.code_postal[:2] == code_postal_site[:2]:
            # Un code CEDEX n'est pas un code postal d'établissement : même département suffit.
            etab = True
            raisons_adresse.append(f"code CEDEX {code_postal_site} du site, même département que le siège ({e.code_postal})")
        elif e.schema_id == "siren":
            try:
                etab, rep = await rne.etablissement_au_code_postal(ctx.http, e.numero, code_postal_site)
                sources.append(rep.source_utilisee(f"registre FR (établissements au {code_postal_site})"))
            except SourceIndisponible as err:
                sources.append(SourceUtilisee(nom="registre FR (établissements)", url=rne.URL, erreur=err.raison))
        else:
            etab = None  # hors France : les autres établissements ne sont pas consultables

    date_domaine = None
    if e.domaine:
        try:
            date_domaine, rep = await rdap.date_creation(ctx.http, e.domaine)
            sources.append(rep.source_utilisee(f"RDAP ({rdap.domaine_enregistrable(e.domaine)})"))
        except SourceIndisponible as err:
            sources.append(SourceUtilisee(nom="RDAP", url=f"https://rdap.org/domain/{e.domaine}", erreur=err.raison))

    tva_valide = None
    if e.schema_id == "krs":  # Pologne : la TVA se calcule avec le NIP, pas avec le KRS
        tva = ("PL", e.registre["nip"]) if e.registre.get("nip") else None
    else:
        tva = vies.tva_depuis_identifiant(e.schema_id, e.numero)
    if tva:
        try:
            tva_valide, rep = await vies.verifier(ctx.http, *tva)
            sources.append(rep.source_utilisee(f"VIES ({tva[0]}{tva[1]})"))
        except SourceIndisponible as err:
            sources.append(SourceUtilisee(nom=f"VIES ({tva[0]}{tva[1]})",
                                          url=vies.URL.format(pays=tva[0], numero=tva[1]), erreur=err.raison))

    c = regle_etape3(EntreeSignaux(
        aujourdhui=ctx.aujourdhui, site=e.site, numero_registre=e.numero, numeros_site=numeros_site,
        code_postal_site=code_postal_site, etablissement_au_code_postal=etab,
        date_domaine=date_domaine, date_creation=e.date_creation, tva_valide=tva_valide))
    # Affiché sans règle : l'acheteur juge.
    indicateurs = [{"nom": "Site retenu", "valeur": e.site or "aucun"}]
    if e.code_activite:
        indicateurs.append({"nom": "Code d'activité", "valeur": f"{e.code_activite} "
                            f"{e.libelle_activite or libelle_naf(e.code_activite) or ''}".strip()})
    return ResultatEtape(etape=3, statut=c.statut, regle=c.regle, raisons=c.raisons + raisons_adresse, alertes=c.alertes,
                         manque=c.manque, sources=sources,
                         details={"indicateurs": indicateurs + c.indicateurs})
