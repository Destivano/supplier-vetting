# Journal de construction

Une ligne par commit (date, phase, contenu).

| Date | Phase | Commit |
|---|---|---|
| 01/12/2026 | 1 | Socle : Docker Compose (PostgreSQL + pgvector, API, interface), tables, client HTTP + cache, client LLM Groq + traces_llm, squelette React |
| 01/12/2026 | 2 | Étape 0 (France) : recherche web, site, LLM + vérificateur, stdnum, résolution A–D, règles, contrôle d'entrée, orchestrateur, pause AMBIGU |
| 01/12/2026 | 3 | Étapes 1 et 2 : BODACC, liste consolidée UE (téléchargée une fois par jour), comparateur rapidfuzz, pause sanctions, tests à réponse connue |
| 01/12/2026 | 4 | Parcours complet : écrans Suivi, Synthèse, Sources, Historique, contenu enregistré ; « J'ai examiné », décision Valider / Refuser / Modifier ; tests synthèse, projet et orchestrateur |
| 01/12/2026 | 5 | Étapes 3, 4, 6 et 5 : RDAP, VIES, pages du site, LLM (type, produits, chiffres), recherche CPV (embeddings + pgvector), RappelConso, Safety Gate, presse ; lanceur parallèle |
| 01/12/2026 | 6 | Pays étrangers : KRS + liste blanche TVA (Pologne), PRH + comptes iXBRL (Finlande) ; attente selon les en-têtes de Groq après un 429 |
| 01/12/2026 | 7 | Corriger la demande (évaluation reliée par parent_id) et assistant IA (proposition vérifiée mot pour mot) ; correction du cas CEDEX à l'étape 3 |
| 01/12/2026 | 8 | Tests d'intégration par rejeu (Rexel France depuis le cache, Int Technics sans LLM), 400 de Groq traité comme JSON invalide, enregistrement de toutes les réponses, README, outils de démo et de comparaison |
| 01/12/2026 | 8 | Résultats réels des 6 fournisseurs de démonstration (outils/resultats/demo.json), annuaires ajoutés |
| 01/12/2026 | 8 | RAPPORT.md (résultats, tests, erreurs observées, comparaison avec un seul appel LLM, temps et jetons, suite) |
| 02/12/2026 | B0 | Nouveau LLM : Command Code (deepseek/deepseek-v4.1-flash) par défaut, Groq en second fournisseur (LLM_FOURNISSEUR) ; raisonnement ignoré, coût réel au prix public ; tests MockTransport |
| 02/12/2026 | B1 | Recherche CPV corrigée : 10 codes les plus proches, un appel LLM groupé choisit, la règle vérifie que le code est dans la liste (« variateur de vitesse » ne donne plus « Limiteurs de vitesse ») |
| 02/12/2026 | B1 | Fins de ligne : .gitattributes (LF partout), fichiers renormalisés (aucun changement de contenu) |
| 02/12/2026 | B2 | Étape 6 : nouveau cas « rattaché au groupe » (société mère GLEIF ou nom sans « France ») → alerte À EXAMINER, jamais NON SATISFAIT ; filtre avant LLM élargi au nom du groupe ; dessin mis à jour |
| 02/12/2026 | B3a | tests/test_api.py : routes FastAPI (créer, lire, examen obligatoire avant Valider, statut inchangé, Arrêté, Modifier, pauses AMBIGU, demande corrigée) |
| 02/12/2026 | B3b | tests/test_base_postgres.py (marqueur postgres, base supplier_test) : schéma appliqué deux fois, actions_acheteur ajout seulement, sources_cache, cpv_plus_proche ; port 127.0.0.1:5433 |
| 02/12/2026 | B3c | Smoke test : /sante vérifie la base, tests/test_smoke.py (marqueur smoke), outils/smoke.ps1 (compose up, /sante, pytest smoke+postgres, npm run build) ; README |
| 02/12/2026 | B4 | Intégration : 3 parcours complets réenregistrés avec DeepSeek (Etngroup, Int Technics, Rexel France), statuts vérifiés à la main et attendus dans le test ; scénario « LLM en panne » gardé ; ancien cache Groq de Rexel France retiré |
| 02/12/2026 | B5 | Tout relancé avec DeepSeek : 6 fournisseurs de démo (choix de l'acheteur pour les AMBIGU), comparaison « un seul appel » sur 6 fournisseurs ; corrigés : code postal étranger envoyé au registre FR (ABB), délai LLM 120 s (choix CPV coupé) ; RAPPORT.md avant/après |
| 02/12/2026 | Nettoyage | Plus aucune mention de l'étape 7 : ancien document d'architecture, outil du lab (modèle de référence et vérifications : étapes 3 à 6), commentaires du générateur et du vérificateur du dessin |
| 02/12/2026 | Livrables | NOTE.md : note de synthèse (périmètre, critères, architecture, compromis, résultats, limites) ; README : lien vers la note, durée et coût avec DeepSeek |
| 02/12/2026 | Interface | Synthèse : les cartes des étapes ne se chevauchent plus (2 colonnes au plus, tableaux contenus dans leur carte, retour à la ligne des valeurs longues) |
| 02/12/2026 | Assistant IA | L'assistant de correction réfléchit d'abord (« reflexion »), propose, puis résume son raisonnement (« resume ») ; affiché sous la proposition (réflexion complète dépliable) ; 3 tests ; essayé avec DeepSeek sur Rexel et Orange |
| 02/12/2026 | Étape 1 | Test « le registre fait foi » (site en ligne + registre cessé → NON SATISFAIT) ; notes du dessin de l'étape 1 sans « à confirmer » ni « statut à décider » (liquidation = cessée) |
| 02/12/2026 | Étape 6 · Safety Gate | Les alertes Safety Gate passent par le LLM, le vérificateur et rattacher() comme la presse (plus d'alerte sur un simple mot : « orange » couleur du produit) ; consigne e6-v2 (champs marque et fabricant) ; règle : fabricant = nom d'entreprise, marque/fabricant identique → rattaché à vérifier ; 12 tests ; 3 parcours réenregistrés avec DeepSeek (statuts inchangés, Rexel France : 5 articles sur l'amende du groupe au lieu de 2) |
| 02/12/2026 | Documents | DESIGN.md (étape 6 : Safety Gate par le LLM et la règle, champs marque et fabricant ; § 12 décision et « À revoir » RappelConso) ; RAPPORT.md (erreur n° 8 « orange » couleur avec avant/après sur l'évaluation réelle d'Orange ; § 3 : 175 tests) ; notes de l'étape 6 du dessin d'architecture (Safety Gate, marque, fabricant) |
| 02/12/2026 | Preuves (bloc 1) | Objet Preuve (copie enregistrée + citation ou champ JSON + lien « Ouvrir ») sur chaque ligne, alerte, candidat, correspondance et événement des étapes 0 à 6 ; le vérificateur garde le passage original ; lien_fragment (#:~:text=…, forme début,fin) ; liens officiels vérifiés (API registre FR, YTJ, API KRS, BODACC, VIES, RDAP) ; 12 tests | reste : copie surlignée (bloc 2), colonne Source (bloc 3), vérification et documents (bloc 4) |
| 02/12/2026 | Preuves (bloc 2) | GET /sources/{id}?citation=…&champ=… : copie enregistrée surlignée (JSON indenté avec la ligne du champ, texte extrait de la page jamais le HTML, ligne CSV de l'entrée, fenêtre autour du passage pour les gros fichiers) ; écran « Copie enregistrée » qui défile jusqu'à la partie surlignée ; 6 tests | reste : colonne Source (bloc 3), vérification et documents (bloc 4) |
| 02/12/2026 | Preuves (bloc 3) | Colonne « Source » (« Ouvrir ↗ » + « Copie du jj/mm/aaaa ») dans chaque tableau d'indicateurs, sur chaque point à examiner, candidat, correspondance, événement et fait ; l'étape 0 et l'étape 2 affichent aussi leur tableau ; la liste « Sources consultées » reste en bas | reste : vérification réelle et documents (bloc 4) |
