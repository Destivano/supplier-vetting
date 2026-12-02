"""Intégration : on rejoue des réponses HTTP enregistrées (registres, sites, moteur de recherche,
LLM…) et on doit obtenir les statuts attendus, et les mêmes à chaque fois. Aucun réseau.

Parcours complets, enregistrés le 02/12/2026 avec `outils/evaluer.py --enregistrer` et le LLM
Command Code (deepseek/deepseek-v4.1-flash), réenregistrés le même jour après la consigne « e6-v2 »
(Safety Gate lu par le LLM ; champs marque et fabricant). Statuts vérifiés à la main avant d'être écrits ici :
- Etngroup (France) : niveau B (nom légal + code postal du site = registre) → IDENTIFIÉ ; site
  « distributeur » + code 46.69A → VÉRIFIÉ ; aucun événement → « Favorable ».
- Int Technics (Pologne) : le site affiche le KRS 0000349516 → niveau A ; finances
  INFORMATION INSUFFISANTE (comptes polonais sans accès automatique gratuit) → « Favorable avec réserves ».
- Rexel France (France, site rexel.fr) : niveau A ; amende de l'Autorité de la concurrence
  (30/10/2024) visant le groupe Rexel → « rattaché au groupe » (R6.7) : 5 articles sur cette même
  amende (rexel.com, autoritedelaconcurrence.fr, tedmag, distributionlawcenter, Yahoo), 5 alertes À EXAMINER.
Scénario « LLM en panne » : Int Technics enregistré le 01/12/2026 sans aucune réponse du LLM.
Sans le KRS lu sur le site, le candidat vient d'un annuaire (niveau C) → AMBIGU → pause ; les
étapes qui ont besoin du LLM donnent INFORMATION INSUFFISANTE, jamais une conclusion négative.
La liste UE et RappelConso (gros fichiers) sont remplacés par de petits extraits.
"""

from datetime import date
from pathlib import Path

import pytest

from app.config import reglages
from app.db import DepotMemoire
from app.extraction.llm import ClientLLM
from app.modeles import ActionAcheteur, DemandeEvaluation
from app.services import construire_orchestrateur
from app.sources.client_http import ClientHTTP
from app.sources.enregistrement import TransportRejoueur
from app.sources.rappelconso import URL as URL_RAPPELCONSO

ICI = Path(__file__).parent
EXTRAIT_UE = (ICI / "donnees" / "liste_ue_extrait.csv").read_text(encoding="utf-8")
EXTRAIT_RAPPELCONSO = ("numero_fiche;date_publication;libelle;marque_produit;categorie_produit;motif_rappel;"
                       "lien_vers_la_fiche_rappel\n2026-12-0001;2026-12-01;pizza;traiteur leclerc;alimentation;"
                       "dlc;https://rappel.conso.gouv.fr/fiche-rappel/24226/interne\n")


async def evaluer(fichier: str, nom: str, pays: str, monkeypatch, site: str | None = None,
                  jour: date = date(2026, 12, 2)) -> dict:
    monkeypatch.setattr(reglages, "search_api_key", "cle-de-test")
    depot = DepotMemoire()
    transport = TransportRejoueur(ICI / "enregistrements" / fichier, supplementaires={
        reglages.sanctions_url: (200, EXTRAIT_UE),
        URL_RAPPELCONSO: (200, EXTRAIT_RAPPELCONSO),
    })
    http = ClientHTTP(depot, transport=transport, attente_base_s=0, attente_max_s=0)
    llm = ClientLLM(http, depot, cle_api="cle-de-test", fournisseur_llm="commandcode")
    orch, _ = construire_orchestrateur(depot, http, llm)
    orch.aujourdhui = lambda: jour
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
        "alertes": [a.message for r in resultats.values() for a in r.alertes],
        "appels_llm_reels": len(depot.traces),
        "inconnues": sorted({c.split(" ")[1] for c in transport.inconnues}),
    }


V = "VÉRIFIÉ"


@pytest.mark.parametrize("fichier, nom, pays, site, entite, projet, attendus", [
    ("etngroup.json.gz", "Etngroup", "FR", None, "fr:siren:670500412", "Favorable",
     {0: ("IDENTIFIÉ", "R0.1", 0), 1: (V, "R1.1", 0), 2: (V, "R2.1", 0), 3: (V, "R3.0", 0),
      4: (V, "R4.5", 0), 5: (V, "R5.0", 0), 6: (V, "R6.0", 0)}),
    ("int_technics.json.gz", "Int Technics", "PL", None, "pl:krs:0000349516", "Favorable avec réserves",
     {0: ("IDENTIFIÉ", "R0.1", 0), 1: (V, "R1.1", 0), 2: (V, "R2.1", 0), 3: (V, "R3.0", 0),
      4: (V, "R4.4", 0), 5: ("INFORMATION INSUFFISANTE", "R5.0", 0), 6: (V, "R6.0", 0)}),
    ("rexel_france.json.gz", "Rexel France", "FR", "rexel.fr", "fr:siren:309304616", "Favorable avec réserves",
     {0: ("IDENTIFIÉ", "R0.1", 0), 1: (V, "R1.1", 0), 2: (V, "R2.1", 0), 3: (V, "R3.0", 0),
      4: (V, "R4.4", 0), 5: (V, "R5.0", 0), 6: (V, "R6.7", 5)}),
])
async def test_parcours_complets_statuts_attendus(fichier, nom, pays, site, entite, projet, attendus, monkeypatch):
    premier = await evaluer(fichier, nom, pays, monkeypatch, site)
    second = await evaluer(fichier, nom, pays, monkeypatch, site)
    assert premier == second  # même entrée → même résultat
    # Toutes les requêtes étaient enregistrées, sauf une panne réelle pendant l'enregistrement :
    # le RDAP polonais n'a pas répondu (une erreur réseau n'est pas enregistrée ; au rejeu, même panne).
    assert set(premier["inconnues"]) <= {"https://rdap.dns.pl/domain/int-technics.pl"}
    assert premier["etat"] == "en_attente_decision"
    assert premier["entite"] == entite
    assert premier["statuts"] == attendus
    assert premier["projet"] == projet
    if nom == "Rexel France":  # l'amende du groupe Rexel est rattachée au groupe
        assert all("événement visant le groupe (société mère)" in a for a in premier["alertes"])


async def test_llm_en_panne_jamais_de_conclusion_negative(monkeypatch):
    premier = await evaluer("int_technics_sans_llm.json.gz", "Int Technics", "PL", monkeypatch,
                            jour=date(2026, 12, 1))
    second = await evaluer("int_technics_sans_llm.json.gz", "Int Technics", "PL", monkeypatch,
                           jour=date(2026, 12, 1))
    assert premier == second
    assert premier["etat"] == "en_attente_decision" and premier["entite"] == "pl:krs:0000349516"
    assert premier["statuts"][0][0] == "AMBIGU" and premier["appels_llm_reels"] == 0
    assert all(s[0] != "NON SATISFAIT" for s in premier["statuts"].values())
