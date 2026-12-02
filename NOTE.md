# Note de synthèse : évaluation de fournisseurs industriels

*02/12/2026. Cette note résume quatre choix : le périmètre, les critères, l'architecture et les principaux compromis. Le détail se trouve dans trois documents :*
- *[DESIGN.md](DESIGN.md) : la conception ;*
- *[RAPPORT.md](RAPPORT.md) : les résultats, les tests, les erreurs et les coûts ;*
- *[README.md](README.md) : l'installation.*

## 1. Le problème et le périmètre

Une équipe achats veut évaluer un fournisseur **sans relation établie**. Au départ, elle a seulement son **nom** et son **pays**. Elle se pose deux questions :
- **Légitimité** : l'entreprise existe-t-elle, et est-ce bien elle ?
- **Capacité** : peut-elle livrer ce qu'on lui demande ?

Une erreur peut coûter une perte financière, donner des pièces inadaptées ou retarder la production.

**L'entrée** contient le nom et le pays (le pays peut être « inconnu »). Trois champs sont facultatifs :
- le site du fournisseur ;
- le type de produit, utilisé par l'étape 4 ;
- le montant de la commande, utilisé par l'étape 5.

L'outil accepte n'importe quel fournisseur, sans changer le code. Il ne voit jamais d'e-mail, de facture ni d'IBAN.

**Les 7 étapes retenues :**

| Étape | Question | Sources principales |
|---|---|---|
| 0 · Identité | De quelle entreprise exacte parle-t-on ? | registres FR / PL (KRS) / FI (PRH), GLEIF, site, recherche web |
| 1 · Existence légale | Fonctionne-t-elle aujourd'hui ? | registre, BODACC |
| 2 · Sanctions | Elle, ses dirigeants ou sa société mère sont-ils sanctionnés ? | liste consolidée UE |
| 3 · Signaux de fraude | Ce qu'elle montre est-il cohérent avec les sources officielles ? | registre, RDAP, VIES |
| 4 · Type et produits | Fabricant ou distributeur ? Vend-elle le produit ? | code NAF, site, nomenclature CPV |
| 5 · Solidité | Peut-elle livrer cette commande sans faire défaut ? | comptes (FR, FI), chiffres du site |
| 6 · Événements négatifs | Condamnation, fraude, litige, rappel de produit ? | presse (recherche web), RappelConso, Safety Gate |

**Ce que l'outil ne peut pas conclure :**
- la qualité réelle des produits, les prix et les délais ;
- l'identité d'une entreprise d'un pays sans registre accessible (Chine, Turquie, Italie) : ses statuts sont plafonnés à DÉCLARÉ ;
- les sanctions hors liste UE.

« Rien trouvé » veut toujours dire « rien trouvé dans les sources consultées », et la liste de ces sources est affichée.

## 2. Les critères et la forme du résultat

**Un statut par étape**, donné par une règle écrite en code :

| Statut | Sens |
|---|---|
| VÉRIFIÉ | confirmé par une source officielle |
| DÉCLARÉ | seule l'entreprise le dit |
| NON SATISFAIT | une source officielle montre que le critère n'est pas rempli |
| CONTRADICTOIRE | deux sources se contredisent |
| INFORMATION INSUFFISANTE | on n'a pas pu voir |
| alerte **À EXAMINER** | on a vu quelque chose d'inquiétant |

**Le projet de décision** est calculé à partir des statuts :

| Projet | Quand ? |
|---|---|
| Favorable | aucun point ne pose problème |
| Favorable avec réserves | au moins un À EXAMINER ou une INFORMATION INSUFFISANTE |
| À approfondir | au moins un CONTRADICTOIRE ou un NON SATISFAIT |
| Arrêté | entreprise introuvable, cessée ou sanctionnée |

Il n'y a jamais de projet « défavorable », car **l'acheteur décide** :
- il coche « J'ai examiné » sur chaque point à examiner ;
- puis il choisit Valider, Refuser ou Modifier.

**Pourquoi des statuts et pas une note sur 100 ?** Une note cache la raison : un 72 peut venir d'un manque d'information ou d'un vrai problème. Un statut dit ce qui est prouvé, ce qui est seulement déclaré et ce qui manque. Il mène aussi à une action claire : ne rien faire, examiner ou approfondir.

En contrepartie, l'acheteur n'a pas de chiffre unique pour classer les fournisseurs.

## 3. L'architecture

**Le principe : « l'IA extrait, la règle décide ».**
- Le LLM renvoie seulement des faits, sous la forme `{champ, valeur, citation exacte, url}`.
- Un **vérificateur** garde un fait seulement si la citation existe mot pour mot dans la page et contient la valeur.
- Tous les statuts, le projet de décision et le texte de la synthèse viennent de **règles codées** : ce sont des fonctions pures, testées. Le texte est fait de phrases fixes.

```
Acheteur → Interface (React) → API (FastAPI) → Orchestrateur (machine d'états)
   Étapes 0 → 1 → 2 → Contrôle d'entrée (règle) : ARRÊT / PAUSE / CONTINUER
   Lanceur parallèle : étapes 3, 4 et 6 en même temps, puis 5 après 4
   Synthèse (règles) → Projet de décision (règles) → l'acheteur décide → actions_acheteur
```

- **Trois pauses seulement**, où l'outil attend l'acheteur :
  - plusieurs entreprises possibles : l'acheteur choisit (ex. Rexel) ;
  - redressement judiciaire : l'acheteur décide s'il continue ;
  - correspondance possible avec la liste des sanctions : « Est-ce la même personne ? ».
- **Le LLM** sert à 4 endroits :
  - lire le site (identifiants, adresse, type, produits, chiffres) ;
  - lire les articles de presse ;
  - choisir un code CPV dans une liste de 10 ;
  - proposer une demande corrigée.

  Il ne donne jamais de statut.
- **Les preuves** : chaque réponse de source est gardée dans `sources_cache`, avec son URL, sa date et son contenu. Ce cache est partagé : 24 h pour les registres, 7 jours pour la presse. En cas de panne, l'outil utilise l'ancienne réponse en affichant sa date. Chaque fait garde sa citation, le modèle et la version du prompt. Les actions de l'acheteur sont seulement ajoutées, jamais modifiées : un déclencheur SQL l'interdit.
- **La stack** : Python 3.12, FastAPI, Pydantic v2, httpx, PostgreSQL 16 + pgvector, trafilatura, python-stdnum, rapidfuzz, React + Vite. Le tout est déployé avec Docker Compose. La recherche web passe par Tavily.
- **Le LLM** est DeepSeek V4.1 Flash, appelé par Command Code. Groq (gpt-oss-120b, gratuit) est un second fournisseur possible, configurable.

## 4. Les principaux compromis

| Choix | Alternative écartée | Ce qu'on gagne | Ce que ça coûte |
|---|---|---|---|
| **L'IA extrait, la règle décide** | un seul appel LLM avec recherche web, qui donne un avis | identité prouvée par un numéro officiel (SIREN, KRS, Y-tunnus) ; chaque statut est relié à une source datée ; les mêmes statuts à chaque rejeu | environ 9 fois plus lent et 10 fois plus cher (≈ 90 s et ≈ 0,01 $, contre ≈ 10 s et ≈ 0,001 $) |
| **Des statuts et un projet de décision** | une note globale | l'acheteur sait pourquoi, et quoi faire | pas de classement automatique |
| **Des workflows fixes** | des agents autonomes | le même chemin à chaque fois ; plus facile à tester et à expliquer | moins de souplesse face à un cas imprévu |
| **Aucun refus automatique**, seulement 3 pauses | une décision automatique | l'humain garde la décision ; tout est tracé | l'acheteur doit examiner les points signalés |
| **3 registres** (France, Pologne, Finlande) | couvrir tous les pays | des preuves officielles là où elles sont gratuites | ailleurs : NON VÉRIFIABLE et plafond DÉCLARÉ |
| **LLM payant** (DeepSeek) | Groq gratuit | pas de limite par jour (Groq : environ 10 évaluations par jour) ; 0,5 % de citations rejetées au lieu de 4 % | 0,005 à 0,016 $ par évaluation ; environ 1,5 fois plus de jetons |
| **Docker Compose en local** | un déploiement distant | installation reproductible en une commande | pas d'URL publique ; un seul acheteur de démonstration |

**Exemple de comparaison, sur Etngroup, avec le même modèle :**
- **L'approche simple** répond « ETN France ». Ce n'est pas un nom légal, et elle ne donne aucun numéro officiel.
- **Notre outil** trouve ELECTROTECHNIQUE DE NORMANDIE, SIREN 670 500 412. La preuve est de niveau B : le nom légal et le code postal du site sont identiques à ceux du registre.
- **Pour Rexel et ABB**, l'approche simple change d'avis entre deux essais, alors que la température vaut 0.

## 5. Résultats et vérification

| Fournisseur | Ce que le cas montre | Projet |
|---|---|---|
| Rexel (FR) | AMBIGU, 8 entités : l'acheteur choisit | Favorable avec réserves |
| Rexel France (demande corrigée) | IDENTIFIÉ niveau A ; amende de l'Autorité de la concurrence contre le groupe → À EXAMINER | Favorable avec réserves |
| ABB (FR) | bonne filiale choisie ; société mère ABB Ltd trouvée par GLEIF | Favorable avec réserves |
| Etngroup (FR) | IDENTIFIÉ niveau B, parcours français complet | Favorable avec réserves |
| Int Technics (PL) | IDENTIFIÉ niveau A par le KRS ; finances INFORMATION INSUFFISANTE, avec la raison | Favorable avec réserves |
| Convertwell (FI) | comptes iXBRL lus ; une commande de 200 000 € = 42 % du CA → À EXAMINER | Favorable avec réserves |
| Moore Automation (CN) | NON VÉRIFIABLE : tous les statuts plafonnés à DÉCLARÉ | Favorable avec réserves |

**Pourquoi tous ces projets sont « avec réserves » :** chaque cas a au moins un point à examiner ou une information qui manque. C'est voulu : l'outil affiche ce qu'il n'a pas vu au lieu de le cacher.

**Comment la qualité a été vérifiée :**
- **159 tests pytest** :
  - les règles de chaque étape ;
  - le vérificateur de citation ;
  - une entrée réelle de la liste UE, qui doit donner À EXAMINER ;
  - la règle « J'ai examiné » appelée par l'API ;
  - le rejeu de 3 parcours enregistrés ;
  - la vraie base de données et un smoke test.
- **Des recoupements automatiques** : le site est comparé au registre ; les chiffres de contrôle sont vérifiés.
- **La relecture des résultats réels.** Elle a trouvé 7 erreurs, dont 6 sont corrigées. Exemple : un site d'offres d'emploi affichait son propre SIREN et avait été pris pour Rexel.

**Temps et coût :** de 34 à 130 s par évaluation, soit environ 1 min 30 en moyenne, et 0,005 à 0,016 $. Une deuxième évaluation du même fournisseur est bien plus rapide grâce au cache.

## 6. Les limites et la suite

- **Le produit n'est pas toujours trouvé.** Pour « variateur de vitesse », le bon code CPV n'est pas dans les 10 plus proches. L'outil répond INFORMATION INSUFFISANTE au lieu d'un faux code. Pistes : un meilleur modèle d'embeddings, ou une comparaison directe avec les familles du site.
- **Les grands groupes donnent souvent AMBIGU.** Piste : utiliser la société mère (GLEIF) pour choisir la bonne filiale.
- **La couverture est limitée** : liste UE seulement ; ISO 9001 lue sur le site, sans vérification ; pas de presse en chinois ni en turc ; dirigeants polonais masqués dans le KRS.
- **Mesurer la qualité en entreprise** grâce aux actions des acheteurs (validations, refus, modifications), règle par règle. Exemple : si les acheteurs valident presque toujours malgré l'alerte « domaine de moins de 12 mois », on teste un seuil de 6 mois.
