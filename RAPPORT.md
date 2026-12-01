# Rapport : évaluation de fournisseurs industriels

*01/12/2026. Ce rapport décrit ce qui a été construit, les résultats mesurés sur les fournisseurs de
démonstration, les tests, les erreurs observées et ce qui reste à faire. La conception est dans
[DESIGN.md](DESIGN.md) ; les décisions prises pendant le code sont dans DESIGN.md § 12.*

## 1. Ce qui marche

Le parcours complet de l'énoncé marche de bout en bout avec `docker compose up` :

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
  NAF, CPV par embeddings + pgvector), solidité (registre FR, comptes iXBRL du PRH, chiffres du site),
  événements négatifs (Tavily, RappelConso, Safety Gate) ;
- **orchestrateur** (machine d'états, 3 pauses, reprise, arrêt), **contrôle d'entrée** et **lanceur
  parallèle** (3, 4 et 6 en parallèle, puis 5) ;
- **client HTTP commun** : cache partagé avec durées par source, nouvelles tentatives (Retry-After et
  en-têtes de Groq), limite de débit, ancienne réponse datée si la source tombe ;
- **LLM extracteur** (Groq `openai/gpt-oss-120b`) + **vérificateur de citation** + cache LLM + `traces_llm` ;
- **synthèse et projet de décision** en phrases fixes ; « J'ai examiné » ; Valider / Refuser / Modifier ;
  `actions_acheteur` en ajout seulement (un déclencheur SQL refuse UPDATE et DELETE, vérifié).

## 2. Résultats sur les fournisseurs de démonstration

Évaluations réelles du 01/12/2026 (réseau réel, Groq offre gratuite). Détail complet :
[outils/resultats/demo.json](outils/resultats/demo.json).

| Fournisseur | Hypothèse (DESIGN § 10) | Résultat obtenu | Projet |
|---|---|---|---|
| **Rexel** (FR) | AMBIGU → l'acheteur choisit | **AMBIGU**, 8 candidats de niveau D (REXEL, REXEL FRANCE, REXEL DÉVELOPPEMENT…) ; choix REXEL FRANCE ; étapes 1 et 2 VÉRIFIÉ | — |
| **Rexel France** (FR, demande corrigée, site rexel.fr) | — | **IDENTIFIÉ niveau A** (SIREN 309304616 lu dans les mentions légales et confirmé) ; 1, 2, 4, 5, 6 VÉRIFIÉ ; 3 CONTRADICTOIRE **à tort** (code CEDEX, voir § 4) | À approfondir (avant correction) ; Favorable au rejeu après correction |
| **ABB** (FR) | bonne entité, société mère | **AMBIGU** ; ABB FRANCE (ETI) en tête après correction du tri ; LEI trouvé ; **société mère ABB Ltd (Zurich)** par GLEIF ; finances VÉRIFIÉ (CA 509,5 M€) ; produit « variateur de vitesse » non trouvé (erreur CPV) | Favorable avec réserves |
| **Etngroup** (FR) | flux français complet | **IDENTIFIÉ niveau B** : les mentions légales d'etngroup.com donnent « ETN – Électrotechnique de Normandie, 76800 », le registre donne ELECTROTECHNIQUE DE NORMANDIE (SIREN 670500412) ; tout VÉRIFIÉ sauf le produit (erreur CPV) | Favorable avec réserves |
| **Int Technics** (PL) | KRS ; finances INFORMATION INSUFFISANTE | **IDENTIFIÉ niveau A** (KRS 0000349516 affiché sur le site, confirmé par l'API KRS) ; TVA valide (VIES, avec le NIP) ; finances **INFORMATION INSUFFISANTE** (« Pologne : pas d'accès automatique gratuit ») | Favorable avec réserves |
| **Convertwell** (FI) | PRH et comptes iXBRL | **AMBIGU** (un seul candidat PRH, pas de Y-tunnus sur le site) ; **comptes iXBRL lus** : CA 2025 = 476 710 €, résultat −226 718 € ; montant 200 000 € = 42 % du CA → **À EXAMINER** | Favorable avec réserves |
| **Moore Automation Limited** (CN) | NON VÉRIFIABLE, plafond DÉCLARÉ | **NON VÉRIFIABLE** (pas de registre chinois accessible ; trace : automationdcs.com, dont les mentions donnent « MOORE AUTOMATION LIMITED ») ; **plafond DÉCLARÉ** appliqué : étapes 1, 2, 3 DÉCLARÉ ; 4, 5, 6 INFORMATION INSUFFISANTE (Groq saturé, voir § 4) | Favorable avec réserves |

Moore Automation a été évalué quand la limite par jour de Groq était atteinte : l'évaluation a
duré 17 minutes (nouveaux essais après chaque refus 429), l'étape 4 a dépassé le délai de 600 s, et
les étapes 4, 5 et 6 sont restées INFORMATION INSUFFISANTE avec la raison affichée. C'est le
comportement voulu (une panne n'est jamais une conclusion), mais ce n'est pas une démonstration
complète de ces étapes pour la Chine.

**Ce que montrent ces cas** : les trois niveaux de preuve utiles (A par l'identifiant du site, B par
le nom légal + le code postal, D par un nom proche → pause), les trois registres, la société mère,
les finances officielles (France, Finlande) ou leur absence expliquée (Pologne), et les cas où
l'outil ne conclut pas (AMBIGU → l'acheteur choisit ; INFORMATION INSUFFISANTE avec la raison).

### Comment la qualité a été vérifiée
- **Recoupements automatiques** : identifiant ou nom légal du site comparé au registre (niveaux A/B),
  chiffres de contrôle (python-stdnum), TVA dans VIES, adresse du site comparée aux établissements.
- **Vérificateur de citation** : sur les évaluations complètes ci-dessus, **4 faits rejetés sur 98
  extraits** (≈ 4 %) : ces faits avaient une citation qui n'existait pas mot pour mot dans la page,
  ils n'ont servi à rien.
- **Sanctions, réponse connue** : une entrée réelle de la liste UE (« Raad Automation Co. ») donne
  À EXAMINER ; un homonyme avec une autre année de naissance est écarté.
- **Relecture manuelle** des résultats ci-dessus, qui a trouvé les erreurs du § 4.

## 3. Tests ciblés

`python -m pytest -q` : **122 tests**, sans réseau (environ 1 min 30 s).

| Fichier | Ce qui est testé |
|---|---|
| `test_controle_entree.py` | une ligne par cas : INTROUVABLE → ARRÊT, AMBIGU → PAUSE, NON VÉRIFIABLE → CONTINUER avec plafond, cessée, redressement, sanction… (14 cas) |
| `test_verificateur.py` | citation exacte gardée ; espaces ou apostrophes différents gardée ; citation inventée rejetée ; valeur absente rejetée |
| `test_normaliseur.py` | accents, formes juridiques (SAS, Sp. z o.o., Oy, Ltd. Şti.…), ordre des mots, cyrillique |
| `test_regles_etape0.py` | stdnum (SIREN valide / chiffre de contrôle faux, NIP, Y-tunnus), niveaux A–D, statuts, **site tiers avec son propre SIREN ignoré** |
| `test_regles_etape1.py`, `test_sanctions.py` | procédures collectives ; liste UE réelle (réponse connue, homonyme écarté, patronyme, personnes ≠ entreprises), réponses de l'acheteur |
| `test_regles_etapes3a6.py` | âge du domaine (8 mois / 13 mois), seuils **20 % et 100 %**, les **4 cas de rattachement** des articles, type fabricant/distributeur, CPV |
| `test_projet_decision.py`, `test_orchestrateur.py` | table du projet de décision (jamais « défavorable ») ; pauses et reprise, arrêt avec synthèse, plafond, étape en panne ou trop longue, 5 après 4 |
| `test_client_http.py` | cache : réponse trop ancienne → nouvel appel ; panne → ancienne réponse datée ; 404 enregistré ; 429 ; 401 ; cache et traces LLM ; JSON invalide et 400 de Groq → un seul nouvel essai |
| `test_registres_etrangers.py` | KRS, PRH et lecture des comptes iXBRL sur des réponses réelles enregistrées |
| `test_integration.py` | **rejeu** sans réseau de 2 fournisseurs, deux fois, mêmes statuts : Rexel France (parcours complet, depuis le cache réel) et Int Technics (scénario « LLM en panne ») |

## 4. Erreurs et limites observées

Cinq erreurs ou limites ont été trouvées en relisant les résultats réels ; trois sont corrigées.

1. **Un site tiers pris pour le fournisseur (corrigé)**. Pour « Rexel », le 3e résultat de recherche
   était une page d'offres d'emploi (welcometothejungle.com). Ses mentions légales donnaient le SIREN
   de l'éditeur du site (CORUSCANT), confirmé par le registre → niveau A → **IDENTIFIÉ à tort**.
   Correction : un lien A ou B ne compte que si le domaine porte le nom demandé ou si le nom du
   candidat ressemble au nom demandé ; les sites d'emploi sont dans la liste des annuaires ; un test
   reproduit le cas. Leçon : le vérificateur prouve « le site l'a dit », pas « c'est le bon site ».
2. **Code CEDEX (corrigé)**. Rexel France affiche « 75838 Paris Cedex 17 » : aucun établissement n'a
   ce code postal → étape 3 CONTRADICTOIRE à tort. Correction : code CEDEX du registre accepté, et
   adresse CEDEX dans le même département que le siège acceptée ; le rejeu de Rexel France donne
   maintenant VÉRIFIÉ.
3. **Résultats différents d'une exécution à l'autre (corrigé en partie)**. Groq renvoie parfois
   HTTP 400 quand le modèle ne produit pas un JSON valide, même à température 0. C'était traité
   comme une panne : Etngroup est passé d'IDENTIFIÉ à NON VÉRIFIABLE entre deux exécutions.
   Correction : un 400 compte comme un JSON invalide (un seul nouvel essai, puis l'étape continue
   en notant « page lue sans faits »). Le cache LLM rend les relances stables une fois qu'une page a
   été lue ; mais la première lecture reste soumise aux aléas de Groq.
4. **Recherche CPV trop faible (non corrigé, noté « à revoir »)**. « variateur de vitesse » reçoit
   le code CPV « Limiteurs de vitesse » (38571000), alors que le site d'Etngroup vend des
   « variateurs asynchrones » : le produit est déclaré **non trouvé** (INFORMATION INSUFFISANTE, donc
   sans conclusion négative). Le petit modèle d'embeddings multilingue confond les mots. Piste prévue
   dans le design : garder les 10 codes les plus proches et laisser le LLM choisir.

5. **Événement d'un groupe non rattaché à sa filiale (non corrigé)**. Pour Rexel France, l'étape 6 a
   lu un article sur une amende de l'Autorité de la concurrence contre Rexel (29/10/2024), classé
   « condamnation ». L'article ne donne ni SIREN, ni ville, ni dirigeant : la règle le range dans
   « articles non rattachés (homonymes possibles) », **sans alerte**. Il est affiché dans le panneau
   de l'étape 6, mais l'acheteur peut le manquer. C'est le prix de la règle anti-homonymes ; piste :
   rattacher aussi par la société mère (GLEIF) et signaler à part les événements du groupe.

Limites importantes :
- **Limite gratuite de Groq** : 8 000 jetons par minute (une évaluation dure 1 à 2 minutes à cause
  d'elle) et **200 000 jetons par jour**, soit **environ 10 évaluations complètes par jour**. Elle a
  été atteinte pendant la journée de tests : les étapes concernées donnent alors INFORMATION
  INSUFFISANTE (« page lue sans faits »), jamais une conclusion négative. En entreprise, il faut
  l'offre payante (coût au § 6).
- **Assistant de correction** : la citation est vérifiée, mais le choix peut être discutable (pour
  ABB, il propose la maison mère suisse). La proposition ne valide rien : l'acheteur la lance.
- **Les autres limites du design restent vraies** : liste UE seulement ; ISO 9001 lue sur le site ;
  presse lue avec le nom (pas de presse en chinois ou en turc) ; pas de registre pour la Chine, la
  Turquie, l'Italie ; dirigeants polonais masqués dans le KRS ; un grand groupe est souvent AMBIGU
  (les nombreux homonymes du registre).

## 5. Comparaison avec l'approche simple « un seul appel LLM »

**Approche simple** : un seul appel à Groq (même modèle, température 0) avec les 6 premiers résultats
de recherche Tavily « nom pays », qui doit désigner l'entreprise, donner un avis et lister ses
affirmations avec leur URL. Script : [outils/comparer_llm_unique.py](outils/comparer_llm_unique.py),
résultats : [outils/resultats/comparaison_llm_unique.json](outils/resultats/comparaison_llm_unique.json).
La comparaison porte sur 3 fournisseurs × 2 essais (la limite par jour de Groq était atteinte).

| Critère | Un seul appel LLM | Notre application |
|---|---|---|
| Entreprise désignée | Rexel France, « ETN France », INT TECHNICS Sp. z o.o. — **aucun numéro officiel** (3 sur 3). « ETN France » n'est pas un nom légal (c'est ELECTROTECHNIQUE DE NORMANDIE). | SIREN 670500412 (niveau B), KRS 0000349516 (niveau A) ; Rexel : AMBIGU, l'acheteur choisit parmi 8 entités réelles |
| Affirmations reliées à une source | 9 sur 9 citent une URL fournie, **mais rien ne vérifie que l'URL dit bien cela** | chaque fait a une citation **vérifiée mot pour mot** (4 % rejetés) ; chaque statut a sa règle et ses sources datées |
| Avis | « favorable » pour les 3, sans dire ce qui n'a pas été vérifié (sanctions, finances, procédures) | Favorable avec réserves, avec ce qui manque (ex. Int Technics : finances non accessibles en Pologne) ; liste UE, BODACC, VIES consultés |
| Homonymes | pas de contrôle (le nom suffit) | niveaux de preuve A–D ; règle de rattachement des articles |
| Même réponse si on relance | oui (3 sur 3, température 0) | oui (rejeu : mêmes statuts) ; en direct, les refus de Groq peuvent changer un résultat (§ 4, erreur 3) |
| Temps et jetons | ≈ 1 s et ≈ 1 200 jetons par fournisseur | ≈ 90 s et 12 000 à 21 000 jetons |

**Conclusion** : l'approche simple est 15 fois moins chère en jetons et presque instantanée, et elle
a l'air convaincante. Mais elle ne prouve pas l'identité (aucun numéro officiel, un nom légal
inventé), elle ne consulte aucune source officielle (sanctions, procédures, comptes) et elle donne
un avis « favorable » sans dire ce qu'elle n'a pas vu. Pour une décision d'achat qui peut coûter une
perte financière, notre choix principal, **l'IA extrait, la règle décide**, coûte plus de temps et de
jetons, mais chaque conclusion est reliée à une source vérifiable, et l'incertitude est affichée au
lieu d'être cachée. Le coût reste faible : moins d'un demi-centime de dollar par évaluation.

## 6. Temps et jetons par évaluation

Mesures réelles (`traces_llm` et durées des étapes enregistrées), évaluations complètes (étapes 0 à 6) :

| Fournisseur | Durée totale | Appels LLM | Jetons (entrée + sortie) | Coût estimé (offre payante) |
|---|---|---|---|---|
| Etngroup (avec produit et montant) | 101 s | 17 | 20 222 | 0,0042 $ |
| Int Technics | 87 s | 16 | 21 084 | 0,0045 $ |
| Convertwell | 103 s | 14 | 16 436 | 0,0031 $ |
| ABB (après le choix de l'acheteur) | 100 s | 10 | 12 049 | 0,0027 $ |
| Rexel France | 111 s | 12 | 17 011 | ≈ 0,0035 $ |

- **Environ 1 min 30 s et 12 000 à 21 000 jetons par évaluation**, soit **0,003 à 0,005 $** au prix de
  l'offre payante de Groq (0,15 $ / million de jetons en entrée, 0,60 $ en sortie) ; **0 €** avec
  l'offre gratuite.
- Le temps est surtout celui de l'étape 6 (jusqu'à 10 articles lus par le LLM, 30 à 90 s) et de
  l'attente imposée par la limite de 8 000 jetons par minute. Les étapes sans LLM prennent moins
  d'une seconde (étapes 1, 2, 5) ; l'étape 0 prend 7 à 55 s.
- Le cache rend une seconde évaluation du même fournisseur beaucoup plus rapide (aucun appel LLM pour
  une page déjà lue, registres gardés 24 h).
- Les sources publiques utilisées sont gratuites ; Tavily : 1 crédit par recherche (environ 7 par
  évaluation), offre gratuite de 1 000 crédits par mois.

## 7. Ce qui reste à faire

Par ordre de priorité :
1. **Recherche CPV** : 10 codes proches + choix par le LLM (erreur n° 4), ou comparaison directe du
   produit avec les familles du site.
2. **LLM** : offre payante ou second fournisseur de secours pour lever la limite de 10 évaluations
   par jour ; fichier d'enregistrement complet pour Etngroup (non refait à cause de cette limite).
3. **Grands groupes** : utiliser la société mère (GLEIF) et le site officiel pour départager les
   homonymes au lieu d'une pause AMBIGU.
4. Points « à revoir » de DESIGN.md § 12 : plusieurs sites avec le même SIREN, changements récents au
   BODACC, ancienneté des événements (plus de 5 ans), Judilibre, distributeurs agréés, « je ne sais
   pas » envoyé au responsable conformité, seuils à ajuster avec les actions des acheteurs.
5. Mesure de la qualité en entreprise : tableau des validations / refus / modifications par règle et
   par version des règles (les données sont déjà dans `actions_acheteur`).
6. Déploiement distant (AWS EC2) et authentification des acheteurs (aujourd'hui un acheteur unique
   « acheteur-demo »).
