"""Étape 5 · Solidité : peut-elle livrer cette commande sans faire défaut ?

Sans nouvel appel LLM : chiffres officiels du registre (en cache) et chiffres du site extraits à
l'étape 4 (relus dans ses faits vérifiés).
"""

from __future__ import annotations

import re

from ..contexte import ContexteEvaluation
from ..modeles import ResultatEtape, SourceUtilisee
from ..regles.etape5 import EntreeSolidite, montant, nombre, regle_etape5


async def etape5(ctx: ContexteEvaluation) -> ResultatEtape:
    e = ctx.entite
    r4 = ctx.resultats.get(4)
    faits4 = r4.faits if r4 else []
    sources: list[SourceUtilisee] = []

    def premier(champ: str):
        return next((f for f in faits4 if f.champ == champ), None)

    f_eff = premier("effectif")
    f_ca = premier("chiffre_affaires")
    iso = any(f.champ == "certification" and re.search(r"iso\s*9001", f.valeur, re.I) for f in faits4)
    registre = e.registre or {}
    entree = EntreeSolidite(
        tranche=registre.get("tranche_effectif") if e.schema_id == "siren" else None,
        effectif_site=nombre(f_eff.valeur) if f_eff else None,
        finances=registre.get("finances") or {},
        source_finances=registre.get("source_finances") or registre.get("source"),
        ca_site=montant(f_ca.valeur) if f_ca else None,
        iso9001_site=iso, montant=ctx.demande.montant,
        finances_inaccessibles=registre.get("finances_inaccessibles"),
    )
    if not e.schema_id:
        entree.finances_inaccessibles = "pas de registre accessible"
    if e.source_registre_id:
        rep = await ctx.depot.cache_par_id(e.source_registre_id)
        if rep:
            sources.append(rep.source_utilisee(f"{registre.get('source', 'registre')} (relu en cache)"))
    for s in registre.get("sources_finances", []):
        sources.append(SourceUtilisee(**s))
    c = regle_etape5(entree)
    faits = [f for f in (f_eff, f_ca) if f] + [f for f in faits4 if f.champ == "certification"]
    return ResultatEtape(etape=5, statut=c.statut, regle=c.regle, raisons=c.raisons, alertes=c.alertes,
                         manque=c.manque, sources=sources, faits=faits,
                         details={"indicateurs": c.indicateurs})
