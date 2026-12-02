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

import json
from datetime import date
from pathlib import Path

import pytest

from app.config import reglages
from app.db import DepotMemoire
from app.extraction.llm import ClientLLM
from app.extraction.texte import texte_principal
from app.preuves import trouver_position, valeur_chemin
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


async def parcours(fichier: str, nom: str, pays: str, monkeypatch, site: str | None = None,
                   jour: date = date(2026, 12, 2)):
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
    return ev, depot, resultats, transport


async def evaluer(fichier: str, nom: str, pays: str, monkeypatch, site: str | None = None,
                  jour: date = date(2026, 12, 2)) -> dict:
    ev, depot, resultats, transport = await parcours(fichier, nom, pays, monkeypatch, site, jour)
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


def _verifier_preuve(p: dict, rep) -> None:
    """La preuve renvoie à une copie enregistrée, et son chemin existe dans cette copie."""
    assert rep is not None, p
    if p.get("champ_json") and "=" in p["champ_json"]:  # CSV : « colonne=valeur »
        assert p["champ_json"].split("=", 1)[1] in rep.contenu, p
    elif p.get("champ_json"):
        v = valeur_chemin(json.loads(rep.contenu), p["champ_json"])
        if p.get("citation"):  # texte d'un article dans la réponse du moteur de recherche
            assert trouver_position(p["citation"], v), p
        elif p.get("valeur") is not None:
            assert str(v) == p["valeur"], p
    elif p.get("citation"):
        texte = "\n".join(x for x in (rep.texte_nettoye, texte_principal(rep.contenu), rep.contenu) if x)
        assert trouver_position(p["citation"], texte), p


@pytest.mark.parametrize("fichier, nom, pays, site", [
    ("etngroup.json.gz", "Etngroup", "FR", None),
    ("int_technics.json.gz", "Int Technics", "PL", None),
    ("rexel_france.json.gz", "Rexel France", "FR", "rexel.fr"),
])
async def test_chaque_ligne_a_une_preuve(fichier, nom, pays, site, monkeypatch):
    _, depot, resultats, _ = await parcours(fichier, nom, pays, monkeypatch, site)
    vues = 0
    for n, r in resultats.items():
        lignes = r.details.get("indicateurs", [])
        assert lignes or n == 2 and not r.details.get("correspondances"), f"étape {n} sans lignes"
        for i in lignes:
            if i.get("statut"):  # chaque ligne qui a un statut a une preuve (ou renvoie à ses valeurs)
                assert i.get("preuves"), (n, i["nom"])
            for p in i.get("preuves", []):
                if p.get("source_cache_id"):
                    _verifier_preuve(p, await depot.cache_par_id(p["source_cache_id"]))
                    vues += 1
                else:
                    assert p.get("ouvrir"), (n, i["nom"], p)  # sans copie : au moins la page publique
        for a in r.alertes:
            assert a.preuves, (n, a.message)
            for p in a.preuves:
                _verifier_preuve(p.model_dump(mode="json"), await depot.cache_par_id(p.source_cache_id))
        for f in r.faits:
            assert f.preuve and f.preuve.ouvrir.startswith(f.url.split("#")[0])
        for c in r.details.get("candidats", []):
            assert c["preuves"], c["numero"]
    # Les lignes clés de l'énoncé : identifiant du site, TVA, date du domaine, entité du registre.
    noms = {i["nom"]: i for r in resultats.values() for i in r.details.get("indicateurs", [])}
    assert noms["Entité retenue (registre)"]["preuves"][0]["champ_json"]
    if "TVA (VIES)" in noms:  # VIES était en panne pendant ces enregistrements : voir test_etape3_preuves
        tva = noms["TVA (VIES)"]["preuves"][0]
        assert tva["champ_json"] in ("valid", "isValid") and tva["valeur"] == "True"
        assert tva["ouvrir"] == "https://ec.europa.eu/taxation_customs/vies/#/vat-validation"
    if pays == "FR":
        assert noms["Date de création du domaine"]["preuves"][0]["champ_json"].endswith(".eventDate")
    assert vues > 10
