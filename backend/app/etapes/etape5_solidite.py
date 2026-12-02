"""Étape 5 · Solidité : peut-elle livrer cette commande sans faire défaut ?

Sans nouvel appel LLM : chiffres officiels du registre (en cache) et chiffres du site extraits à
l'étape 4 (relus dans ses faits vérifiés).
"""

from __future__ import annotations

import re

from ..contexte import ContexteEvaluation
from ..modeles import ResultatEtape, SourceUtilisee
from ..preuves import LecteurPreuves, lien_officiel, preuve_de_fait, preuves_dump
from ..regles.etape5 import EntreeSolidite, montant, nombre, regle_etape5
from ..sources.prh import MEMBRE_CA, MEMBRE_RESULTAT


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

    # Preuves : champs du registre, membres iXBRL des comptes, phrases du site.
    lecteur = LecteurPreuves(ctx.depot)
    lien = lien_officiel(e.schema_id, e.numero)
    dans = await lecteur.dans_resultat(e.source_registre_id, None, e.numero) if e.numero else ""
    p_eff = []
    if entree.tranche:
        p_eff.append(await lecteur.champ(e.source_registre_id, "tranche_effectif_salarie", entree.tranche, dans=dans,
                                         lien=lien, libelle="tranche d'effectif dans le registre"))
    if f_eff:
        p_eff.append(preuve_de_fait(f_eff, "effectif lu sur le site"))
    p_fin, p_ca = [], []
    annees = sorted((a for a, v in entree.finances.items() if isinstance(v, dict)), reverse=True)[:3]
    sources_fin = [x for x in registre.get("sources_finances", []) if x.get("source_cache_id")]
    for a in annees:
        if e.schema_id == "siren":
            base = f"{dans}.finances.{a}" if dans else f"finances.{a}"
            pa = await lecteur.champ(e.source_registre_id, "ca", dans=base, lien=lien, libelle=f"CA {a} dans le registre")
            pr = await lecteur.champ(e.source_registre_id, "resultat_net", dans=base, lien=lien,
                                     libelle=f"résultat net {a} dans le registre")
        elif sources_fin:  # Finlande : membres iXBRL des comptes déposés au PRH
            cid = sources_fin[-1]["source_cache_id"]
            pa = await lecteur.texte(cid, f"fi_MC:{MEMBRE_CA}", libelle=f"CA {a} : membre iXBRL fi_MC:{MEMBRE_CA}")
            pr = await lecteur.texte(cid, f"fi_MC:{MEMBRE_RESULTAT}",
                                     libelle=f"résultat {a} : membre iXBRL fi_MC:{MEMBRE_RESULTAT}")
        else:
            pa = pr = None
        p_fin += [pa, pr]
        if not p_ca and entree.finances[a].get("ca") is not None and pa:
            p_ca = [pa.model_copy(update={"libelle": f"CA lu dans les comptes ({a})"})]
    if not annees and f_ca:
        p_fin.append(preuve_de_fait(f_ca, "chiffre d'affaires lu sur le site"))
    p_iso = [preuve_de_fait(f, "certification lue sur le site") for f in faits4
             if f.champ == "certification" and re.search(r"iso\s*9001", f.valeur, re.I)][:1]
    par_nom = {"Effectif": p_eff, "Finances": p_fin, "Capacité pour la commande": p_ca, "ISO 9001": p_iso}
    # Rien trouvé (INFORMATION INSUFFISANTE) : la preuve est la source consultée, la fiche du registre.
    p_vide = await lecteur.champ(e.source_registre_id, None, e.numero, lien=lien,
                                 libelle="fiche du registre consultée (rien trouvé)") if e.numero else None
    for i in c.indicateurs:
        liste = [x for x in par_nom.get(i["nom"], []) if x]
        if not liste and i.get("statut") and p_vide:
            liste = [p_vide]
        i["preuves"] = preuves_dump(*liste)
    par_alerte = {"resultats_negatifs": p_fin, "montant_eleve": p_ca}
    alertes = [a.model_copy(update={"preuves": [x for x in par_alerte.get(a.code, []) if x]}) for a in c.alertes]
    return ResultatEtape(etape=5, statut=c.statut, regle=c.regle, raisons=c.raisons, alertes=alertes,
                         manque=c.manque, sources=sources, faits=faits,
                         details={"indicateurs": c.indicateurs})
