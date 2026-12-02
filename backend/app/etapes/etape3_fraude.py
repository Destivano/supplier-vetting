"""Étape 3 · Signaux de fraude : ce que montre le site est-il cohérent avec les sources officielles ?

Sources : registre de l'étape 0 (en cache), RDAP (âge du domaine), VIES (TVA). Pas de LLM :
on relit les faits vérifiés du site (étape 0).
"""

from __future__ import annotations

from ..contexte import ContexteEvaluation
from ..extraction.texte import domaine
from ..modeles import Preuve, ResultatEtape, SourceUtilisee
from ..preuves import VIES_FORMULAIRE, LecteurPreuves, chemin_json, lien_officiel, preuve_de_fait, preuves_dump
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
    rep_etab = rep_rdap = rep_vies = None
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
                etab, rep_etab = await rne.etablissement_au_code_postal(ctx.http, e.numero, code_postal_site)
                sources.append(rep_etab.source_utilisee(f"registre FR (établissements au {code_postal_site})"))
            except SourceIndisponible as err:
                sources.append(SourceUtilisee(nom="registre FR (établissements)", url=rne.URL, erreur=err.raison))
        else:
            etab = None  # hors France : les autres établissements ne sont pas consultables

    date_domaine = None
    if e.domaine:
        try:
            date_domaine, rep_rdap = await rdap.date_creation(ctx.http, e.domaine)
            sources.append(rep_rdap.source_utilisee(f"RDAP ({rdap.domaine_enregistrable(e.domaine)})"))
        except SourceIndisponible as err:
            sources.append(SourceUtilisee(nom="RDAP", url=f"https://rdap.org/domain/{e.domaine}", erreur=err.raison))

    tva_valide = None
    if e.schema_id == "krs":  # Pologne : la TVA se calcule avec le NIP, pas avec le KRS
        tva = ("PL", e.registre["nip"]) if e.registre.get("nip") else None
    else:
        tva = vies.tva_depuis_identifiant(e.schema_id, e.numero)
    if tva:
        try:
            tva_valide, rep_vies = await vies.verifier(ctx.http, *tva)
            sources.append(rep_vies.source_utilisee(f"VIES ({tva[0]}{tva[1]})"))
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
    indicateurs = indicateurs + c.indicateurs

    # Preuves de chaque ligne.
    lecteur = LecteurPreuves(ctx.depot)
    lien = lien_officiel(e.schema_id, e.numero)
    dans = await lecteur.dans_resultat(e.source_registre_id, None, e.numero) if e.numero else ""
    faits0 = r0.faits if r0 else []
    faits_site = [f for f in faits0 if e.site and f.url.startswith(e.site.rstrip("/"))] or faits0

    def faits_champ(*champs: str):
        return [f for f in faits_site if f.champ.lower() in champs]

    async def registre(valeur, libelle):
        return await lecteur.champ(e.source_registre_id, None, valeur, dans=dans, lien=lien, libelle=libelle)

    preuves: dict[str, list] = {}
    srcs0 = [x for x in (r0.sources if r0 else []) if x.source_cache_id and e.site and x.nom.startswith("site")]
    s_site = next((x for x in srcs0 if x.url.rstrip("/") == e.site.rstrip("/")), None) or next(
        (x for x in srcs0 if domaine(x.url) == domaine(e.site)), None)
    preuves["Site retenu"] = [Preuve(source_cache_id=s_site.source_cache_id if s_site else None, url=e.site or "",
                                     recupere_le=s_site.recupere_le if s_site else None, ouvrir=e.site)] if e.site else []
    if e.code_activite:
        preuves["Code d'activité"] = [await registre(e.code_activite, "code d'activité dans le registre")]
    ids = [f for f in faits_champ("siren", "siret", "rcs", "tva", "krs", "nip", "regon", "y_tunnus")
           if any(n.replace(" ", "") in f.valeur.replace(" ", "").replace(".", "") for n in numeros_site)]
    preuves["Identifiant du site"] = [preuve_de_fait(f, "identifiant lu sur le site") for f in ids[:2]] + (
        [await registre(e.numero, "identifiant dans le registre")] if e.numero else [])
    p_adr = [preuve_de_fait(f, "adresse lue sur le site") for f in faits_champ("code_postal", "adresse")[:1]]
    if rep_etab is not None:
        p_adr.append(await lecteur.champ(rep_etab.id, "code_postal", code_postal_site,
                                         libelle="établissement du registre à ce code postal"))
    elif e.code_postal:
        p_adr.append(await registre(e.code_postal, "code postal du siège dans le registre"))
    preuves["Adresse du site"] = p_adr
    if rep_rdap is not None:
        _, obj = await lecteur.reponse(rep_rdap.id)
        ch = chemin_json(obj, "eventAction", "registration") if obj is not None else None
        preuves["Date de création du domaine"] = [await lecteur.champ(
            rep_rdap.id, "eventDate", dans=ch.rsplit(".", 1)[0] if ch else "", lien=rep_rdap.url,
            libelle="événement « registration » du RDAP")]
    if rep_vies is not None:
        _, obj = await lecteur.reponse(rep_vies.id)
        cle_tva = "valid" if isinstance(obj, dict) and "valid" in obj else "isValid"
        preuves["TVA (VIES)"] = [await lecteur.champ(rep_vies.id, cle_tva, lien=VIES_FORMULAIRE,
                                                     libelle="réponse VIES (refaire la vérification avec le formulaire)")]
    if e.date_creation:
        preuves["Date de création de l'entreprise"] = [await registre(e.date_creation, "date de création dans le registre")]
    for i in indicateurs:
        i["preuves"] = preuves_dump(*preuves.get(i["nom"], []))
    par_alerte = {"domaine_recent": "Date de création du domaine", "tva_non_valide": "TVA (VIES)",
                  "entreprise_recente": "Date de création de l'entreprise"}
    alertes = [a.model_copy(update={"preuves": [x for x in preuves.get(par_alerte.get(a.code, ""), []) if x]})
               for a in c.alertes]
    return ResultatEtape(etape=3, statut=c.statut, regle=c.regle, raisons=c.raisons + raisons_adresse, alertes=alertes,
                         manque=c.manque, sources=sources,
                         details={"indicateurs": indicateurs})
