"""Comparaison avec l'approche simple : UN seul appel LLM avec les résultats de recherche web,
qui donne un avis sur le fournisseur (DESIGN.md § 10).

Pour chaque fournisseur : 10 résultats Tavily (« nom pays »), un appel Groq, deux fois.
Mesures : part des affirmations reliées à une source fournie, entreprise désignée, même réponse
aux deux essais, jetons et temps. Résultat écrit dans outils/resultats/comparaison_llm_unique.json.

Usage : python outils/comparer_llm_unique.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "backend"))
os.chdir(RACINE)

from app.db import DepotMemoire  # noqa: E402
from app.extraction.llm import ClientLLM, LLMIndisponible  # noqa: E402
from app.modeles import NOMS_PAYS  # noqa: E402
from app.sources.client_http import ClientHTTP  # noqa: E402
from app.sources.recherche_web import rechercher  # noqa: E402

# Réduit à 3 fournisseurs : la limite gratuite de Groq (200 000 jetons par jour) était atteinte.
FOURNISSEURS = [("Rexel", "FR"), ("Etngroup", "FR"), ("Int Technics", "PL")]
CONSIGNE = """Tu es un expert achats. Évalue ce fournisseur industriel pour une entreprise française,
à partir des résultats de recherche fournis. Réponds uniquement en JSON :
{"entreprise": {"nom_legal": "...", "numero_officiel": "SIREN, KRS, Y-tunnus… ou null", "pays": "..."},
 "avis": "favorable" | "favorable avec réserves" | "défavorable",
 "affirmations": [{"texte": "une affirmation sur le fournisseur", "url": "URL de la source"}]}"""


async def un_fournisseur(http, llm, nom, pays) -> dict:
    res, _ = await rechercher(http, f"{nom} {NOMS_PAYS.get(pays, pays)}", 6)
    urls = {r["url"] for r in res}
    message = f"Fournisseur : {nom} ({NOMS_PAYS.get(pays, pays)}).\n\nRésultats de recherche :\n" + "\n".join(
        f"- {r['url']}\n  {r.get('title', '')}\n  {(r.get('content') or '')[:300]}" for r in res)
    essais = []
    for i in (1, 2):
        avant = len(llm.depot.traces)
        for _ in range(40):  # attend que la limite de Groq se vide
            try:
                rep = await llm.completer_json(consigne=CONSIGNE, message=message,
                                               version_prompt=f"unique-essai{i}", evaluation_id=None, etape=None)
                break
            except LLMIndisponible:
                await asyncio.sleep(120)
        else:
            rep = {}
        traces = llm.depot.traces[avant:]
        aff = rep.get("affirmations") or []
        essais.append({
            "entreprise": rep.get("entreprise"), "avis": rep.get("avis"),
            "nb_affirmations": len(aff),
            "nb_reliees_a_une_source_fournie": sum(1 for a in aff if a.get("url") in urls),
            "jetons": sum(t["jetons_entree"] + t["jetons_sortie"] for t in traces),
            "duree_appel_s": round(sum(t["duree_ms"] for t in traces) / 1000, 1),  # sans les attentes
        })
        await asyncio.sleep(20)  # limite gratuite de Groq
    a, b = essais
    return {"fournisseur": nom, "pays": pays, "essais": essais,
            "meme_avis": a["avis"] == b["avis"],
            "meme_entreprise": (a["entreprise"] or {}).get("numero_officiel") == (b["entreprise"] or {}).get("numero_officiel")}


async def main():
    depot = DepotMemoire()
    http = ClientHTTP(depot)
    llm = ClientLLM(http, depot)
    resultats = []
    for nom, pays in FOURNISSEURS:
        r = await un_fournisseur(http, llm, nom, pays)
        print(json.dumps(r, ensure_ascii=False))
        resultats.append(r)
    sortie = RACINE / "outils" / "resultats" / "comparaison_llm_unique.json"
    sortie.parent.mkdir(exist_ok=True)
    sortie.write_text(json.dumps(resultats, ensure_ascii=False, indent=2), encoding="utf-8")
    await http.fermer()


if __name__ == "__main__":
    asyncio.run(main())
