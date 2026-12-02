# Rapport : évaluation de fournisseurs industriels

*Mis à jour le 02/12/2026 (première version : 01/12/2026). Ce rapport décrit ce qui a été construit,
les résultats mesurés sur les fournisseurs de démonstration, les tests, les erreurs observées et ce
qui reste à faire. La conception est dans [DESIGN.md](DESIGN.md) ; les décisions prises pendant le
code sont dans DESIGN.md § 12.*

**Changement du 02/12/2026** : le LLM principal est maintenant **Command Code, modèle
`deepseek/deepseek-v4.1-flash`** (payant). Groq `openai/gpt-oss-120b` (gratuit) reste disponible
avec `LLM_FOURNISSEUR=groq`, mais **`.env` ne contient plus de clé Groq** : Groq ne peut donc pas
servir de secours tant qu'une clé n'est pas remise. L'id du modèle a été vérifié dans la liste
publique `GET /provider/v1/models`, puis un petit appel de test a répondu 200 en 2,9 s.

## 1. Ce qui marche

Le parcours complet de l'énoncé marche de bout en bout avec `docker compose up` (vérifié le
02/12/2026 : évaluation réelle d'Etngroup dans l'application Docker, avec DeepSeek ; smoke test vert).

| Action demandée | Ce qui est fait |
|---|---|
| 1. Saisir un fournisseur et lancer | formulaire nom + pays (« inconnu » possible) ; site, produit et montant facultatifs ; tout fournisseur est accepté |
| 2. Suivre l'avancement | frise des étapes 0 à 6 (en attente, en cours, finie, en pause), mise à jour toutes les 2 s |
| 3. Consulter l'évaluation | bandeau (projet de décision + points à examiner), statut, règle, raisons et « ce qui manque » pour chaque étape |
| 4. Examiner les sources | pour chaque fait : URL, date, citation exacte, modèle, version du prompt ; contenu enregistré de chaque source ; écran « Sources » |
| 5. Corriger et relancer | « Corriger la demande » (nouvelle évaluation reliée par `parent_id`) et « Proposer une correction » (assistant IA, citation vérifiée) |
| 6. Retrouver une investigation | historique filtrable, chaînes de corrections regroupées, projet et décision affichés |

Les briques du design sont toutes là :
- **étapes 0 à 6** : identité (registre FR / KRS / PRH, GLEIF, site), existence (registre + BODACC),
  sanctions (liste consolidée UE), signaux de fraude (RDAP, VIES), type et produits (pages du site,
  NAF, CPV : 10 codes proches par embeddings + pgvector, puis choix par le LLM), solidité (registre
  FR, comptes iXBRL du PRH, chiffres du site), événements négatifs (Tavily, RappelConso, Safety Gate,
  avec rattachement à l'entité ou au groupe) ;
- **orchestrateur** (machine d'états, 3 pauses, reprise, arrêt), **contrôle d'entrée** et **lanceur
  parallèle** (3, 4 et 6 en parallèle, puis 5) ;
- **client HTTP commun** : cache partagé avec durées par source, nouvelles tentatives (Retry-After,
  en-têtes de Groq), limite de débit, ancienne réponse datée si la source tombe ;
- **LLM extracteur** (Command Code DeepSeek V4.1 Flash, ou Groq) + **vérificateur de citation** +
  cache LLM + `traces_llm` avec le **coût réel** (prix publics de Command Code) ;
- **synthèse et projet de décision** en phrases fixes ; « J'ai examiné » ; Valider / Refuser / Modifier ;
  `actions_acheteur` en ajout seulement (un déclencheur SQL refuse UPDATE et DELETE, testé sur la
  vraie base).

## 2. Résultats sur les fournisseurs de démonstration

Évaluations réelles du 02/12/2026 (réseau réel, DeepSeek V4.1 Flash), lancées par
[outils/demo.py](outils/demo.py). Pour les cas AMBIGU, le choix de l'acheteur est simulé (le bon
candidat). Détail complet : [outils/resultats/demo.json](outils/resultats/demo.json) ; résultats
de la veille avec Groq : [outils/resultats/demo_groq.json](outils/resultats/demo_groq.json).

| Fournisseur | Hypothèse (DESIGN § 10) | Résultat obtenu | Projet |
|---|---|---|---|
| **Rexel** (FR) | AMBIGU → l'acheteur choisit | **AMBIGU**, 8 candidats de niveau D (REXEL FRANCE, REXEL, REXEL DÉVELOPPEMENT…) ; choix de l'acheteur : REXEL FRANCE ; 1, 2, 4, 5, 6 VÉRIFIÉ ; 3 INFORMATION INSUFFISANTE (aucun site retenu, donc rien à comparer) | Favorable avec réserves |
| **Rexel France** (FR, site rexel.fr) | — | **IDENTIFIÉ niveau A** (SIREN 309304616 lu sur le site et confirmé) ; 1 à 5 VÉRIFIÉ ; étape 6 : **2 articles sur l'amende de l'Autorité de la concurrence (30/10/2024) rattachés au groupe Rexel → À EXAMINER** (enregistrement du test d'intégration) | Favorable avec réserves |
| **ABB** (FR) | bonne entité, société mère | **AMBIGU**, ABB FRANCE en tête des 8 candidats ; choix ABB FRANCE ; **société mère ABB Ltd (Zurich)** par GLEIF ; finances VÉRIFIÉ ; produit « variateur de vitesse 15 kW » : **aucun code CPV ne convient → INFORMATION INSUFFISANTE** (au lieu du faux « Limiteurs de vitesse ») | Favorable avec réserves |
| **Etngroup** (FR) | flux français complet | **IDENTIFIÉ niveau B** (nom légal + code postal du site = registre : ELECTROTECHNIQUE DE NORMANDIE, SIREN 670500412) ; site « distributeur » + code 46.69A → VÉRIFIÉ ; 1, 2, 3, 5, 6 VÉRIFIÉ ; produit : INFORMATION INSUFFISANTE (aucun code CPV ne convient) | Favorable avec réserves |
| **Int Technics** (PL) | KRS ; finances INFORMATION INSUFFISANTE | **IDENTIFIÉ niveau A** (KRS 0000349516 affiché sur le site, confirmé par l'API KRS) ; finances **INFORMATION INSUFFISANTE** (« Pologne : comptes déposés, mais pas d'accès automatique gratuit ») | Favorable avec réserves |
| **Convertwell** (FI) | PRH et comptes iXBRL | **AMBIGU** (un seul candidat PRH, pas de Y-tunnus sur le site) ; choix Convertwell Oy Ab ; **comptes iXBRL lus** : CA = 476 710 € ; montant 200 000 € = 42 % du CA → **À EXAMINER** | Favorable avec réserves |
| **Moore Automation Limited** (CN) | NON VÉRIFIABLE, plafond DÉCLARÉ | **NON VÉRIFIABLE** (pas de registre chinois accessible ; trace : automationdcs.com) ; **plafond DÉCLARÉ** : 1, 2, 3, 5, 6 DÉCLARÉ ; 4 INFORMATION INSUFFISANTE (le site ne dit pas le type). **Cette fois, les étapes 4 à 6 ont tourné avec le LLM** (11 appels, 33 faits, aucun rejeté) | Favorable avec réserves |

La veille, Moore Automation avait été évalué avec Groq saturé (étapes 4 à 6 restées INFORMATION
INSUFFISANTE, 17 minutes) ; avec DeepSeek, l'évaluation complète prend 34 s.

**Ce que montrent ces cas** : les trois niveaux de preuve utiles (A par l'identifiant du site, B par
le nom légal + le code postal, D par un nom proche → pause), les trois registres, la société mère,
les finances officielles (France, Finlande) ou leur absence expliquée (Pologne), un événement de
groupe signalé sur la filiale, et les cas où l'outil ne conclut pas (AMBIGU → l'acheteur choisit ;
INFORMATION INSUFFISANTE avec la raison).

### Avant / après : Groq gpt-oss-120b → DeepSeek V4.1 Flash

| Mesure | Groq `openai/gpt-oss-120b` (01/12) | Command Code `deepseek/deepseek-v4.1-flash` (02/12) |
|---|---|---|
| Citations rejetées par le vérificateur | **4 sur 98** faits extraits (≈ 4 %) | **1 sur 222** (≈ 0,5 %) |
| Durée d'une évaluation complète | 87 à 111 s (limite de 8 000 jetons/minute) | **34 à 130 s** (médiane ≈ 90 s) |
| Jetons par évaluation (entrée + sortie) | 12 000 à 21 000 | **15 300 à 40 000** |
| Coût réel par évaluation | 0 € (offre gratuite) ; 0,003 à 0,0045 $ au prix payant | **0,0045 à 0,0155 $** (prix publics, hors heures de pointe) |
| Limite par jour | 200 000 jetons ≈ 10 évaluations | pas de limite atteinte (crédits payés) |
| Réponse non JSON | HTTP 400 assez fréquents (un nouvel essai) | aucune pendant les tests |

**Ce qui est moins bon avec DeepSeek** : il consomme **environ 1,5 fois plus de jetons**, surtout en
sortie, car son raisonnement (ignoré, mais facturé) est compté dans les jetons de sortie. Il coûte
donc **2 à 3 fois plus cher** que le prix payant de Groq (les deux ont le même prix au million de
jetons). Les durées sont aussi plus variables (34 à 130 s). L'appel le plus lent et le plus cher est
le nouveau choix CPV groupé (8 familles × 10 codes : environ 1 min 30 de raisonnement pour Etngroup). En échange : presque aucune citation
inventée, pas de limite par jour, pas de 400 « JSON non produit ».

### Comment la qualité a été vérifiée
- **Recoupements automatiques** : identifiant ou nom légal du site comparé au registre (niveaux A/B),
  chiffres de contrôle (python-stdnum), TVA dans VIES, adresse du site comparée aux établissements.
- **Vérificateur de citation** : voir le tableau ci-dessus (1 fait rejeté sur 222 avec DeepSeek).
- **Sanctions, réponse connue** : une entrée réelle de la liste UE (« Raad Automation Co. ») donne
  À EXAMINER ; un homonyme avec une autre année de naissance est écarté.
- **Relecture manuelle** des résultats ci-dessus, qui a trouvé les erreurs du § 4 (dont une nouvelle
  le 02/12 : le code postal belge d'ABB).

## 3. Tests ciblés

`python -m pytest -q` : **195 tests** (environ 1 min 30). **189** tournent toujours sans réseau ; les 6
autres sont ignorés si leur cible ne répond pas : 5 tests `postgres` (vraie base) et 1 test `smoke`
(application lancée). Le script `outils/smoke.ps1` lance l'application (`docker compose up -d
--build`), attend `/sante`, lance ces 6 tests et construit l'interface : **tout est vert** le 02/12/2026.

| Fichier | Ce qui est testé |
|---|---|
| `test_controle_entree.py` | une ligne par cas : INTROUVABLE → ARRÊT, AMBIGU → PAUSE, NON VÉRIFIABLE → CONTINUER avec plafond, cessée, redressement, sanction… (14 cas) |
| `test_verificateur.py` | citation exacte gardée ; espaces ou apostrophes différents gardée ; citation inventée rejetée ; valeur absente rejetée |
| `test_normaliseur.py` | accents, formes juridiques (SAS, Sp. z o.o., Oy, Ltd. Şti.…), ordre des mots, cyrillique |
| `test_regles_etape0.py` | stdnum (SIREN valide / chiffre de contrôle faux, NIP, Y-tunnus), niveaux A–D, statuts, site tiers avec son propre SIREN ignoré |
| `test_regles_etape1.py`, `test_sanctions.py` | procédures collectives ; liste UE réelle (réponse connue, homonyme écarté, patronyme, personnes ≠ entreprises), réponses de l'acheteur |
| `test_regles_etapes3a6.py` | âge du domaine, seuils **20 % et 100 %**, les **5 cas de rattachement** des articles, dont **« le groupe Rexel condamné » → rattaché au groupe + À EXAMINER**, l'homonyme Etngroup à Lyon non rattaché, un autre SIREN écarté |
| `test_cpv.py` (nouveau) | « variateur de vitesse » ne donne plus « Limiteurs de vitesse » ; code hors de la liste rejeté ; recherche CPV ou LLM indisponible → INFORMATION INSUFFISANTE ; produit + familles en un seul appel |
| `test_projet_decision.py`, `test_orchestrateur.py` | table du projet de décision (jamais « défavorable ») ; pauses et reprise, arrêt avec synthèse, plafond, étape en panne ou trop longue, 5 après 4 |
| `test_api.py` (nouveau) | routes FastAPI (ASGITransport, sans PostgreSQL) : créer et lire ; **Valider → 409 tant qu'un point À EXAMINER, CONTRADICTOIRE ou NON SATISFAIT n'est pas examiné**, puis 200 ; statut identique avant et après l'examen ; « Arrêté » : Valider 409, Refuser 200 ; Modifier sans condition → 422 ; clé d'examen inconnue → 422 ; pause AMBIGU (candidat, « aucun ») ; demande corrigée reliée à l'ancienne |
| `test_client_http.py` | cache, panne, 404, 429, 401 ; LLM : cache et traces, JSON invalide et 400 → un seul nouvel essai ; **Command Code** (MockTransport) : succès avec raisonnement ignoré et coût réel, 429, JSON invalide, sans clé |
| `test_registres_etrangers.py` | KRS, PRH, comptes iXBRL sur des réponses réelles ; **code postal étranger ignoré par le registre FR** (erreur d'ABB) |
| `test_etape6_safety_gate.py` (nouveau) | Safety Gate par le même chemin que la presse (LLM simulé) : **« Couleur : orange » pour Orange → aucune alerte** ; « Fabricant : Orange SA », Paris → rattaché, À EXAMINER ; « Marque : Orange » → rattaché (marque identique) ; « Marque : Orangina » → non rattaché ; au plus 10 alertes lues ; règle `rattacher()` avec marque et fabricant (7 cas) |
| `test_assistant.py` | proposition vérifiée, citation inventée rejetée ; réflexion et résumé du raisonnement renvoyés, même quand la proposition est rejetée |
| `test_preuves.py` (nouveau) | `lien_fragment` : accents, « - », « , » et « & » encodés, citation longue → « début,fin », ancre retirée ; **passage original retrouvé** (apostrophe typographique « ’ », tiret « – », retour à la ligne) ; le vérificateur garde ce passage et sa preuve ; chemins JSON ; liens officiels ; copie surlignée : ligne du champ JSON, texte d'un article dans un champ, page HTML affichée en texte (jamais le HTML), ligne CSV de l'entrée, fenêtre autour du passage dans un gros texte ; ligne « rien trouvé » → sources consultées |
| `test_etape3_preuves.py` (nouveau) | l'exemple de l'utilisateur (ENSTA Paris) : « TVA (VIES) » → copie VIES, champ `valid` ; « Identifiant du site » → phrase du SIRET surlignée sur le site + même numéro dans le registre ; date du domaine → événement RDAP ; chaque chemin JSON existe dans la réponse enregistrée |
| `test_integration.py` | **rejeu** sans réseau, deux fois, avec les **statuts attendus vérifiés à la main** : Etngroup, Int Technics et Rexel France (parcours complets enregistrés avec DeepSeek le 02/12) + scénario « LLM en panne » ; **chaque ligne qui a un statut, chaque alerte, chaque fait et chaque candidat a une preuve**, et chaque preuve se retrouve dans sa copie enregistrée (chemin JSON, phrase, ligne CSV) |
| `test_base_postgres.py` (nouveau, `postgres`) | schéma appliqué deux fois ; `actions_acheteur` : INSERT accepté, UPDATE et DELETE refusés par le déclencheur ; `sources_cache` écrit puis relu ; `cpv_plus_proche` avec pgvector ; résultat avec des preuves datées écrit puis relu (erreur n° 9) |
| `test_smoke.py` (nouveau, `smoke`) | `GET /sante` → 200, l'API et la base répondent |

**Ce qui n'est pas testé automatiquement** :
- l'**interface React** (seulement construite par `npm run build`, et essayée à la main) ;
- les **vraies API externes** dans pytest : elles sont rejouées depuis des enregistrements ; un
  changement de format d'une source (registre, Tavily, Command Code) ne se voit qu'au prochain
  enregistrement ou à la démo ;
- la **qualité des réponses du LLM** au-delà des 3 parcours enregistrés (pas de jeu de test annoté,
  par choix : la qualité se mesure aux actions des acheteurs) ;
- l'**assistant de correction** avec un vrai LLM (testé avec un LLM simulé) ;
- la **reprise après redémarrage** de l'API dans Docker (testée seulement dans l'orchestrateur).

## 4. Erreurs et limites observées

Neuf erreurs ont été trouvées en relisant les résultats réels ; **huit sont corrigées** (la n° 3 en partie).

1. **Un site tiers pris pour le fournisseur (corrigé le 01/12)**. Pour « Rexel », une page d'offres
   d'emploi (welcometothejungle.com) donnait le SIREN de l'éditeur du site → IDENTIFIÉ à tort.
   Correction : un lien A ou B ne compte que si le domaine porte le nom demandé ou si le nom du
   candidat ressemble au nom demandé ; les sites d'emploi sont dans la liste des annuaires.
2. **Code CEDEX (corrigé le 01/12)**. « 75838 Paris Cedex 17 » (Rexel France) n'est pas le code
   postal d'un établissement → CONTRADICTOIRE à tort. Correction : CEDEX du même département accepté.
3. **Résultats différents d'une exécution à l'autre (corrigé en partie le 01/12)**. Groq renvoyait
   parfois HTTP 400 (JSON non produit), traité comme une panne. Correction : un 400 compte comme un
   JSON invalide (un seul nouvel essai). Avec DeepSeek, aucun 400 n'a été vu.
4. **Recherche CPV trop faible (corrigé le 02/12)**. « variateur de vitesse » recevait le code
   « Limiteurs de vitesse » (38571000). Correction : les 10 codes les plus proches, puis un seul appel
   LLM groupé choisit ; la règle garde le code seulement s'il est dans la liste. Résultat réel : pour
   « variateur de vitesse », DeepSeek répond **« aucun »** → INFORMATION INSUFFISANTE au lieu d'un
   faux code ; « disjoncteurs » → « Disjoncteurs » (31212000). **Limite restante** : le bon code
   (« Convertisseurs », « Convertisseur de fréquence ») n'est pas dans les 10 plus proches, donc le
   produit d'Etngroup ou d'ABB n'est toujours pas trouvé.
5. **Événement d'un groupe non rattaché à sa filiale (corrigé le 02/12)**. L'amende de l'Autorité de
   la concurrence contre Rexel était rangée parmi les homonymes possibles, sans alerte, pour Rexel
   France. Correction : nouveau cas « rattaché au groupe » (société mère GLEIF, ou nom sans
   « France ») → alerte À EXAMINER « événement visant le groupe (société mère) », jamais NON
   SATISFAIT. Résultat réel : les articles sur cette amende sont maintenant signalés pour Rexel France
   (2 articles, puis 5 depuis la consigne « e6-v2 », tous sur la même amende du 30/10/2024).
   **Limite** : si l'acheteur tape « Rexel » (et non « Rexel France »), « Rexel » est le nom demandé
   lui-même : les articles restent « non rattachés (homonymes possibles) ».
6. **Code postal étranger envoyé au registre français (nouveau, corrigé le 02/12)**. Pour ABB, un
   site tiers (éditeur belge de pei-france.com) donnait le code postal « 1170 ». La recherche
   « nom légal + code postal » l'envoyait au registre français, qui répondait HTTP 400 ; cette erreur
   faisait perdre toute la recherche → ABB **NON VÉRIFIABLE à tort**. Correction : seuls les codes
   postaux français (5 chiffres) sont envoyés, et l'échec d'une recherche secondaire n'efface plus
   les candidats déjà trouvés. Un test reproduit le cas ; ABB a été relancé (AMBIGU, ABB France).

7. **Appel LLM coupé par le délai du client HTTP (nouveau, corrigé le 02/12)**. Le choix CPV groupé
   de DeepSeek dépassait 25 s (ReadTimeout) : produit « choix du code CPV impossible » dans
   l'application Docker. Délai des sources LLM passé à 120 s (voir § 6).

8. **« orange », couleur du produit, pris pour la société Orange (nouveau, corrigé le 02/12)**. Pour
   « Orange » (France), l'étape 6 donnait 3 alertes Safety Gate sur des produits sans rapport : un
   hochet orange et vert (alerte 38090), des projectiles à ventouse orange, un poisson orange. Cause :
   une alerte Safety Gate était gardée dès que le mot « orange » était dans le texte, sans LLM, sans
   vérificateur et sans règle de rattachement. Correction : Safety Gate passe par le même chemin que
   la presse (LLM → vérificateur → `rattacher()`) ; la consigne dit que « couleur : orange » n'est
   pas un nom d'entreprise ; nouveaux champs marque et fabricant, rattachés seulement si identiques
   au nom du fournisseur (« à vérifier »).

   | Orange (France), étape 6 | Avant | Après |
   |---|---|---|
   | Alertes Safety Gate | 3 (produits de couleur orange) | **0** |
   | Statut de l'étape 6 | VÉRIFIÉ + À EXAMINER (R6.5) | VÉRIFIÉ, rien trouvé (R6.0) |
   | Mêmes 3 alertes rejouées dans le nouveau code (DeepSeek) | — | lues par le LLM, aucun nom d'entreprise extrait → non rattachées, sans alerte |
   | Nouvelle évaluation réelle (Docker, n° 15) | — | 2 alertes lues (dont un jouet de marque Small Foot vendu par Rakuten France) → non rattachées |

   La recherche Safety Gate ne renvoie pas les mêmes alertes d'un jour à l'autre (et le texte
   complet est maintenant demandé) : c'est pourquoi les 3 alertes d'avant ont aussi été rejouées.

9. **Étape en panne à l'écriture dans PostgreSQL (nouveau, corrigé le 02/12)**. Après l'ajout des
   preuves, l'étape 6 de Rexel France tombait en panne (`DataError`) : les alertes étaient écrites
   avec `json.dumps`, qui ne sait pas écrire la date d'une preuve. Les tests utilisaient le dépôt en
   mémoire, qui n'écrit pas de JSON : ils ne le voyaient pas. Correction : alertes écrites en mode
   JSON ; un test `postgres` reproduit le cas (il échoue sans la correction).

### Preuves sur chaque ligne : vérification réelle (02/12/2026, Docker, DeepSeek)

| Cas demandé | Ligne | Copie enregistrée | « Ouvrir ↗ » |
|---|---|---|---|
| ENSTA Paris (site ensta-paris.fr), étape 3 | TVA (VIES) : valide | réponse VIES, ligne `"isValid": true,` surlignée | formulaire VIES (refaire la vérification) |
| ENSTA Paris, étape 3 | Identifiant du site | mentions légales, « SIRET : 197 500 036 00029 » surligné | `ensta.fr/mentions-legales#:~:text=SIRET%20%3A%20197%20500%20036%2000029` |
| Etngroup, étape 0 | Nom légal lu sur le site | « ETN – Électrotechnique de Normandie » surligné | `etngroup.com/fr/mentions-legales/#:~:text=ETN%20%E2%80%93%20%C3%89lectrotechnique…` |
| Rexel France, étape 6 | 6 articles sur l'amende du groupe | dans la réponse du moteur de recherche, la phrase surlignée (ex. « Rexel a été condamnée à une amende d'un montant de 124 millions d'euros ») | l'article, avec le fragment de texte |

Sur les 4 évaluations réelles (ENSTA Paris, Etngroup, Rexel France ×2), **aucune ligne avec un statut
n'est sans preuve**. Les 3 phrases ci-dessus sont bien présentes sur les pages en ligne (vérifié par
une lecture automatique du texte de la page). Je n'ai pas pu regarder le surlignage dans un vrai
navigateur : à vérifier à la main.

Limites :
- **Page modifiée** : si la phrase n'est plus sur la page, le navigateur ouvre la page en haut, sans
  surlignage. La copie enregistrée montre toujours ce que l'outil a vu, et quand.
- **Navigateur** : le fragment `#:~:text=` marche dans Chrome, Edge et Safari (et Firefox récent).
- **API sans page publique** : liste UE (pas de page par entrée), KRS (seulement l'API) : la copie
  enregistrée est la seule preuve consultable ; pour la France, « Ouvrir » montre la réponse de l'API
  du registre, car la fiche annuaire-entreprises refuse les vérifications automatiques (HTTP 403).
- **Lignes calculées** (niveau de preuve, capacité pour la commande) : elles renvoient aux preuves
  des valeurs utilisées (ex. « CA lu dans les comptes »), pas à une phrase.
- **Sans site retenu** (« ENSTA Paris » sans site : NON VÉRIFIABLE, site de l'office du tourisme
  retenu par erreur) : les lignes « rien trouvé » renvoient aux sources consultées.

Limites importantes :
- **Coût et dépendance au LLM payant** : sans crédits Command Code (et sans clé Groq dans `.env`),
  les étapes qui ont besoin du LLM donnent INFORMATION INSUFFISANTE (jamais une conclusion négative).
- **Assistant de correction** : la citation est vérifiée, mais le choix peut être discutable (pour
  ABB, il proposait la maison mère suisse). La proposition ne valide rien : l'acheteur la lance.
- **Les autres limites du design restent vraies** : liste UE seulement ; ISO 9001 lue sur le site ;
  presse lue avec le nom (pas de presse en chinois ou en turc) ; pas de registre pour la Chine, la
  Turquie, l'Italie ; dirigeants polonais masqués dans le KRS ; un grand groupe est souvent AMBIGU ;
  un candidat choisi sans site prouvé (Rexel) laisse l'étape 3 sans rien à comparer.

## 5. Comparaison avec l'approche simple « un seul appel LLM »

**Approche simple** : un seul appel au **même LLM** (DeepSeek V4.1 Flash, température 0) avec les 6
premiers résultats de recherche Tavily « nom pays », qui doit désigner l'entreprise, donner un avis
et lister ses affirmations avec leur URL. **6 fournisseurs × 2 essais**. Script :
[outils/comparer_llm_unique.py](outils/comparer_llm_unique.py), résultats :
[outils/resultats/comparaison_llm_unique.json](outils/resultats/comparaison_llm_unique.json)
(la veille avec Groq, 3 fournisseurs : `comparaison_llm_unique_groq.json`).

| Critère | Un seul appel LLM | Notre application |
|---|---|---|
| Entreprise désignée | **aucun numéro officiel (6 sur 6)**. Etngroup : « ETN » puis « ETN France » — ce ne sont pas des noms légaux (c'est ELECTROTECHNIQUE DE NORMANDIE) | SIREN 670500412 (niveau B), KRS 0000349516 (niveau A), Y-tunnus 2719467-7 ; Rexel et ABB : AMBIGU, l'acheteur choisit parmi 8 entités réelles ; Moore : NON VÉRIFIABLE, plafond DÉCLARÉ |
| Affirmations reliées à une source | toutes citent une URL fournie, **mais rien ne vérifie que l'URL dit bien cela** | chaque fait a une citation **vérifiée mot pour mot** (0,5 % rejetés) ; chaque statut a sa règle et ses sources datées |
| Avis | « favorable » ou « favorable avec réserves », sans dire ce qui n'a pas été vérifié (sanctions, finances, procédures) | Favorable avec réserves, avec ce qui manque (ex. Int Technics : finances non accessibles) ; liste UE, BODACC, VIES consultés ; l'amende du groupe Rexel est signalée |
| Même réponse si on relance | **non pour 2 sur 6** : Rexel et ABB passent de « favorable avec réserves » à « favorable » entre deux essais, à température 0 | oui : les rejeux donnent les mêmes statuts ; en direct, le cache LLM fige une page déjà lue |
| Temps, jetons, coût | ≈ 10 s, ≈ 2 400 jetons, ≈ 0,001 $ par fournisseur | ≈ 90 s, 15 000 à 40 000 jetons, 0,0045 à 0,0155 $ |

**Conclusion** : l'approche simple est environ 10 fois moins chère et 9 fois plus rapide, et elle a
l'air convaincante. Mais elle ne prouve pas l'identité (aucun numéro officiel, un nom légal
inventé), elle ne consulte aucune source officielle, elle change d'avis d'un essai à l'autre, et
elle ne dit pas ce qu'elle n'a pas vu. Pour une décision d'achat qui peut coûter une perte
financière, notre choix principal, **l'IA extrait, la règle décide**, coûte plus de temps et de
jetons, mais chaque conclusion est reliée à une source vérifiable, et l'incertitude est affichée au
lieu d'être cachée. Le coût reste faible : environ un centime de dollar par évaluation.

## 6. Temps et jetons par évaluation

Mesures réelles du 02/12/2026 (`traces_llm`, durées des étapes enregistrées), DeepSeek V4.1 Flash,
évaluations complètes (étapes 0 à 6), coût réel aux prix publics de Command Code (0,15 $ par million
de jetons en entrée, 0,60 $ en sortie, 0,003 $ pour l'entrée lue en cache ; hors heures de pointe) :

| Fournisseur | Durée totale | Appels LLM | Jetons entrée + sortie | Coût réel |
|---|---|---|---|---|
| Rexel (après le choix de l'acheteur) | 81 s | 11 | 12 212 + 10 092 | 0,0079 $ |
| ABB (avec produit et montant, après le choix) | 130 s | 15 | 16 351 + 18 676 | 0,0122 $ |
| Etngroup (avec produit et montant) | 130 s | 16 | 16 435 + 23 582 | 0,0155 $ |
| Int Technics (avec montant) | 98 s | 11 | 11 133 + 9 640 | 0,0064 $ |
| Convertwell (avec montant, après le choix) | 38 s | 11 | 10 887 + 5 045 | 0,0045 $ |
| Moore Automation Limited | 34 s | 11 | 9 462 + 5 845 | 0,0047 $ |

- **Environ 1 min 30 s (34 à 130 s) et 15 000 à 40 000 jetons par évaluation, soit 0,005 à 0,016 $.**
  Les prix doublent de 01 h à 04 h et de 06 h à 10 h UTC en semaine : ce surcoût n'est pas compté.
- Le temps est surtout celui de l'étape 6 (jusqu'à 10 articles lus par le LLM : 21 à 112 s), de
  l'étape 4 avec un produit demandé (choix CPV groupé : 115 s pour Etngroup) et de l'étape 3 quand
  une source ne répond pas (RDAP polonais : 83 s).
- **Erreur observée pendant ces mesures (corrigée)** : le délai de 25 s du client HTTP coupait le
  choix CPV groupé de DeepSeek (ReadTimeout). Dans l'application Docker, l'étape 4 d'Etngroup a
  donné « choix du code CPV impossible » ; dans la démo, elle a duré 166 s (essais coupés). Le délai
  des sources LLM est maintenant de 120 s, et Etngroup a été relancé. Les étapes 1, 2 et 5 prennent moins de 3 s.
- Le cache rend une seconde évaluation du même fournisseur beaucoup plus rapide (aucun appel LLM pour
  une page déjà lue, registres gardés 24 h).
- Les sources publiques utilisées sont gratuites ; Tavily : 1 crédit par recherche (environ 7 par
  évaluation), offre gratuite de 1 000 crédits par mois.

## 7. Ce qui reste à faire

Par ordre de priorité :
1. **Recherche CPV** : le bon code manque parfois dans les 10 plus proches (« variateur de vitesse »)
   → modèle d'embeddings plus grand, libellés anglais, ou comparaison directe du produit avec les
   familles du site ; l'appel groupé est lent (≈ 1 min 30) : moins de candidats par famille.
2. **Coût du LLM** : réduire les jetons de sortie de DeepSeek (raisonnement plus court si l'API le
   permet, ou textes envoyés plus courts) ; remettre une clé Groq dans `.env` pour avoir un secours.
3. **Grands groupes** : utiliser la société mère (GLEIF) et le site officiel pour départager les
   homonymes au lieu d'une pause AMBIGU ; rattacher au groupe même quand l'acheteur tape le nom du
   groupe (« Rexel »).
4. Points « à revoir » de DESIGN.md § 12 : plusieurs sites avec le même SIREN, changements récents au
   BODACC, ancienneté des événements (plus de 5 ans), Judilibre, distributeurs agréés, « je ne sais
   pas » envoyé au responsable conformité, seuils à ajuster avec les actions des acheteurs.
5. **Tests** : tests de l'interface React (aujourd'hui seulement construite) ; réenregistrer les
   parcours de temps en temps pour voir les changements des sources.
6. Mesure de la qualité en entreprise : tableau des validations / refus / modifications par règle et
   par version des règles (les données sont déjà dans `actions_acheteur`).
7. Déploiement distant et authentification des acheteurs (aujourd'hui un acheteur unique
   « acheteur-demo »).
