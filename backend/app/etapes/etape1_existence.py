"""Étape 1 · Existence légale : fonctionne-t-elle aujourd'hui ?

Sources : la réponse du registre de l'étape 0 (relue, en cache) et le BODACC pour la France.
Pas de LLM : les données sont déjà des champs.
"""

from __future__ import annotations

from ..contexte import ContexteEvaluation
from ..modeles import Preuve, ResultatEtape, SourceUtilisee
from ..preuves import LecteurPreuves, lien_officiel, preuves_dump
from ..regles.etape1 import regle_etape1
from ..sources import bodacc
from ..sources.client_http import SourceIndisponible


async def etape1(ctx: ContexteEvaluation) -> ResultatEtape:
    e = ctx.entite
    sources: list[SourceUtilisee] = []
    registre = (e.registre or {}).get("source") or "registre"
    etat = (e.registre or {}).get("etat")
    if e.schema_id == "siren":
        etat = {"A": "active", "C": "cessee"}.get((e.registre or {}).get("etat_administratif"))
    if e.source_registre_id:
        rep = await ctx.depot.cache_par_id(e.source_registre_id)
        if rep:
            sources.append(rep.source_utilisee(f"{registre} (relu en cache)"))

    avis: list[dict] | None = (e.registre or {}).get("procedures", [])
    rep_bodacc = None
    if e.schema_id == "siren" and etat == "active":
        try:
            avis, rep_bodacc = await bodacc.procedures_collectives(ctx.http, e.numero)
            sources.append(rep_bodacc.source_utilisee("BODACC (procédures collectives)"))
        except SourceIndisponible as err:
            avis = None
            sources.append(SourceUtilisee(nom="BODACC", url=bodacc.URL, erreur=err.raison))

    site_en_ligne = False
    r0 = ctx.resultats.get(0)
    if r0 and e.site:
        site_en_ligne = any(s["url"] == e.site and not s.get("erreur")
                            for s in r0.details.get("sites", []))
    c = regle_etape1(etat if e.schema_id else None, avis, registre=registre,
                     site_en_ligne=site_en_ligne)

    # Preuves : le champ du registre (état, date de création) et l'annonce du BODACC.
    lecteur = LecteurPreuves(ctx.depot)
    lien = lien_officiel(e.schema_id, e.numero)
    dans = await lecteur.dans_resultat(e.source_registre_id, None, e.numero) if e.numero else ""
    indicateurs = []
    if e.schema_id:
        p_etat = await lecteur.champ(e.source_registre_id, "etat_administratif", dans=dans, lien=lien,
                                     libelle="état dans le registre")
        if p_etat and not p_etat.champ_json:  # registre sans champ « état » : la fiche de l'entité
            p_etat = await lecteur.champ(e.source_registre_id, None, e.numero, lien=lien, libelle="fiche du registre")
        st_etat = "NON SATISFAIT" if c.regle == "R1.2" else ("VÉRIFIÉ" if etat else None)
        indicateurs.append({"nom": "État administratif (registre)", "valeur": {"active": "active", "cessee": "cessée"}
                            .get(etat or "", "inconnu"), "statut": st_etat, "regle": "R1.2" if st_etat else "",
                            "preuves": preuves_dump(p_etat)})
    preuves_avis = []
    for i, a in enumerate(avis or []):
        if a.get("url") and rep_bodacc is not None:
            p = await lecteur.champ(rep_bodacc.id, "url_complete", a["url"], lien=a["url"],
                                    libelle=f"annonce BODACC du {a.get('date')}")
        else:
            p = await lecteur.champ(e.source_registre_id, None, e.numero, lien=lien, libelle="procédure dans le registre")
        preuves_avis.append(p)
        indicateurs.append({"nom": f"Procédure collective ({a.get('date') or 'date inconnue'})",
                            "valeur": a.get("nature") or a.get("famille") or "procédure",
                            "preuves": preuves_dump(p)})
    if c.regle in ("R1.1", "R1.3", "R1.4", "R1.7") and e.schema_id:
        if preuves_avis:
            p_proc = preuves_avis
        elif rep_bodacc is not None:  # aucun avis : la réponse (vide) du BODACC
            p_proc = [Preuve(source_cache_id=rep_bodacc.id, url=rep_bodacc.url, recupere_le=rep_bodacc.recupere_le,
                             libelle="réponse du BODACC (aucun avis)")]
        else:  # hors France : les procédures sont dans la fiche du registre
            p_proc = [await lecteur.champ(e.source_registre_id, None, e.numero, lien=lien,
                                          libelle="fiche du registre (aucune procédure)")]
        indicateurs.append({"nom": "Procédures collectives en cours", "valeur": c.raisons[-1],
                            "statut": c.statut.value, "regle": c.regle, "preuves": preuves_dump(*p_proc)})
    if e.date_creation:
        p = await lecteur.champ(e.source_registre_id, None, e.date_creation, dans=dans, lien=lien,
                                libelle="date de création dans le registre")
        indicateurs.append({"nom": "Date de création (registre)", "valeur": e.date_creation, "preuves": preuves_dump(p)})
    alertes = [a.model_copy(update={"preuves": [p for p in preuves_avis[:1] if p]}) for a in c.alertes]
    return ResultatEtape(
        etape=1, statut=c.statut, regle=c.regle, raisons=c.raisons, alertes=alertes,
        manque=c.manque, sources=sources,
        details={"etat_registre": etat, "procedures": avis or [],
                 "date_creation": e.date_creation, "indicateurs": indicateurs},
    )
