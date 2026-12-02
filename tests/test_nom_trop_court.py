"""Étape 0 : le registre français refuse un nom trop court (« ST ») → message clair, pas « indisponible ».

Cas réel (évaluation n° 25, 02/12/2026) : l'API Recherche d'entreprises répond HTTP 400
{"erreur":"3 caractères minimum pour les termes de la requête (ou utilisez au moins un filtre)"}.
Ce n'est pas une panne : l'acheteur doit taper le nom légal complet. Sans réseau (réponses simulées).
"""

from datetime import date

import httpx

from app.config import reglages
from app.contexte import ContexteEvaluation
from app.db import DepotMemoire
from app.etapes.etape0_identite import MESSAGE_NOM_TROP_COURT, etape0
from app.modeles import DemandeEvaluation
from app.sources.client_http import ClientHTTP

REFUS = '{"erreur":"3 caractères minimum pour les termes de la requête (ou utilisez au moins un filtre)"}'


def repondre(requete: httpx.Request) -> httpx.Response:
    if "recherche-entreprises" in requete.url.host:
        return httpx.Response(400, text=REFUS)
    if "gleif" in requete.url.host:
        return httpx.Response(200, json={"data": []})
    return httpx.Response(500, text="non prévu")


async def lancer(monkeypatch, repondeur) -> list[str]:
    monkeypatch.setattr(reglages, "search_api_key", "")  # pas de recherche web : seul le registre compte
    depot = DepotMemoire()
    http = ClientHTTP(depot, transport=httpx.MockTransport(repondeur), attente_base_s=0, attente_max_s=0)
    ctx = ContexteEvaluation(evaluation_id=1, demande=DemandeEvaluation(nom="ST", pays="FR"), depot=depot,
                             http=http, llm=None, aujourdhui=date(2026, 12, 2))
    r = await etape0(ctx)
    return r.manque


async def test_nom_trop_court_message_clair(monkeypatch):
    manque = await lancer(monkeypatch, repondre)
    assert MESSAGE_NOM_TROP_COURT in manque
    assert MESSAGE_NOM_TROP_COURT.startswith("nom trop court pour le registre (3 lettres minimum par mot)")
    assert not any("indisponible (HTTP 400)" in m for m in manque)


async def test_autre_http_400_reste_une_panne(monkeypatch):
    def autre_400(requete):
        if "recherche-entreprises" in requete.url.host:
            return httpx.Response(400, text='{"erreur":"paramètre inconnu"}')
        return repondre(requete)

    manque = await lancer(monkeypatch, autre_400)
    assert MESSAGE_NOM_TROP_COURT not in manque
    assert any("indisponible (HTTP 400)" in m for m in manque)
