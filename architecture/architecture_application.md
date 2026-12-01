# Architecture de l'application : de l'entrée à la décision

> **Document remplacé** par [DESIGN.md](../DESIGN.md) (01/12/2026). Il est gardé pour l'historique.

*Version du 28/11/2026. C'est une **proposition** : les règles, les seuils et le fournisseur de LLM restent à valider.*

Ce document décrit **l'architecture applicative** : quelles briques existent, quelle donnée entre et sort de chaque brique, et quel outil est responsable de chaque petite étape. Il ne parle pas de l'hébergement (cloud).

L'outil interactif [lab-architecture-supplier.html](lab-architecture-supplier.html) contient le même modèle. Vous pouvez y suivre la donnée flèche par flèche.

---

## 1. Les principes

1. **L'IA extrait, la règle décide.** Le LLM renvoie seulement des faits avec une citation exacte. Les statuts viennent toujours d'une règle écrite en code et testée.
2. **Chaque fait garde sa preuve** : l'URL, la date de collecte, la citation et la règle utilisée.
3. **Une absence de preuve n'est pas une conclusion.** On obtient alors INFORMATION INSUFFISANTE, et non un résultat négatif.
4. **Aucun refus automatique.** L'outil produit un *projet* de décision, et l'acheteur valide, refuse ou modifie.
5. **Le même chemin à chaque fois.** On utilise des workflows fixes, pas des agents autonomes.

## 2. Les outils retenus

| Rôle | Outil | Pourquoi |
|---|---|---|
| Langage du backend | **Python 3.12** | python-stdnum, rapidfuzz et trafilatura sont en Python. |
| API | **FastAPI** + **Pydantic v2** | Validation automatique des entrées et sorties en JSON. |
| Appels externes | **httpx** (asynchrone) | Permet de lancer plusieurs appels en même temps. |
| Parallélisme | **asyncio.gather** | Lance les étapes 3 à 7 en même temps, sans framework d'agents. |
| Base de données | **PostgreSQL 16** + **pgvector** | État, cache, preuves, résultats, actions ; recherche CPV. |
| Validation des numéros | **python-stdnum** | Chiffres de contrôle : SIREN, NIP, Y-tunnus, USCC, VKN… |
| Comparaison de noms | **rapidfuzz** | Criblage des listes de sanctions. |
| Page HTML → texte | **trafilatura** | Garde le texte utile d'une page avant de l'envoyer au LLM. |
| LLM | **un seul fournisseur avec sorties structurées** (à choisir) | Pour extraire des faits sous forme de JSON. |
| Recherche web | **une API de moteur de recherche** (à choisir) | Étapes 4 et 6. |
| Traces des appels au LLM | **Langfuse** (facultatif) | Pour montrer chaque prompt et chaque réponse. |
| Interface | **React** + **Vite** | Formulaire, suivi, écran de revue. |
| Lancement | **Docker Compose** | Le jury lance tout avec une seule commande. |

## 3. Vue d'ensemble du flux

```
Acheteur → Interface (React) → API (FastAPI) → Orchestrateur (machine d'états)
   │
   ├─ Étape 0  Identifier   : normaliseur → client HTTP+cache ⇄ registres / site
   │                          → extracteur de texte → LLM → vérificateur de citation
   │                          → résolution d'entité (+ python-stdnum) → règles
   ├─ Étape 1  Existence    : client HTTP+cache ⇄ VIES / cache → règles
   ├─ Étape 2  Sanctions    : client HTTP+cache ⇄ listes, GLEIF → normaliseur
   │                          → comparateur (rapidfuzz) → règles
   ├─ Contrôle d'entrée (règle) : ARRÊT / PAUSE (l'acheteur répond) / CONTINUER
   ├─ Collecte commune      : client HTTP+cache ⇄ site → extracteur de texte
   ├─ Lanceur parallèle (asyncio.gather)
   │     ├─ Étape 3 Fraude      ├─ Étape 4 Produits (+ recherche CPV)
   │     ├─ Étape 5 Solidité    ├─ Étape 6 Événements négatifs
   │     └─ Étape 7 Logistique
   │     (chaque étape : client HTTP+cache → LLM → vérificateur → règles)
   └─ Synthèse (règle) → Projet de décision → Interface → l'acheteur valide / refuse / modifie
                                                        → table actions_acheteur
```

## 4. Les objets de données (ce qui circule sur les flèches)

| Objet | Contenu (simplifié) | Produit par | Lu par |
|---|---|---|---|
| `DemandeEvaluation` | nom, pays (facultatif), produit X, montant (facultatif) | Interface | API, orchestrateur |
| `RequeteRegistre` | pays, nom normalisé ou numéro | Normaliseur | Client HTTP |
| `ReponseBrute` | url, date de collecte, statut HTTP, corps, hash | Client HTTP | Extracteur, résolution, règles |
| `TextePage` | url, date, texte nettoyé | Extracteur de texte | LLM |
| `FaitsExtraits` | liste de {champ, valeur, citation, url} | LLM | Vérificateur de citation |
| `FaitsVerifies` | mêmes faits + `citation_trouvee` (vrai/faux) | Vérificateur | Règles, résolution |
| `Candidats` | liste de {schéma, numéro, nom légal, adresse, actif, niveau A–D} | Résolution d'entité | Règles de l'étape 0 |
| `EntiteRetenue` | clé `fr:siren:…`, statut d'identification, niveau de preuve | Règles de l'étape 0 | Toutes les étapes suivantes |
| `ResultatEtape` | étape, statut, règle (R-code), preuves, alertes | Règles de chaque étape | Contrôle, synthèse |
| `DecisionControle` | ARRÊT, PAUSE ou CONTINUER, raison, plafond (DÉCLARÉ) | Contrôle d'entrée | Orchestrateur, acheteur |
| `ChoixAcheteur` | entité choisie, ou résultat de la revue des sanctions | Acheteur | Contrôle d'entrée |
| `ListeSanctions` | source, date, entrées | Client HTTP | Comparateur |
| `Correspondances` | liste de {nom sur la liste, score} | Comparateur | Règles de l'étape 2 |
| `CollecteCommune` | pages du site (texte), réponses des registres, date | Collecte | Les 5 étapes parallèles |
| `CandidatsCPV` | liste de {code, libellé, score} | Recherche CPV | LLM de l'étape 4 |
| `Synthese` | 8 résultats, alertes, score indicatif | Synthèse | Projet de décision |
| `ProjetDecision` | retenir / à examiner / ne pas retenir, raisons | Projet de décision | Interface |
| `ActionAcheteur` | valider / refuser / modifier, étape, ancien et nouveau statut, commentaire | Acheteur | Table actions_acheteur |

## 5. Le détail de chaque étape

Pour chaque étape, on donne la donnée qui entre, chaque petite opération avec l'outil responsable, et la donnée qui sort.

### Entrée
- **Entrée :** l'acheteur remplit le formulaire.
- **Opérations :**
  1. L'interface envoie `POST /evaluations` avec une `DemandeEvaluation`.
  2. L'API valide la demande (Pydantic), crée une ligne dans `evaluations` (état « cree ») et rend un identifiant.
  3. L'orchestrateur démarre le workflow en tâche de fond.
  4. L'interface suit la progression avec `GET /evaluations/{id}`.
- **Sortie :** `DemandeEvaluation` vers l'étape 0.

### Étape 0 · Identifier l'entreprise
- **Entrée :** `DemandeEvaluation`.
- **Opérations :**
  1. **Normaliseur** : il retire les formes juridiques et les accents, et sépare les noms collés. Il produit une `RequeteRegistre`.
  2. **Client HTTP + cache** : il interroge le registre du pays (recherche-entreprises, KRS, PRH, VIES, GLEIF). Il produit des `ReponseBrute`, enregistrées dans `sources_cache`.
  3. **Client HTTP + cache** : il télécharge la page « mentions légales » ou « contact » du site.
  4. **Extracteur de texte** (trafilatura) : il produit un `TextePage`.
  5. **LLM** : il produit des `FaitsExtraits` (nom légal, adresse, numéro, avec citations).
  6. **Vérificateur de citation** : il produit des `FaitsVerifies`. Une citation absente de la page fait rejeter le fait.
  7. **python-stdnum** : il vérifie le chiffre de contrôle de chaque numéro.
  8. **Résolution d'entité** : elle compare les candidats du registre aux faits du site et donne un niveau A à D.
  9. **Règles de l'étape 0** :
     - un seul candidat A ou B, et aucun autre ≥ B : IDENTIFIÉ ;
     - plusieurs candidats : AMBIGU ;
     - registre inaccessible : NON VÉRIFIABLE ;
     - aucun candidat : INTROUVABLE.
- **Sortie :** `EntiteRetenue` et `ResultatEtape`.

### Étape 1 · Existence légale
- **Entrée :** `EntiteRetenue`.
- **Opérations :**
  1. **Client HTTP + cache** : il relit la réponse du registre de l'étape 0 (cache) et interroge VIES pour la TVA.
  2. **Règles de l'étape 1** :
     - active : VÉRIFIÉ ;
     - cessée ou radiée : NON SATISFAIT ;
     - registre inaccessible : INFORMATION INSUFFISANTE.
- **Sortie :** `ResultatEtape`.

### Étape 2 · Sanctions
- **Entrée :** `EntiteRetenue` (nom légal, dirigeants).
- **Opérations :**
  1. **Client HTTP + cache** : il télécharge les listes une fois par jour (UE ✅ ; ONU, OFAC, Royaume-Uni et DG Trésor ⚠️). Il interroge aussi GLEIF pour la société mère.
  2. **Normaliseur** : il normalise les noms de l'entreprise, des dirigeants et de la société mère.
  3. **Comparateur** (rapidfuzz) : il produit des `Correspondances` au-dessus d'un seuil.
  4. **Règles de l'étape 2** :
     - correspondance possible : alerte À EXAMINER ;
     - aucune : VÉRIFIÉ pour les listes consultées, à la date indiquée ;
     - propriétaires inconnus : INFORMATION INSUFFISANTE pour la règle des 50 %.
- **Sortie :** `ResultatEtape`.

### Contrôle d'entrée (règle)
- **Entrée :** les 3 `ResultatEtape` (étapes 0 à 2).
- **Opérations :** le **contrôle d'entrée** applique la table de décision suivante.
  - Introuvable ou cessée : **ARRÊT**. Projet de décision « ne pas retenir », avec la preuve.
  - Ambigu, ou correspondance possible avec une sanction : **PAUSE**. L'état passe à « en_pause ». L'acheteur répond avec `POST /evaluations/{id}/choix` (`ChoixAcheteur`), puis l'orchestrateur reprend.
  - Non vérifiable : **CONTINUER**, avec un plafond. Aucun résultat ne pourra dépasser DÉCLARÉ.
  - Sinon : **CONTINUER**.
- **Sortie :** `DecisionControle`.

### Collecte commune
- **Entrée :** `DecisionControle` (CONTINUER) et `EntiteRetenue`.
- **Opérations :**
  1. **Client HTTP + cache** : il télécharge les pages du site (accueil, produits, à propos, certificats) **une seule fois**.
  2. **Extracteur de texte** : il nettoie chaque page.
- **Sortie :** `CollecteCommune`. Les 5 étapes suivantes lisent toutes la même version des données.

### Étapes 3 à 7 · En parallèle (`asyncio.gather`)

Chaque étape suit le même modèle :
1. **Client HTTP + cache** pour les sources propres à l'étape.
2. **LLM** sur les textes de la collecte.
3. **Vérificateur de citation.**
4. **Règles de l'étape**, qui produisent un `ResultatEtape`.

Si une étape échoue (délai dépassé, erreur), son résultat devient INFORMATION INSUFFISANTE, avec l'erreur. Les autres étapes continuent.

| Étape | Sources propres (client HTTP + cache) | Ce que le LLM extrait | Règles (exemples) |
|---|---|---|---|
| 3 · Fraude | registres (cache), liste blanche PL, RDAP ⚠️ | nom, adresse, numéro, dirigeants affichés sur le site | site ≠ registre : CONTRADICTOIRE ; société récente (seuil à fixer) ; au moins un signal : À EXAMINER |
| 4 · Produits | moteur de recherche ⚠️, outil « trouver un distributeur » ⚠️ ; **recherche CPV** (pgvector) | type de fournisseur, produits, code CPV choisi parmi les candidats | site seul : DÉCLARÉ ; liste du fabricant : VÉRIFIÉ ; code d'activité ↔ CPV : cohérent / incohérent / non concluant |
| 5 · Solidité | recherche-entreprises (finances, FR), base de certificats ⚠️ | certificats annoncés (norme, numéro, organisme) | certificat dans la base : VÉRIFIÉ ; capacité « à l'évidence » insuffisante : NON SATISFAIT (seuil à fixer) |
| 6 · Événements négatifs | BODACC, KRS section 6, moteur de recherche (presse) ⚠️ | l'article parle-t-il de la bonne entreprise ? événement, date, citation | procédure au registre : NON SATISFAIT ; article relié : À EXAMINER ; rien : INFORMATION INSUFFISANTE |
| 7 · Logistique | pays (étape 0), EORI ⚠️ | délais et Incoterms annoncés | hors UE : alerte douane et marquage CE ; annonces : DÉCLARÉ seulement |

### Synthèse et décision
- **Entrée :** les 8 `ResultatEtape`.
- **Opérations :**
  1. **Synthèse** (règle) : elle produit le tableau des étapes, la liste des alertes et un score indicatif non contraignant.
  2. **Projet de décision** (règle) : retenir, à examiner ou ne pas retenir, avec les raisons. Aucun refus automatique.
  3. **Interface** : elle affiche l'écran de revue. Chaque statut montre ses preuves et ses citations.
  4. **Acheteur** : il valide, refuse ou modifie, et l'interface envoie `POST /evaluations/{id}/actions`.
  5. **API** : elle enregistre l'`ActionAcheteur` dans `actions_acheteur`.
- **Sortie :** une décision finale, avec sa trace complète.

## 6. Les états d'une évaluation (machine d'états)

```
cree → identification → existence → sanctions → controle
     → (arret | en_pause → controle | collecte) → parallele → synthese
     → attente_acheteur → terminee
```

L'état est enregistré dans `evaluations.etat` après chaque étape. Après une panne ou une pause, l'orchestrateur reprend au dernier état enregistré.

## 7. Les tables PostgreSQL

| Table | Colonnes principales |
|---|---|
| `evaluations` | id, nom_saisi, pays_saisi, produit, montant, etat, entite_cle, cree_le, maj_le |
| `entites` | cle (`fr:siren:670500412`), schema, numero, nom_legal, pays, adresse, niveau_preuve |
| `sources_cache` | id, url, parametres_hash, statut_http, corps, content_hash, collecte_le, expire_le |
| `faits` | id, evaluation_id, etape, champ, valeur, citation, source_id, citation_trouvee, trace_id |
| `resultats_etapes` | id, evaluation_id, etape, statut, regle, preuves (jsonb), alertes (jsonb), version_regles |
| `projets_decision` | id, evaluation_id, proposition, raisons (jsonb), score_indicatif |
| `actions_acheteur` | id, evaluation_id, etape, action, ancien_statut, nouveau_statut, commentaire, auteur, cree_le |
| `cpv_codes` | code, libelle, embedding (vector) |

**Durée de vie du cache (proposition) :**

| Type de donnée | Durée |
|---|---|
| Registres | 24 h |
| Listes de sanctions | 24 h |
| Pages du site | 7 jours |
| Presse | 24 h |

## 8. Les endpoints de l'API

| Méthode et chemin | Rôle |
|---|---|
| `POST /evaluations` | Créer une évaluation à partir d'une `DemandeEvaluation`. |
| `GET /evaluations/{id}` | Lire l'état, les résultats déjà disponibles et le projet de décision. |
| `POST /evaluations/{id}/choix` | Répondre à une pause : choix de l'entité, ou revue des sanctions. |
| `POST /evaluations/{id}/actions` | Valider, refuser ou modifier le projet ou une étape. |
| `GET /evaluations/{id}/preuves` | Lire toutes les preuves : URL, date, citation, règle. |

## 9. Organisation du code

```
backend/
  app/main.py                 # FastAPI : endpoints
  app/orchestrateur.py        # machine d'états, pauses, reprise
  app/etapes/                 # e0_identification.py … e7_logistique.py, controle.py, collecte.py, synthese.py
  app/outils/                 # http_cache.py, texte.py, normalisation.py, sanctions.py, cpv.py
  app/ia/                     # extracteur.py (appel au LLM), schemas.py (JSON imposés), verif_citation.py
  app/regles/                 # une fonction par R-code, sans appel réseau
  app/db/                     # modèles et migrations
  tests/                      # règles, 10 cas de régression, criblage des sanctions, baseline
frontend/                     # React + Vite
docker-compose.yml            # postgres+pgvector, backend, frontend (+ langfuse en option)
```

## 10. Comment on vérifie la qualité (pour le challenge)

1. **Tests des règles** : chaque R-code a des tests unitaires. Les règles ne font aucun appel réseau, donc les tests sont rapides et donnent toujours le même résultat.
2. **10 cas de régression** : le fichier `recherche/jeu_de_test_identification.json` contient le statut attendu pour l'étape 0.
3. **Cas connus pour les sanctions** : des noms présents sur la liste de l'UE doivent être détectés.
4. **Vérification des citations** : on compte les faits rejetés parce que leur citation n'est pas dans la page.
5. **Baseline** : on compare avec un seul appel au LLM sans règles (même entrée, même sortie attendue).
6. **En entreprise** : on mesure le taux de projets validés sans modification, les modifications par étape et les refus avec leur raison. C'est la table `actions_acheteur`.

## 11. Ce qui reste à décider

- Le fournisseur de LLM et l'API de moteur de recherche.
- Les seuils : âge minimum de la société (étape 3), capacité par rapport au montant de la commande (étape 5), seuil de similarité pour les sanctions.
- Le choix règle ou IA pour chaque étape : ce document le propose, mais vous ne l'avez pas encore validé.
- Partir du prototype Lovable (TypeScript) ou de ce backend en Python.
