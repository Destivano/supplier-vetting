"""Lance les fournisseurs de démonstration (DESIGN.md § 10) et garde les résumés dans
outils/resultats/demo.json (statuts, règles, temps, jetons, citations rejetées).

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
    {"nom": "Rexel", "pays": "FR"},
    {"nom": "ABB", "pays": "FR", "produit": "variateur de vitesse 15 kW", "montant": 200000},
    {"nom": "Etngroup", "pays": "FR", "produit": "variateur de vitesse", "montant": 200000},
    {"nom": "Int Technics", "pays": "PL", "montant": 200000},
    {"nom": "Convertwell", "pays": "FI", "montant": 200000},
    {"nom": "Moore Automation Limited", "pays": "CN"},
]


async def main():
    sortie = RACINE / "outils" / "resultats" / "demo.json"
    sortie.parent.mkdir(exist_ok=True)
    resultats = []
    for d in DEMO:
        args = argparse.Namespace(nom=d["nom"], pays=d["pays"], site=None, produit=d.get("produit"),
                                  montant=d.get("montant"), enregistrer=None, details=True)
        r = await evaluer(args)
        resultats.append({"demande": d, **r})
        print(json.dumps({k: r[k] for k in ("fournisseur", "statuts", "projet", "duree_s", "appels_llm")},
                         ensure_ascii=False), flush=True)
        sortie.write_text(json.dumps(resultats, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        await asyncio.sleep(60)  # laisse la limite par minute de Groq se vider


if __name__ == "__main__":
    asyncio.run(main())
