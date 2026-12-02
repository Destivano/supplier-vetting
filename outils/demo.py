"""Lance les fournisseurs de démonstration (DESIGN.md § 10) et garde les résumés dans
outils/resultats/demo.json (statuts, règles, temps, jetons, coût, citations rejetées).

Cas AMBIGU : le choix de l'acheteur est simulé (« choix » = numéro du candidat retenu).
Résultats précédents (Groq gpt-oss-120b, 01/12/2026) : outils/resultats/demo_groq.json.

Usage : python outils/demo.py
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "outils"))

from evaluer import evaluer  # noqa: E402

DEMO = [
    {"nom": "Rexel", "pays": "FR", "choix": "309304616"},  # l'acheteur choisit Rexel France
    {"nom": "ABB", "pays": "FR", "produit": "variateur de vitesse 15 kW", "montant": 200000,
     "choix": "335146312"},  # ABB France
    {"nom": "Etngroup", "pays": "FR", "produit": "variateur de vitesse", "montant": 200000},
    {"nom": "Int Technics", "pays": "PL", "montant": 200000},
    {"nom": "Convertwell", "pays": "FI", "montant": 200000, "choix": "2719467-7"},
    {"nom": "Moore Automation Limited", "pays": "CN"},
]


async def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sortie = RACINE / "outils" / "resultats" / "demo.json"
    sortie.parent.mkdir(exist_ok=True)
    resultats = []
    for d in DEMO:
        args = argparse.Namespace(nom=d["nom"], pays=d["pays"], site=None, produit=d.get("produit"),
                                  montant=d.get("montant"), enregistrer=None, details=True, choix=d.get("choix"))
        r = await evaluer(args)
        resultats.append({"demande": d, **r})
        print(json.dumps({k: r[k] for k in ("fournisseur", "statuts", "projet", "duree_s", "appels_llm")},
                         ensure_ascii=False), flush=True)
        sortie.write_text(json.dumps(resultats, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(main())
