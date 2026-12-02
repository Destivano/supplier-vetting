"""Cache du client HTTP : réponse trop ancienne → nouvel appel ; panne → ancienne réponse datée."""

import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.db import DepotMemoire
from app.extraction.llm import ClientLLM, LLMIndisponible
from app.modeles import TextePage
from app.sources.client_http import ClientHTTP, SourceIndisponible


class Horloge:
    def __init__(self):
        self.t = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t


def transport(reponses):
    """reponses : liste de (statut, texte) servie dans l'ordre ; compte les appels."""
    appels = []

    def gerer(requete):
        appels.append(str(requete.url))
        statut, texte, *entetes = reponses[min(len(appels) - 1, len(reponses) - 1)]
        return httpx.Response(statut, text=texte, headers=(entetes[0] if entetes else {}))

    return httpx.MockTransport(gerer), appels


def client(depot, reponses, horloge=None):
    t, appels = transport(reponses)
    return ClientHTTP(depot, transport=t, maintenant=horloge, attente_base_s=0, attente_max_s=0), appels


async def test_reponse_recente_relue_dans_le_cache():
    depot, h = DepotMemoire(), Horloge()
    c, appels = client(depot, [(200, '{"a": 1}')], h)
    r1 = await c.obtenir("recherche_entreprises", "rexel", "https://x.test/a")
    h.t += timedelta(hours=2)
    r2 = await c.obtenir("recherche_entreprises", "rexel", "https://x.test/a")
    assert len(appels) == 1
    assert not r1.depuis_cache and r2.depuis_cache
    assert r2.recupere_le == r1.recupere_le


async def test_reponse_trop_ancienne_nouvel_appel():
    depot, h = DepotMemoire(), Horloge()
    c, appels = client(depot, [(200, '{"v": 1}'), (200, '{"v": 2}')], h)
    await c.obtenir("recherche_entreprises", "rexel", "https://x.test/a")
    h.t += timedelta(hours=25)  # registre : 24 h
    r = await c.obtenir("recherche_entreprises", "rexel", "https://x.test/a")
    assert len(appels) == 2
    assert r.json_contenu() == {"v": 2}


async def test_panne_garde_ancienne_reponse_avec_sa_date():
    depot, h = DepotMemoire(), Horloge()
    c, appels = client(depot, [(200, '{"v": 1}'), (503, "panne")], h)
    r1 = await c.obtenir("bodacc", "670500412", "https://x.test/b")
    h.t += timedelta(days=2)
    r2 = await c.obtenir("bodacc", "670500412", "https://x.test/b")
    assert r2.perimee and r2.json_contenu() == {"v": 1}
    assert r2.recupere_le == r1.recupere_le
    assert len(appels) == 1 + 3  # 3 essais
    assert len(depot.cache) == 1  # la panne n'est jamais enregistrée


async def test_panne_sans_cache_leve_source_indisponible():
    depot = DepotMemoire()
    c, _ = client(depot, [(429, "trop", {"retry-after": "0"})])
    with pytest.raises(SourceIndisponible):
        await c.obtenir("vies", "fr1", "https://x.test/v")
    assert depot.cache == []


async def test_404_est_un_fait_enregistre():
    depot = DepotMemoire()
    c, _ = client(depot, [(404, "aucun résultat")])
    r = await c.obtenir("gleif", "x", "https://x.test/g")
    assert r.statut_http == 404 and len(depot.cache) == 1


async def test_429_puis_200_reussit():
    depot = DepotMemoire()
    c, appels = client(depot, [(429, "", {"retry-after": "0"}), (200, "ok")])
    r = await c.obtenir("recherche_web", "q", "https://x.test/s")
    assert r.contenu == "ok" and len(appels) == 2


async def test_401_alerte_sans_nouvel_essai():
    depot = DepotMemoire()
    c, appels = client(depot, [(401, "clé refusée")])
    with pytest.raises(SourceIndisponible) as e:
        await c.obtenir("recherche_web", "q", "https://x.test/s")
    assert e.value.statut_http == 401 and len(appels) == 1


def reponse_groq(contenu, entree=100, sortie=20):
    return json.dumps({"choices": [{"message": {"content": contenu}}],
                       "usage": {"prompt_tokens": entree, "completion_tokens": sortie}})


async def test_llm_trace_et_cache():
    depot = DepotMemoire()
    faits = json.dumps({"faits": [{"champ": "siren", "valeur": "670500412",
                                   "citation": "RCS Rouen 670 500 412"}]})
    c, appels = client(depot, [(200, reponse_groq(faits))])
    llm = ClientLLM(c, depot, modele="m", cle_api="k", url="https://groq.test")
    page = TextePage(url="https://etn.test", hash="h1", texte="RCS Rouen 670 500 412")
    f1 = await llm.extraire(consigne="c", version_prompt="v1", texte=page, evaluation_id=1, etape=0)
    f2 = await llm.extraire(consigne="c", version_prompt="v1", texte=page, evaluation_id=1, etape=0)
    assert f1 == f2 and f1[0].url == "https://etn.test"
    assert len(appels) == 1  # même texte + même prompt + même modèle → pas de nouvel appel
    assert len(depot.traces) == 1 and depot.traces[0]["jetons_entree"] == 100


async def test_llm_json_invalide_un_seul_nouvel_essai():
    depot = DepotMemoire()
    c, appels = client(depot, [(200, reponse_groq("pas du json"))])
    llm = ClientLLM(c, depot, modele="m", cle_api="k", url="https://groq.test")
    page = TextePage(url="u", hash="h", texte="t")
    with pytest.raises(LLMIndisponible):
        await llm.extraire(consigne="c", version_prompt="v", texte=page, evaluation_id=None, etape=4)
    assert len(appels) == 2  # un seul nouvel essai


async def test_llm_400_json_non_produit_un_seul_nouvel_essai():
    depot = DepotMemoire()
    c, appels = client(depot, [(400, '{"error": {"code": "json_validate_failed"}}')])
    llm = ClientLLM(c, depot, modele="m", cle_api="k", url="https://groq.test")
    with pytest.raises(LLMIndisponible):
        await llm.extraire(consigne="c", version_prompt="v", evaluation_id=None, etape=0,
                           texte=TextePage(url="u", hash="h", texte="t"))
    assert len(appels) == 2


async def test_llm_sans_cle():
    depot = DepotMemoire()
    c, _ = client(depot, [(200, "")])
    llm = ClientLLM(c, depot, cle_api="")
    with pytest.raises(LLMIndisponible):
        await llm.extraire(consigne="c", version_prompt="v", evaluation_id=None, etape=0,
                           texte=TextePage(url="u", hash="h", texte="t"))


def test_attente_apres_429_groq():
    c = ClientHTTP(DepotMemoire(), attente_base_s=1, attente_max_s=60)
    rep = httpx.Response(429, headers={"x-ratelimit-reset-tokens": "1m2.5s"})
    assert c._attente(rep, 0) == 63.5
    assert c._attente(httpx.Response(429, headers={"retry-after": "7"}), 0) == 7
    assert c._attente(httpx.Response(429), 0) == 8  # au moins 8 s sans en-tête
    assert c._attente(httpx.Response(503), 2) == 4


# --- Command Code (DeepSeek V4.1 Flash), fournisseur LLM par défaut ---------------------------

def reponse_commandcode(contenu, raisonnement="Je cherche le SIREN…", entree=1000, sortie=200, en_cache=0):
    return json.dumps({
        "model": "deepseek/deepseek-v4.1-flash",
        "choices": [{"message": {"role": "assistant", "content": contenu,
                                 "reasoning_content": raisonnement}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": entree, "completion_tokens": sortie,
                  "prompt_tokens_details": {"cached_tokens": en_cache}}})


FAITS_ETN = json.dumps({"faits": [{"champ": "siren", "valeur": "670500412",
                                   "citation": "RCS Rouen 670 500 412"}]})
PAGE_ETN = TextePage(url="https://etn.test", hash="h1", texte="RCS Rouen 670 500 412")


def llm_commandcode(c, depot, cle="k"):
    return ClientLLM(c, depot, cle_api=cle, fournisseur_llm="commandcode")


async def test_commandcode_succes_raisonnement_ignore_et_cout_reel():
    depot = DepotMemoire()
    # Réponse avec un raisonnement à part ET des balises <think> + ```json dans le contenu.
    contenu = "<think>je réfléchis</think>\n```json\n" + FAITS_ETN + "\n```"
    c, appels = client(depot, [(200, reponse_commandcode(contenu, entree=1000, sortie=200, en_cache=400))])
    llm = llm_commandcode(c, depot)
    assert llm.modele == "deepseek/deepseek-v4.1-flash" and "commandcode.ai" in llm.url
    faits = await llm.extraire(consigne="c", version_prompt="v1", texte=PAGE_ETN, evaluation_id=1, etape=0)
    assert faits[0].valeur == "670500412" and faits[0].url == "https://etn.test"
    assert "reasoning_effort" not in llm._corps("s", "u")  # option propre à Groq
    t = depot.traces[0]
    assert (t["jetons_entree"], t["jetons_sortie"]) == (1000, 200)
    # 600 jetons × 0,15 $ + 400 en cache × 0,003 $ + 200 × 0,60 $ (par million)
    assert t["cout"] == pytest.approx((600 * 0.15 + 400 * 0.003 + 200 * 0.60) / 1e6)
    await llm.extraire(consigne="c", version_prompt="v1", texte=PAGE_ETN, evaluation_id=1, etape=0)
    assert len(appels) == 1  # cache LLM
    assert depot.cache[0].source == "commandcode"


async def test_commandcode_429_attente_puis_nouvel_essai():
    depot = DepotMemoire()
    c, appels = client(depot, [(429, "trop de requêtes", {"retry-after": "0"}),
                               (200, reponse_commandcode(FAITS_ETN))])
    faits = await llm_commandcode(c, depot).extraire(consigne="c", version_prompt="v", texte=PAGE_ETN,
                                                     evaluation_id=None, etape=0)
    assert len(faits) == 1 and len(appels) == 2


async def test_commandcode_json_invalide_un_seul_nouvel_essai():
    depot = DepotMemoire()
    c, appels = client(depot, [(200, reponse_commandcode("Voici les faits : SIREN 670500412"))])
    with pytest.raises(LLMIndisponible):
        await llm_commandcode(c, depot).extraire(consigne="c", version_prompt="v", texte=PAGE_ETN,
                                                 evaluation_id=None, etape=0)
    assert len(appels) == 2 and depot.traces == []


async def test_commandcode_sans_cle():
    depot = DepotMemoire()
    c, appels = client(depot, [(200, "")])
    with pytest.raises(LLMIndisponible, match="COMMANDCODE_API_KEY"):
        await llm_commandcode(c, depot, cle="").extraire(consigne="c", version_prompt="v", texte=PAGE_ETN,
                                                         evaluation_id=None, etape=0)
    assert appels == []


async def test_commandcode_completer_json():
    depot = DepotMemoire()
    c, _ = client(depot, [(200, reponse_commandcode('{"code": "31682530"}'))])
    rep = await llm_commandcode(c, depot).completer_json(consigne="c", message="m", version_prompt="v",
                                                         evaluation_id=None, etape=4)
    assert rep == {"code": "31682530"}
