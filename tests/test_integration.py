"""Intégration : on rejoue des réponses HTTP enregistrées (registres, sites, moteur de recherche,
Groq…) pour 2 fournisseurs, et on doit obtenir les mêmes statuts à chaque fois. Aucun réseau.

- Rexel France (France), parcours complet : lignes de la table sources_cache de l'évaluation
  réelle n° 6 du 01/12/2026 (le cache est l'enregistrement des réponses brutes : registre, site,
  Tavily, Groq…). Une réponse de Groq au JSON invalide n'est jamais mise en cache : au rejeu, Groq
  répond donc 400 aux requêtes absentes, et le nouvel essai (en cache) est utilisé.
- Int Technics (Pologne), scénario « LLM en panne » : réponses enregistrées par
  `outils/evaluer.py --enregistrer` le 01/12/2026, sans aucune réponse de Groq. Sans le KRS lu sur
  le site, le candidat vient d'un annuaire (niveau C) → AMBIGU → pause ; les étapes qui ont besoin
  du LLM donnent INFORMATION INSUFFISANTE, jamais une conclusion négative.
La liste UE et RappelConso (gros fichiers) sont remplacés par de petits extraits.
"""

import gzip
import json
from datetime import date
from pathlib import Path

import pytest

from app.config import reglages
from app.db import DepotMemoire
from app.extraction.llm import ClientLLM
from app.modeles import ActionAcheteur, DemandeEvaluation, ReponseBrute
from app.services import construire_orchestrateur
from app.sources.client_http import ClientHTTP
from app.sources.enregistrement import TransportRejoueur
from app.sources.rappelconso import URL as URL_RAPPELCONSO

ICI = Path(__file__).parent
EXTRAIT_UE = (ICI / "donnees" / "liste_ue_extrait.csv").read_text(encoding="utf-8")
EXTRAIT_RAPPELCONSO = ("numero_fiche;date_publication;libelle;marque_produit;categorie_produit;motif_rappel;"
                       "lien_vers_la_fiche_rappel\n2026-12-0001;2026-12-01;pizza;traiteur leclerc;alimentation;"
                       "dlc;https://rappel.conso.gouv.fr/fiche-rappel/24226/interne\n")


async def evaluer(fichier: str, nom: str, pays: str, monkeypatch, site: str | None = None) -> dict:
    # Le cache de Rexel France vient de Groq (gpt-oss-120b) : on rejoue avec le même fournisseur.
    fournisseur_llm = "groq" if fichier.endswith(".jsonl.gz") else "commandcode"
    monkeypatch.setattr(reglages, "search_api_key", "cle-de-test")
    depot = DepotMemoire()
    maintenant = None
    if fichier.endswith(".jsonl.gz"):  # rejeu depuis le cache (sources_cache)
        lignes = gzip.decompress((ICI / "enregistrements" / fichier).read_bytes()).decode("utf-8").splitlines()
        for ligne in lignes:
            depot.cache.append(ReponseBrute(**json.loads(ligne)))
        fin = max(r.recupere_le for r in depot.cache)
        maintenant = lambda: fin  # noqa: E731 : toutes les réponses restent valides
        transport = TransportRejoueur(reponses={}, supplementaires={
            reglages.sanctions_url: (200, EXTRAIT_UE), URL_RAPPELCONSO: (200, EXTRAIT_RAPPELCONSO),
            reglages.groq_url: (400, '{"error": {"code": "json_validate_failed"}}')})
    else:
        transport = TransportRejoueur(ICI / "enregistrements" / fichier, supplementaires={
            reglages.sanctions_url: (200, EXTRAIT_UE),
            URL_RAPPELCONSO: (200, EXTRAIT_RAPPELCONSO),
        })
    http = ClientHTTP(depot, transport=transport, attente_base_s=0, attente_max_s=0, maintenant=maintenant)
    llm = ClientLLM(http, depot, cle_api="cle-de-test", fournisseur_llm=fournisseur_llm)
    orch, _ = construire_orchestrateur(depot, http, llm)
    orch.aujourdhui = lambda: date(2026, 12, 1)
    orch.cpv.erreur = "non utilisée"
    orch.cpv.pret.set()
    id_ = await depot.evaluation_creer(DemandeEvaluation(nom=nom, pays=pays, site=site))
    await orch.executer(id_)
    ev = await depot.evaluation_lire(id_)
    if ev["etat"] == "pause_identification":  # l'acheteur choisit le premier candidat
        r0 = (await depot.resultats_lire(id_))[0]
        c = r0.details["candidats"][0]
        await depot.action_ajouter(ActionAcheteur(evaluation_id=id_, type="choix_pause", valeur={
            "pause": "identification", "candidat": f"{c['schema_id']}:{c['numero']}"}))
        await orch.executer(id_)
        ev = await depot.evaluation_lire(id_)
    resultats = await depot.resultats_lire(id_)
    return {
        "etat": ev["etat"], "projet": ev["projet"]["libelle"], "entite": ev["entite_retenue"]["cle"],
        "statuts": {n: (r.statut.value, r.regle, len(r.alertes)) for n, r in sorted(resultats.items())},
        "appels_llm_reels": len(depot.traces),
    }


@pytest.mark.parametrize("fichier, nom, pays, site, entite, attendus", [
    ("cache_rexel_france.jsonl.gz", "Rexel France", "FR", "rexel.fr", "fr:siren:309304616",
     {0: "IDENTIFIÉ", 1: "VÉRIFIÉ", 2: "VÉRIFIÉ", 3: "VÉRIFIÉ", 4: "VÉRIFIÉ", 5: "VÉRIFIÉ", 6: "VÉRIFIÉ"}),
    ("int_technics_sans_llm.json.gz", "Int Technics", "PL", None, "pl:krs:0000349516", None),
])
async def test_rejeu_memes_statuts_a_chaque_fois(fichier, nom, pays, site, entite, attendus, monkeypatch):
    premier = await evaluer(fichier, nom, pays, monkeypatch, site)
    second = await evaluer(fichier, nom, pays, monkeypatch, site)
    assert premier == second  # même entrée → même résultat
    assert premier["etat"] == "en_attente_decision"
    assert premier["entite"] == entite
    if attendus:
        assert {n: s[0] for n, s in premier["statuts"].items()} == attendus
    else:  # LLM en panne
        assert premier["statuts"][0][0] == "AMBIGU" and premier["appels_llm_reels"] == 0
        assert all(s[0] != "NON SATISFAIT" for s in premier["statuts"].values())
