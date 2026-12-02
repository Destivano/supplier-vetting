"""Lance une évaluation complète en ligne de commande, sans base de données (dépôt en mémoire).

Usages :
  python outils/evaluer.py "Etngroup" FR
  python outils/evaluer.py "Rexel" FR --produit "variateur de vitesse" --montant 200000
  python outils/evaluer.py "Convertwell" FI --enregistrer tests/enregistrements/convertwell.json

Les pauses reçoivent une réponse automatique (le candidat donné par --choix, sinon le premier ;
continuer ; « pas la même personne ») : c'est un outil de mesure et d'enregistrement, pas l'application.
Les clés sont lues dans .env.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "backend"))

import os  # noqa: E402

os.chdir(RACINE)  # pour lire .env

from app.db import DepotMemoire  # noqa: E402
from app.extraction.llm import ClientLLM  # noqa: E402
from app.modeles import ActionAcheteur, DemandeEvaluation  # noqa: E402
from app.services import construire_orchestrateur  # noqa: E402
from app.sources.client_http import ClientHTTP  # noqa: E402


async def repondre_pause(depot, ev, resultats, choix: str | None = None) -> bool:
    pause = ev.get("pause") or {}
    t = pause.get("type")
    if t == "identification":
        cands = resultats[0].details.get("candidats", [])
        retenu = next((c for c in cands if choix and c["numero"] == choix), cands[0] if cands else None)
        valeur = {"pause": t, "candidat": f"{retenu['schema_id']}:{retenu['numero']}" if retenu else "aucun"}
    elif t == "existence":
        valeur = {"pause": t, "continuer": True}
    elif t == "sanctions":
        valeur = {"pause": t, "reponses": {c["id"]: "pas_meme" for c in resultats[2].details.get("correspondances", [])},
                  "acheteur_id": "outil"}
    else:
        return False
    print(f"  [pause {t}] réponse automatique : {valeur}")
    await depot.action_ajouter(ActionAcheteur(evaluation_id=ev["id"], type="choix_pause",
                                              valeur=valeur, acheteur_id="outil"))
    return True


CACHE_CPV = RACINE / "outils" / ".cache_cpv.json"


async def preparer_cpv(orch, depot, utile: bool) -> None:
    """Vecteurs CPV gardés dans un fichier local (sinon 1 à 2 minutes de calcul à chaque lancement)."""
    if not utile:
        orch.cpv.erreur = "non chargée (pas de produit demandé)"
        orch.cpv.pret.set()
        return
    if CACHE_CPV.exists():
        await depot.cpv_inserer([tuple(x) for x in json.loads(CACHE_CPV.read_text(encoding="utf-8"))])
    await orch.cpv.charger()
    if not CACHE_CPV.exists() and depot.cpv:
        CACHE_CPV.write_text(json.dumps([(c, l, [round(float(x), 5) for x in v]) for c, l, v in depot.cpv]),
                             encoding="utf-8")


async def evaluer(args) -> dict:
    depot = DepotMemoire()
    transport = None
    if args.enregistrer:
        from app.sources.enregistrement import TransportEnregistreur
        transport = TransportEnregistreur(args.enregistrer, ignorer=("webgate.ec.europa.eu", "data.economie.gouv.fr"))
    http = ClientHTTP(depot, transport=transport)
    llm = ClientLLM(http, depot)
    orch, _ = construire_orchestrateur(depot, http, llm)
    await preparer_cpv(orch, depot, bool(args.produit))
    demande = DemandeEvaluation(nom=args.nom, pays=args.pays, site=args.site, produit=args.produit,
                                montant=args.montant)
    id_ = await depot.evaluation_creer(demande)
    debut = time.monotonic()
    for _ in range(4):
        await orch.executer(id_)
        ev = await depot.evaluation_lire(id_)
        if not ev.get("pause"):
            break
        if not await repondre_pause(depot, ev, await depot.resultats_lire(id_), getattr(args, "choix", None)):
            break
    duree = time.monotonic() - debut
    ev = await depot.evaluation_lire(id_)
    resultats = await depot.resultats_lire(id_)
    traces = await depot.traces_lire(id_)
    resume = {
        "fournisseur": args.nom, "pays": args.pays, "etat": ev["etat"],
        "projet": (ev.get("projet") or {}).get("libelle"),
        "statuts": {n: r.statut.value + (" + À EXAMINER" if r.alertes else "") for n, r in sorted(resultats.items())},
        "regles": {n: r.regle for n, r in sorted(resultats.items())},
        "entite": (ev.get("entite_retenue") or {}).get("cle"),
        "site": (ev.get("entite_retenue") or {}).get("site"),
        "duree_s": round(duree, 1),
        "duree_etapes_ms": {n: r.duree_ms for n, r in sorted(resultats.items())},
        "appels_llm": len(traces),
        "jetons_entree": sum(t["jetons_entree"] for t in traces),
        "jetons_sortie": sum(t["jetons_sortie"] for t in traces),
        "cout_estime_usd": round(sum(t["cout"] for t in traces), 5),
        "citations_rejetees": sum(r.details.get("nb_citations_rejetees", 0) for r in resultats.values()),
        "faits_extraits": sum(r.details.get("nb_faits_extraits", 0) for r in resultats.values()),
        "phrases": (ev.get("projet") or {}).get("phrases", []),
    }
    if args.details:
        resume["resultats"] = {n: r.model_dump(mode="json", exclude={"faits", "sources"})
                               for n, r in sorted(resultats.items())}
    await http.fermer()
    return resume


def main():
    if hasattr(sys.stdout, "reconfigure"):  # console Windows : noms polonais (Ł, ą…)
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("nom")
    p.add_argument("pays")
    p.add_argument("--site")
    p.add_argument("--produit")
    p.add_argument("--montant", type=float)
    p.add_argument("--enregistrer")
    p.add_argument("--choix", help="numéro du candidat à choisir si l'étape 0 est AMBIGU (ex. 309304616)")
    p.add_argument("--details", action="store_true")
    p.add_argument("--sortie")
    args = p.parse_args()
    resume = asyncio.run(evaluer(args))
    texte = json.dumps(resume, ensure_ascii=False, indent=2, default=str)
    if args.sortie:
        Path(args.sortie).write_text(texte, encoding="utf-8")
    print(texte)


if __name__ == "__main__":
    main()
