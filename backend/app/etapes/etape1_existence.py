"""Étape 1 · Existence légale : fonctionne-t-elle aujourd'hui ?

Sources : la réponse du registre de l'étape 0 (relue, en cache) et le BODACC pour la France.
Pas de LLM : les données sont déjà des champs.
"""

from __future__ import annotations

from ..contexte import ContexteEvaluation
from ..modeles import ResultatEtape, SourceUtilisee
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
    if e.schema_id == "siren" and etat == "active":
        try:
            avis, rep = await bodacc.procedures_collectives(ctx.http, e.numero)
            sources.append(rep.source_utilisee("BODACC (procédures collectives)"))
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
    return ResultatEtape(
        etape=1, statut=c.statut, regle=c.regle, raisons=c.raisons, alertes=c.alertes,
        manque=c.manque, sources=sources,
        details={"etat_registre": etat, "procedures": avis or [],
                 "date_creation": e.date_creation},
    )
