"""Assistant IA de correction : propose une demande corrigée {nom, pays, site}, jamais un statut.

Il lit la demande et le résultat de l'étape 0 (candidats du registre, sites examinés, résultats de
recherche en cache). Sa proposition passe par le vérificateur : la citation doit exister mot pour
mot dans la source citée et contenir le nom ou le site proposé. L'acheteur la lance lui-même.
"""

from __future__ import annotations

import json

from .extraction.llm import LLMIndisponible
from .extraction.texte import domaine
from .extraction.verificateur import normaliser_texte
from .modeles import NOMS_PAYS, DemandeEvaluation, ResultatEtape

VERSION_PROMPT = "assistant-v1"
CONSIGNE = """Tu aides un acheteur à corriger sa demande d'évaluation d'un fournisseur.
On te donne la demande et des sources numérotées (résultats de recherche web, entrées d'un registre).
Propose une demande corrigée qui désigne mieux l'entreprise, par exemple un nom plus précis ou le site officiel.
Réponds uniquement en JSON :
{"nom": "...", "pays": "code ISO à 2 lettres ou inconnu", "site": "domaine ou null", "source": numéro de la source, "citation": "passage COPIÉ MOT POUR MOT de cette source, qui contient le nom ou le site proposé"}
Si aucune source ne permet une meilleure demande, réponds {"aucune": true}.
Tu ne donnes jamais d'avis, de statut, de note ni de décision sur le fournisseur."""


async def sources_assistant(depot, r0: ResultatEtape | None) -> list[dict]:
    """Sources numérotées : résultats de recherche en cache + candidats du registre."""
    sources: list[dict] = []
    if r0 is None:
        return sources
    for s in r0.sources:
        if s.nom.startswith("recherche web") and s.source_cache_id:
            rep = await depot.cache_par_id(s.source_cache_id)
            if rep is None:
                continue
            for r in json.loads(rep.contenu).get("results", [])[:5]:
                sources.append({"url": r.get("url", ""),
                                "texte": f"{r.get('title', '')}\n{(r.get('content') or '')[:600]}"})
    for c in r0.details.get("candidats", [])[:8]:
        sources.append({"url": c.get("source_url", ""),
                        "texte": f"{c['nom_legal']} — {c['schema_id'].upper()} {c['numero']} — {c.get('adresse', '')}"})
    return sources


def verifier_proposition(p: dict, sources: list[dict]) -> tuple[bool, str]:
    try:
        src = sources[int(p.get("source")) - 1]
    except (TypeError, ValueError, IndexError):
        return False, "source inconnue"
    citation = normaliser_texte(p.get("citation") or "")
    if not citation or citation not in normaliser_texte(src["texte"]):
        return False, "citation absente de la source"
    nom = normaliser_texte(p.get("nom") or "")
    site = domaine(p.get("site")) if p.get("site") else None
    if not ((nom and nom in citation) or (site and site.split(".")[0] in citation)):
        return False, "ni le nom ni le site proposé ne sont dans la citation"
    return True, "citation vérifiée mot pour mot"


def construire_assistant(depot, llm):
    async def assistant(ev: dict, resultats: dict[int, ResultatEtape]) -> dict:
        demande = DemandeEvaluation(**ev["demande"])
        r0 = resultats.get(0)
        sources = await sources_assistant(depot, r0)
        if not sources:
            return {"message": "Pas de source à proposer : corrigez la demande vous-même."}
        message = (f"Demande : nom « {demande.nom} », pays « {NOMS_PAYS.get(demande.pays, demande.pays)} », "
                   f"site « {demande.site or 'non donné'} ».\n"
                   f"Résultat de l'identification : {r0.statut.value if r0 else '—'} ; "
                   f"{'; '.join((r0.raisons if r0 else [])[:2])}\n\nSources :\n"
                   + "\n".join(f"[{i}] {s['url']}\n{s['texte']}" for i, s in enumerate(sources, start=1)))
        try:
            p = await llm.completer_json(consigne=CONSIGNE, message=message, version_prompt=VERSION_PROMPT,
                                         evaluation_id=ev["id"], etape=None)
        except LLMIndisponible as e:
            return {"message": f"Assistant indisponible ({e}). Corrigez la demande vous-même."}
        if p.get("aucune"):
            return {"message": "L'assistant ne trouve pas de meilleure demande dans les sources consultées."}
        ok, raison = verifier_proposition(p, sources)
        if not ok:
            return {"message": f"Proposition rejetée par le vérificateur ({raison}). Corrigez la demande vous-même."}
        try:
            corrigee = DemandeEvaluation(nom=p["nom"], pays=p.get("pays") or demande.pays,
                                         site=p.get("site") or None, produit=demande.produit,
                                         montant=demande.montant)
        except Exception:
            return {"message": "Proposition invalide. Corrigez la demande vous-même."}
        src = sources[int(p["source"]) - 1]
        return {"demande": {"nom": corrigee.nom, "pays": corrigee.pays, "site": corrigee.site},
                "source_url": src["url"], "citation": p["citation"], "verification": raison}

    return assistant
