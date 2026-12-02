"""Routes FastAPI (DESIGN.md § 8).

Le pipeline tourne en tâche de fond dans le même processus (asyncio).
Le suivi se fait en interrogeant GET /evaluations/{id} toutes les 2 secondes.
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from .config import reglages
from .db import DepotPostgres
from .extraction.llm import SOURCES_LLM, ClientLLM, fournisseur
from .extraction.texte import texte_principal
from .modeles import ActionAcheteur, DemandeEvaluation, Etat
from .preuves import copie_surlignee
from .services import construire_orchestrateur, demarrer_taches_fond
from .sources.client_http import ClientHTTP

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
log = logging.getLogger(__name__)


class Services:
    depot = None
    http: ClientHTTP | None = None
    llm: ClientLLM | None = None
    orchestrateur = None
    assistant = None


services = Services()


@asynccontextmanager
async def cycle_de_vie(app: FastAPI):
    services.depot = await DepotPostgres.connecter(reglages.database_url)
    transport = None
    if reglages.enregistrer_http:
        from .sources.enregistrement import TransportEnregistreur
        transport = TransportEnregistreur(reglages.enregistrer_http, ignorer=("webgate.ec.europa.eu",))
    services.http = ClientHTTP(services.depot, transport=transport)
    services.llm = ClientLLM(services.http, services.depot)
    services.orchestrateur, services.assistant = construire_orchestrateur(
        services.depot, services.http, services.llm)
    # Les évaluations interrompues par un redémarrage reprennent.
    for ev in await services.depot.evaluations_lister():
        if ev["etat"] in (Etat.CREEE.value, Etat.IDENTIFICATION.value, Etat.EXISTENCE.value,
                          Etat.SANCTIONS.value, Etat.ETAPES_PARALLELES.value, Etat.SYNTHESE.value):
            services.orchestrateur.lancer(ev["id"])
    taches = demarrer_taches_fond(services)
    yield
    for t in taches:
        t.cancel()
    await services.http.fermer()
    await services.depot.pool.close()


app = FastAPI(title="Évaluation de fournisseurs industriels", lifespan=cycle_de_vie)


async def _evaluation(id_: int) -> dict:
    ev = await services.depot.evaluation_lire(id_)
    if not ev:
        raise HTTPException(404, "évaluation inconnue")
    return ev


def _public(resultat) -> dict:
    d = resultat.model_dump(mode="json")
    d.pop("details_internes", None)  # ex. score rapidfuzz : enregistré, jamais montré
    return d


@app.get("/sante")
async def sante():
    base = bool(services.depot) and await services.depot.base_repond()
    if not base:
        raise HTTPException(503, "la base de données ne répond pas")
    return {"ok": True, "base": base, "llm_fournisseur": fournisseur().nom, "llm_configure": bool(fournisseur().cle_api),
            "recherche_configuree": bool(reglages.search_api_key),
            "cpv_pret": bool(services.orchestrateur and services.orchestrateur.cpv
                             and services.orchestrateur.cpv.pret.is_set())}


@app.post("/evaluations")
async def creer(demande: DemandeEvaluation):
    if demande.parent_id is not None:
        await _evaluation(demande.parent_id)
    id_ = await services.depot.evaluation_creer(demande)
    if demande.parent_id is not None:
        await services.depot.action_ajouter(ActionAcheteur(
            evaluation_id=demande.parent_id, acheteur_id=demande.acheteur_id, type="correction",
            valeur={"nouvelle_evaluation": id_, "demande": demande.model_dump(mode="json")}))
    services.orchestrateur.lancer(id_)
    return {"id": id_}


@app.get("/evaluations")
async def lister(nom: str | None = Query(default=None)):
    evs = await services.depot.evaluations_lister(nom)
    res = []
    for e in evs:
        decision = None
        for a in await services.depot.actions_lire(e["id"]):
            if a.type == "decision":
                decision = a.valeur
        res.append({
            "id": e["id"], "parent_id": e["parent_id"], "demande": e["demande"], "etat": e["etat"],
            "cree_le": e["cree_le"], "projet": (e.get("projet") or {}).get("libelle"),
            "decision": decision,
        })
    return res


@app.get("/evaluations/{id_}")
async def lire(id_: int):
    ev = await _evaluation(id_)
    resultats = await services.depot.resultats_lire(id_)
    actions = await services.depot.actions_lire(id_)
    traces = await services.depot.traces_lire(id_)
    examines = {a.valeur.get("cle") for a in actions if a.type == "examen" and isinstance(a.valeur, dict)}
    projet = ev.get("projet")
    points = (projet or {}).get("points", [])
    restants = [p["cle"] for p in points if p["cle"] not in examines]
    enfants = [e["id"] for e in await services.depot.evaluations_lister() if e["parent_id"] == id_]
    return {
        **ev,
        "resultats": {n: _public(r) for n, r in sorted(resultats.items())},
        "actions": [a.model_dump(mode="json") for a in actions],
        "examines": sorted(examines),
        "points_restants": restants,
        "valider_possible": bool(projet and projet.get("valider_possible") and not restants),
        "mesures": {
            "appels_llm": len(traces),
            "jetons_entree": sum(t["jetons_entree"] for t in traces),
            "jetons_sortie": sum(t["jetons_sortie"] for t in traces),
            "cout_estime_usd": round(sum(t["cout"] for t in traces), 6),
            "duree_llm_ms": sum(t["duree_ms"] for t in traces),
            "duree_totale_s": (ev["maj_le"] - ev["cree_le"]).total_seconds()
            if ev.get("maj_le") and ev.get("cree_le") and not isinstance(ev["maj_le"], str) else None,
            "duree_etapes_ms": {n: r.duree_ms for n, r in resultats.items()},
        },
        "evaluations_reliees": {"parent": ev.get("parent_id"), "enfants": enfants},
    }


@app.get("/evaluations/{id_}/sources")
async def sources(id_: int):
    await _evaluation(id_)
    resultats = await services.depot.resultats_lire(id_)
    liste = []
    for n, r in sorted(resultats.items()):
        for s in r.sources:
            liste.append({"etape": n, **s.model_dump(mode="json")})
    faits = []
    for n, r in sorted(resultats.items()):
        for f in r.faits:
            faits.append({"etape": n, **f.model_dump(mode="json")})
    return {"sources": liste, "faits": faits}


@app.get("/sources/{id_}")
async def source(id_: int, citation: str | None = None, champ: str | None = None):
    """Copie enregistrée d'une source. citation / champ : la partie à surligner (une preuve)."""
    rep = await services.depot.cache_par_id(id_)
    if not rep or rep.source in SOURCES_LLM:
        raise HTTPException(404, "source inconnue")
    contenu = rep.contenu
    try:
        contenu = json.dumps(json.loads(contenu), ensure_ascii=False, indent=2)
    except ValueError:
        pass
    affichage = copie_surlignee(rep, citation=citation, champ=champ, texte_principal=texte_principal)
    return {"id": rep.id, "source": rep.source, "url": rep.url, "statut_http": rep.statut_http,
            "recupere_le": rep.recupere_le, "hash": rep.hash, "texte_nettoye": rep.texte_nettoye,
            "contenu": contenu[:300_000], "tronque": len(contenu) > 300_000, "affichage": affichage}


class Choix(BaseModel):
    type: Literal["identification", "existence", "sanctions"]
    candidat: str | None = None  # identification : « siren:123456789 » ou « aucun »
    continuer: bool | None = None  # existence
    reponses: list[dict] | None = None  # sanctions : [{entree_id, nom_compare, reponse}]
    commentaire: str | None = None
    acheteur_id: str = "acheteur-demo"


@app.post("/evaluations/{id_}/choix")
async def choix(id_: int, c: Choix):
    ev = await _evaluation(id_)
    attendu = {"identification": Etat.PAUSE_IDENTIFICATION, "existence": Etat.PAUSE_EXISTENCE,
               "sanctions": Etat.PAUSE_SANCTIONS}[c.type]
    if ev["etat"] != attendu.value:
        raise HTTPException(409, f"l'évaluation n'attend pas ce choix (état : {ev['etat']})")
    resultats = await services.depot.resultats_lire(id_)
    etape = {"identification": 0, "existence": 1, "sanctions": 2}[c.type]
    r = resultats.get(etape)
    affiche: dict = {"pause": ev.get("pause")}
    valeur: dict = {"pause": c.type}
    if c.type == "identification":
        cles = {f"{x['schema_id']}:{x['numero']}" for x in r.details.get("candidats", [])}
        if c.candidat != "aucun" and c.candidat not in cles:
            raise HTTPException(422, "candidat inconnu")
        affiche["candidats"] = r.details.get("candidats", [])
        valeur["candidat"] = c.candidat
    elif c.type == "existence":
        if c.continuer is None:
            raise HTTPException(422, "réponse attendue : continuer oui ou non")
        affiche["alertes"] = [a.model_dump(mode="json") for a in r.alertes]
        valeur["continuer"] = c.continuer
    else:
        corr = r.details.get("correspondances", [])
        attendues = {x["id"] for x in corr}
        rep = {x.get("id"): x.get("reponse") for x in (c.reponses or [])}
        if set(rep) != attendues or not all(v in ("meme", "pas_meme", "ne_sait_pas") for v in rep.values()):
            raise HTTPException(422, "une réponse (meme / pas_meme / ne_sait_pas) par correspondance")
        affiche["correspondances"] = corr
        valeur["reponses"] = rep
        valeur["acheteur_id"] = c.acheteur_id
    await services.depot.action_ajouter(ActionAcheteur(
        evaluation_id=id_, acheteur_id=c.acheteur_id, type="choix_pause", etape=etape,
        affiche=affiche, valeur=valeur, commentaire=c.commentaire))
    await services.depot.evaluation_maj(id_, etat=Etat.CREEE if etape == 0 else Etat.EXISTENCE)
    services.orchestrateur.lancer(id_)
    return {"ok": True}


class Examen(BaseModel):
    cle: str
    commentaire: str | None = None
    acheteur_id: str = "acheteur-demo"


@app.post("/evaluations/{id_}/examen")
async def examen(id_: int, e: Examen):
    ev = await _evaluation(id_)
    points = (ev.get("projet") or {}).get("points", [])
    point = next((p for p in points if p["cle"] == e.cle), None)
    if point is None:
        raise HTTPException(422, "point inconnu")
    await services.depot.action_ajouter(ActionAcheteur(
        evaluation_id=id_, acheteur_id=e.acheteur_id, type="examen", etape=point["etape"],
        affiche=point, valeur={"cle": e.cle}, commentaire=e.commentaire))
    return {"ok": True}


class Decision(BaseModel):
    decision: Literal["valider", "refuser", "modifier"]
    decision_modifiee: str | None = None  # Modifier : autre décision
    condition: str | None = None  # Modifier : ex. « commande limitée à 50 000 € »
    commentaire: str | None = None
    acheteur_id: str = "acheteur-demo"


@app.post("/evaluations/{id_}/decision")
async def decision(id_: int, d: Decision):
    etat = await lire(id_)
    projet = etat.get("projet")
    if not projet:
        raise HTTPException(409, "pas encore de projet de décision")
    if d.decision == "valider" and not etat["valider_possible"]:
        raise HTTPException(409, "Valider est impossible : un point n'est pas examiné, ou le projet est « Arrêté »")
    if d.decision == "modifier" and not (d.decision_modifiee or d.condition):
        raise HTTPException(422, "Modifier : choisir une autre décision ou ajouter une condition")
    await services.depot.action_ajouter(ActionAcheteur(
        evaluation_id=id_, acheteur_id=d.acheteur_id, type="decision",
        affiche={"projet": projet["libelle"], "points": [p["cle"] for p in projet["points"]]},
        valeur={"decision": d.decision, "projet_propose": projet["libelle"],
                "decision_modifiee": d.decision_modifiee, "condition": d.condition},
        commentaire=d.commentaire))
    await services.depot.evaluation_maj(id_, etat=Etat.DECIDEE)
    return {"ok": True}


@app.post("/evaluations/{id_}/suggestion")
async def suggestion(id_: int):
    ev = await _evaluation(id_)
    if services.assistant is None:
        raise HTTPException(503, "assistant indisponible")
    resultats = await services.depot.resultats_lire(id_)
    return await services.assistant(ev, resultats)
