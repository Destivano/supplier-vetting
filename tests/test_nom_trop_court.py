"""Étape 0 : le registre français refuse un nom trop court (« ST ») → INTROUVABLE (R0.5) et arrêt.

Cas réels (évaluations n° 25 et 33, 02/12/2026) : l'API Recherche d'entreprises répond HTTP 400
{"erreur":"3 caractères minimum pour les termes de la requête (ou utilisez au moins un filtre)"}.
Ce n'est pas une panne. La recherche web trouvait abbreviationfinder.org, compté comme « trace » :
NON VÉRIFIABLE, puis « Favorable avec réserves » pour « st ». Désormais : INTROUVABLE, ARRÊT, et
l'acheteur corrige la demande avec le nom légal complet. Sans réseau (réponses simulées).
"""

from datetime import date

import httpx

from app.config import reglages
from app.contexte import ContexteEvaluation
from app.db import DepotMemoire
from app.etapes.etape0_identite import etape0
from app.extraction.llm import ClientLLM
from app.modeles import DemandeEvaluation
from app.regles.etape0 import RAISON_NOM_TROP_COURT
from app.services import construire_orchestrateur
from app.sources.client_http import ClientHTTP

REFUS = '{"erreur":"3 caractères minimum pour les termes de la requête (ou utilisez au moins un filtre)"}'
PAGE = "<html><body><h1>ST</h1><p>What does ST stand for? ST meaning: street, saint, standard time.</p></body></html>"


def repondre(requete: httpx.Request) -> httpx.Response:
    hote = requete.url.host
    if "recherche-entreprises" in hote:
        return httpx.Response(400, text=REFUS)
    if "tavily" in hote:  # la recherche web trouve un site sans rapport avec l'entreprise
        return httpx.Response(200, json={"results": [
            {"url": "https://www.abbreviationfinder.org/acronyms/st.html", "title": "ST meaning",
             "content": "What does ST stand for?"}]})
    if "abbreviationfinder" in hote:
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})
    if "gleif" in hote:
        return httpx.Response(200, json={"data": []})
    return httpx.Response(404, text="")


def services(monkeypatch, repondeur=repondre):
    monkeypatch.setattr(reglages, "search_api_key", "cle-de-test")
    depot = DepotMemoire()
    http = ClientHTTP(depot, transport=httpx.MockTransport(repondeur), attente_base_s=0, attente_max_s=0)
    llm = ClientLLM(http, depot, cle_api=None, fournisseur_llm="commandcode")  # pas de clé : LLM indisponible
    return depot, http, llm


async def test_etape0_nom_trop_court_introuvable(monkeypatch):
    depot, http, llm = services(monkeypatch)
    ctx = ContexteEvaluation(evaluation_id=1, demande=DemandeEvaluation(nom="ST", pays="FR"), depot=depot,
                             http=http, llm=llm, aujourdhui=date(2026, 12, 2))
    r = await etape0(ctx)
    assert (r.statut.value, r.regle) == ("INTROUVABLE", "R0.5")
    assert RAISON_NOM_TROP_COURT in r.raisons
    assert "registre officiel du pays non accessible" not in r.manque
    assert not any("indisponible (HTTP 400)" in m for m in r.manque)


async def test_st_s_arrete_apres_l_etape0(monkeypatch):
    depot, http, llm = services(monkeypatch)
    orch, _ = construire_orchestrateur(depot, http, llm)
    orch.aujourdhui = lambda: date(2026, 12, 2)
    id_ = await depot.evaluation_creer(DemandeEvaluation(nom="ST", pays="FR"))
    await orch.executer(id_)
    ev = await depot.evaluation_lire(id_)
    resultats = await depot.resultats_lire(id_)
    assert sorted(resultats) == [0]  # les étapes 1 à 6 ne sont pas lancées
    assert ev["arret"]["etape"] == 0 and ev["arret"]["raison"] == RAISON_NOM_TROP_COURT
    assert ev["projet"]["libelle"] == "Arrêté"


async def test_autre_http_400_reste_une_panne(monkeypatch):
    def autre_400(requete):
        if "recherche-entreprises" in requete.url.host:
            return httpx.Response(400, text='{"erreur":"paramètre inconnu"}')
        return repondre(requete)

    depot, http, llm = services(monkeypatch, autre_400)
    ctx = ContexteEvaluation(evaluation_id=1, demande=DemandeEvaluation(nom="ST", pays="FR"), depot=depot,
                             http=http, llm=llm, aujourdhui=date(2026, 12, 2))
    r = await etape0(ctx)
    assert r.regle != "R0.5"
    assert any("indisponible (HTTP 400)" in m for m in r.manque)
