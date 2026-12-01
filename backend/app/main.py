"""Routes FastAPI (DESIGN.md § 8)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query

from .config import reglages
from .db import DepotPostgres
from .modeles import DemandeEvaluation
from .sources.client_http import ClientHTTP
from .extraction.llm import ClientLLM

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")


class Services:
    depot = None
    http: ClientHTTP | None = None
    llm: ClientLLM | None = None


services = Services()


@asynccontextmanager
async def cycle_de_vie(app: FastAPI):
    services.depot = await DepotPostgres.connecter(reglages.database_url)
    services.http = ClientHTTP(services.depot)
    services.llm = ClientLLM(services.http, services.depot)
    yield
    await services.http.fermer()
    await services.depot.pool.close()


app = FastAPI(title="Évaluation de fournisseurs industriels", lifespan=cycle_de_vie)


@app.get("/sante")
async def sante():
    return {"ok": True, "llm_configure": bool(reglages.groq_api_key),
            "recherche_configuree": bool(reglages.search_api_key)}


@app.post("/evaluations")
async def creer(demande: DemandeEvaluation):
    id_ = await services.depot.evaluation_creer(demande)
    return {"id": id_}


@app.get("/evaluations")
async def lister(nom: str | None = Query(default=None)):
    return await services.depot.evaluations_lister(nom)


@app.get("/evaluations/{id_}")
async def lire(id_: int):
    ev = await services.depot.evaluation_lire(id_)
    if not ev:
        raise HTTPException(404, "évaluation inconnue")
    return ev
