<div align="center">

# 🏭 Évaluation de fournisseurs industriels

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-Vite-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-AGPL--3.0-A42E2B?style=for-the-badge)

Application web full-stack qui évalue un fournisseur industriel à partir de son **nom** et de son
**pays**, avec des données publiques (registres, listes officielles, site du fournisseur, presse),
une recherche web et un LLM. L'acheteur reçoit un **projet de décision expliqué** et décide lui-même.

</div>

---

|   |   |
|---|---|
| 🧠 **L'IA extrait, la règle décide** | le LLM ne fait que recopier des faits `{champ, valeur, citation, url}`, contrôlés mot pour mot par un vérificateur. Tous les statuts et le projet de décision viennent de règles codées et testées. |
| 🚫 **Aucun refus automatique** | Favorable / Favorable avec réserves / À approfondir / Arrêté. |
| 🔎 **Chaque conclusion garde sa preuve** | URL, date de récupération, citation exacte, règle, contenu enregistré. |

📚 **Documents** : [NOTE.md](NOTE.md) (note de synthèse : périmètre, critères, architecture, compromis) ·
[DESIGN.md](DESIGN.md) (conception et décisions) · [RAPPORT.md](RAPPORT.md) (résultats, tests,
limites) · [JOURNAL.md](JOURNAL.md) (une ligne par commit)

---

## 🚀 Lancer l'application

> [!IMPORTANT]
> **Prérequis** : Docker Desktop (avec Docker Compose), une connexion internet, et deux clés :
> - 🤖 Command Code (LLM `deepseek/deepseek-v4.1-flash`, payant) : <https://commandcode.ai>
>   — ou, à la place, Groq (LLM `openai/gpt-oss-120b`, gratuit mais limité) : <https://console.groq.com/keys>
> - 🌐 Tavily (recherche web, offre gratuite) : <https://app.tavily.com>

```bash
cp .env.example .env        # puis remplir COMMANDCODE_API_KEY (ou GROQ_API_KEY) et SEARCH_API_KEY
docker compose up -d --build
```

Puis ouvrir 👉 **<http://localhost:8080>**

| | Service | Adresse |
|---|---|---|
| 🖥️ | Interface (React + Vite, servie par nginx) | <http://localhost:8080> |
| ⚡ | API (FastAPI) — documentation interactive : <http://localhost:8000/docs> | <http://localhost:8000> |
| 🐘 | PostgreSQL 16 + pgvector | dans le conteneur `db` (volume `donnees_pg`) |

> [!NOTE]
> Au **premier démarrage**, l'API calcule une seule fois les vecteurs des 9 454 libellés CPV
> (1 à 2 minutes, en tâche de fond) et télécharge la liste UE des sanctions. Les évaluations peuvent
> commencer tout de suite ; la recherche du produit (étape 4) attend que les vecteurs soient prêts.
> État : `GET http://localhost:8000/sante` (`cpv_pret: true`).

## 🛑 Arrêter

```bash
docker compose stop          # arrête, garde les données
docker compose down          # supprime les conteneurs, garde les données (volume)
docker compose down -v       # supprime aussi la base de données (historique, cache)
```

## ⚙️ Configurer

Toute la configuration est dans `.env` (jamais commité ; modèle : [.env.example](.env.example)).

<details>
<summary><b>📋 Toutes les variables</b></summary>

<br>

| Variable | Rôle | Défaut |
|---|---|---|
| `LLM_FOURNISSEUR` | fournisseur du LLM : `commandcode` ou `groq` | `commandcode` |
| `COMMANDCODE_API_KEY` | clé Command Code | — (obligatoire pour les étapes avec LLM si `commandcode`) |
| `COMMANDCODE_MODELE` | modèle Command Code | `deepseek/deepseek-v4.1-flash` |
| `GROQ_API_KEY` | clé Groq (second fournisseur) | — |
| `GROQ_MODELE` | modèle Groq | `openai/gpt-oss-120b` |
| `SEARCH_PROVIDER` / `SEARCH_API_KEY` | moteur de recherche web | `tavily` / — |
| `LLM_MAX_CARACTERES` | taille maximale d'un texte envoyé au LLM | `5000` |
| `DELAI_ETAPE_S` | délai maximal d'une étape 3 à 6 (au-delà : INFORMATION INSUFFISANTE) | `600` |
| `CHARGER_CPV` | calculer les vecteurs CPV au démarrage (`false` : pas de recherche de produit) | `true` |

</details>

> [!TIP]
> Sans clé, l'application démarre quand même : les sources concernées sont signalées
> « indisponibles » et les étapes donnent INFORMATION INSUFFISANTE.

Les durées de cache, les limites de débit et les seuils des règles sont dans le code
(`backend/app/sources/client_http.py`, `backend/app/regles/`) ; ils sont décrits dans DESIGN.md.

## 🧭 Utiliser

1. 📝 **Nouvelle évaluation** : nom + pays (« Inconnu » possible) ; facultatifs : site, type de produit, montant.
2. 📡 **Suivi** : la frise des étapes 0 à 6 se met à jour toutes les 2 secondes.
3. ⏸️ **Pauses** (3 cas seulement) : plusieurs entreprises possibles (choisir), procédure collective
   (continuer ou non), correspondance avec la liste UE des sanctions (« même personne ? »).
4. 📊 **Synthèse** : projet de décision, statut de chaque étape avec sa règle et ses preuves.
   « J'ai examiné » sur chaque point à examiner, puis **Valider / Refuser / Modifier**.
5. 🔗 **Vérifier chaque ligne** : la colonne **Source** de chaque tableau (et de chaque point à
   examiner, candidat, correspondance, événement) a deux liens :
   - **Ouvrir ↗** : la page d'origine, surlignée à la phrase exacte (ex. « SIRET : 197 500 036
     00029 » sur les mentions légales d'ENSTA Paris), ou la page officielle quand la source est une API
     (formulaire VIES pour refaire la vérification, fiche YTJ, annonce du BODACC…) ;
   - **Copie du jj/mm/aaaa** : la copie enregistrée par l'outil, surlignée au bon endroit (la ligne
     `"isValid": true` de la réponse VIES, la phrase de l'article, la ligne de la liste UE). C'est
     elle qui fait foi : la page en ligne peut avoir changé.
6. 🗂️ **Sources** : toutes les sources, dates, citations exactes et contenus enregistrés.
7. ✏️ **Corriger la demande** (ou « Proposer une correction » par l'assistant IA) : nouvelle évaluation
   reliée à l'ancienne. **Historique** : toutes les évaluations, regroupées par correction.

> [!NOTE]
> ⏱️ Durée typique d'une évaluation complète : environ 1 min 30 (34 à 130 s), pour 0,005 à 0,016 $ avec
> Command Code (DeepSeek V4.1 Flash). Une deuxième évaluation du même fournisseur est bien plus rapide
> grâce au cache. Si vous utilisez Groq gratuit à la place (`LLM_FOURNISSEUR=groq`), la limite est de
> 8 000 jetons par minute et 200 000 par jour (environ 10 évaluations par jour).

## 🛠️ Développer et tester

```bash
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt pytest pytest-asyncio   # Windows
# source .venv/bin/activate && pip install -r backend/requirements.txt pytest pytest-asyncio
python -m pytest -q          # tests unitaires + intégration (rejeu de réponses enregistrées, sans réseau)
```

Les tests marqués `postgres` (vraie base) et `smoke` (application lancée) sont **ignorés** si la
base ou l'API ne répondent pas. Ils sont lancés par le **smoke test** de bout en bout :

```powershell
powershell -ExecutionPolicy Bypass -File outils\smoke.ps1
```

<details>
<summary><b>🧪 Ce que fait le smoke test</b></summary>

<br>

Ce script fait 4 choses, et s'arrête au premier échec (code de sortie 1) :
1. `docker compose up -d --build` (reconstruit et lance l'application) ;
2. attend que `GET http://localhost:8000/sante` réponde 200 : l'API répond **et** la base aussi ;
3. `pytest -m "smoke or postgres"` : `/sante`, puis la vraie base PostgreSQL. Ces tests utilisent
   une base à part, `supplier_test`, sur le port `127.0.0.1:5433` : la base de l'application
   n'est jamais modifiée ;
4. `npm run build` dans `frontend/` (fait `npm ci` avant, si `node_modules` manque).

</details>

<details>
<summary><b>💻 Lancer une évaluation en ligne de commande</b></summary>

<br>

Lancer une évaluation en ligne de commande, sans base de données (lit `.env`) :

```bash
python outils/evaluer.py "Etngroup" FR --produit "variateur de vitesse" --montant 200000 --details
python outils/evaluer.py "Int Technics" PL --enregistrer tests/enregistrements/int_technics.json.gz
```

</details>

Interface en mode développement : `cd frontend && npm install && npm run dev` (l'API doit tourner sur le port 8000).

## 🗺️ Organisation du code

```
backend/app/
  main.py                 routes FastAPI
  orchestrateur.py        machine d'états, pauses, reprise
  controle_entree.py      ARRÊT / PAUSE / CONTINUER (fonction pure)
  lanceur.py              étapes 3, 4 et 6 en parallèle, puis 5
  etapes/                 étapes 0 à 6 (une fonction async par étape) + registres par pays
  regles/                 règles des étapes (fonctions pures, testées)
  sources/                client HTTP + cache, registres, BODACC, liste UE, VIES, RDAP, GLEIF, Tavily…
  extraction/             texte (trafilatura), LLM (Command Code ou Groq), vérificateur de citation, normaliseur, CPV
  synthese.py, projet_decision.py, assistant.py
  schema.sql, db.py       tables PostgreSQL (et dépôt en mémoire pour les tests)
frontend/                 React + Vite
tests/                    pytest (règles, cache, orchestrateur, intégration par rejeu)
outils/evaluer.py         évaluation en ligne de commande, enregistrement des réponses HTTP
```

## 📜 Licence

AGPL-3.0 (voir [LICENSE](LICENSE)).
