# Design de l'application : évaluation de fournisseurs industriels

*Version du 01/12/2026. Ce document est la référence avant de coder. Il remplace [architecture/architecture_application.md](architecture/architecture_application.md) (version du 28/11).*

Le dessin complet est dans [architecture/etape0_synthese.json](architecture/etape0_synthese.json). Ouvrez-le avec le bouton « Ouvrir… » de [lab-architecture-supplier.html](architecture/lab-architecture-supplier.html). Chaque brique du dessin a des notes qui détaillent ses règles.

---

## 1. Problème et périmètre

### Le besoin
Une équipe achats d'une entreprise industrielle (site de production en France) veut évaluer un fournisseur **sans relation établie**, avec seulement son **nom** et parfois son **pays**. Elle a deux questions :
- **Légitimité** : cette entreprise existe-t-elle vraiment, et est-ce bien elle ?
- **Capacité** : peut-elle être un partenaire commercial satisfaisant ?

Une erreur peut coûter une **perte financière**, des **pièces inadaptées** ou un **retard de production**.

### L'entrée
L'acheteur saisit :

| Champ | Obligatoire | Utilisé par |
|---|---|---|
| Nom du fournisseur | oui | toutes les étapes |
| Pays | oui, avec le choix « inconnu » | étape 0 (choix du registre) |
| Site web | non | étape 0 (sinon, il est cherché sur le web) |
| Type de produit recherché (ex. « variateur de vitesse 15 kW ») | non | étape 4 |
| Montant de la commande (ex. 200 000 €) | non | étape 5 |

L'outil ne voit jamais d'e-mail, de facture ni d'IBAN. Les signaux de fraude qui viennent de la communication (urgence, changement de RIB) sont donc hors périmètre.

### Les dimensions évaluées
Les étapes répondent aux deux questions de l'équipe et couvrent les trois risques :

| Étape | Question | Question de l'équipe | Risque couvert |
|---|---|---|---|
| 0 · Identité | De quelle entreprise exacte parle-t-on ? | Légitimité | tous (base de tout le reste) |
| 1 · Existence légale | Fonctionne-t-elle aujourd'hui ? | Légitimité | perte financière |
| 2 · Sanctions | Elle, ses dirigeants ou sa société mère sont-ils sur la liste UE ? | Légitimité | interdiction légale |
| 3 · Signaux de fraude | Ce qu'elle montre est-il cohérent avec les sources officielles ? | Légitimité | perte financière |
| 4 · Type et produits | Fabricant ou distributeur ? Vend-elle le produit recherché ? | Capacité | pièces inadaptées |
| 5 · Solidité | Peut-elle livrer cette commande sans faire défaut ? | Capacité | retard, perte financière |
| 6 · Événements négatifs | Condamnation, fraude, litige ou rappel de produit ? | Capacité | pièces inadaptées, perte financière |

### Ce que l'outil ne peut pas conclure
- La **qualité réelle** des produits, les prix, les délais réels de livraison.
- Pour un pays **sans registre accessible** (Chine, Turquie, Italie…), on ne peut pas prouver l'identité : tous les statuts sont plafonnés à DÉCLARÉ.
- **Sanctions** : la liste UE seulement (pas ONU, OFAC, Royaume-Uni). La règle des 50 % (entreprise détenue par une personne sanctionnée) n'est pas couverte.
- **Certifications** (ISO 9001) : elles sont lues sur le site, pas vérifiées dans une base (la base IAF CertSearch est payante).
- **Presse** : les recherches sont faites avec le nom ; la presse en chinois ou en turc n'est pas lue.
- **Rien trouvé** veut dire « rien trouvé dans les sources consultées », jamais « rien n'existe ». La liste des sources consultées est toujours affichée.

---

## 2. Principes

1. **L'IA extrait, la règle décide.** Le LLM renvoie seulement des faits `{champ, valeur, citation exacte, url}`. Un vérificateur contrôle que la citation existe mot pour mot. Les statuts viennent toujours d'une règle écrite en code et testée.
2. **Chaque fait garde sa preuve** : URL, date de récupération, citation, règle utilisée.
3. **Une absence de preuve n'est pas une conclusion** : c'est INFORMATION INSUFFISANTE, jamais un résultat négatif.
4. **Aucun refus automatique.** L'outil propose un projet de décision. L'acheteur valide, refuse ou modifie.
5. **Le même chemin à chaque fois.** Des workflows fixes, pas d'agents autonomes : la même entrée donne le même résultat.
6. **Prototype d'abord.** Le flux principal est construit avant les cas limites, qui sont notés « à revoir » (section 12).

---

## 3. Statuts et projet de décision

### Les statuts d'une étape

| Statut | Sens | Exemple |
|---|---|---|
| **VÉRIFIÉ** | Confirmé par une source officielle | registre : entreprise active |
| **DÉCLARÉ** | Seule l'entreprise le dit (son site) | « fabricant » sur le site, pas de registre |
| **NON SATISFAIT** | Une source officielle montre que le critère n'est pas rempli | registre : entreprise cessée |
| **CONTRADICTOIRE** | Deux sources se contredisent ; les deux sont affichées | SIREN du site ≠ SIREN du registre |
| **INFORMATION INSUFFISANTE** | On n'a pas pu voir | comptes confidentiels, source en panne |
| **alerte À EXAMINER** | Quelque chose d'inquiétant a été vu ; s'ajoute à un statut | domaine créé il y a 8 mois |

À EXAMINER veut dire « on a vu quelque chose ». INFORMATION INSUFFISANTE veut dire « on n'a pas pu voir ».

L'étape 0 a ses propres statuts : **IDENTIFIÉ, AMBIGU, NON VÉRIFIABLE, INTROUVABLE**. Si l'étape 0 donne NON VÉRIFIABLE, aucun statut des étapes suivantes ne peut dépasser DÉCLARÉ (plafond).

### Le projet de décision

| Projet | Règle |
|---|---|
| **Favorable** | rien à examiner, aucun CONTRADICTOIRE ni NON SATISFAIT |
| **Favorable avec réserves** | au moins un À EXAMINER ou INFORMATION INSUFFISANTE |
| **À approfondir** | au moins un CONTRADICTOIRE ou NON SATISFAIT |
| **Arrêté** | entreprise introuvable (étape 0), cessée (étape 1) ou sanction confirmée (étape 2) ; pas de bouton « Valider » |

Il n'y a pas de projet « défavorable » : c'est le principe « aucun refus automatique ».

### Pourquoi des statuts et pas une note
L'énoncé demande de justifier la forme de restitution et ses conséquences pour l'utilisateur.
- **Une note** (ex. 72/100) cache la raison. On ne sait pas si 72 vient d'un manque d'information ou d'un vrai problème, et l'acheteur ne sait pas quoi faire.
- **Un statut par étape** dit ce qui est prouvé, ce qui est seulement déclaré et ce qui manque. Chaque statut mène à une action claire : rien à faire, examiner, ou approfondir.
- **Conséquence pour l'acheteur** : il n'a pas de chiffre unique à comparer entre fournisseurs. En échange, il sait toujours pourquoi, et il voit tout de suite les points qui demandent son attention.

---

## 4. Parcours utilisateur

L'énoncé demande six actions. Voici l'écran qui répond à chacune :

| Action demandée | Écran | Détail |
|---|---|---|
| 1. Saisir un fournisseur et lancer | **Nouvelle évaluation** | formulaire de la section 1 ; tout fournisseur est accepté, sans changer le code |
| 2. Suivre l'avancement | **Suivi** | frise des étapes 0 à 6, l'une sous l'autre : en attente, « en cours… » (avec un reflet animé de gauche à droite, sans animation si l'utilisateur réduit les animations), finie, en pause ; mise à jour toutes les 2 secondes |
| 3. Consulter l'évaluation | **Synthèse** | bandeau (projet de décision + nombre de points à examiner) ; étapes 0 à 6 l'une sous l'autre, dans l'ordre (une seule colonne) |
| 4. Examiner les sources | **Colonne « Source »** de chaque étape, **Copie enregistrée**, **Sources** | chaque ligne affichée (indicateur, point à examiner, candidat, correspondance, événement, fait) a une colonne « Source » avec deux liens : « Ouvrir ↗ » (la page d'origine surlignée à la phrase exacte, ou la page publique officielle pour une API) et « Copie du jj/mm/aaaa » (écran **Copie enregistrée** : notre copie de `sources_cache`, surlignée à la phrase citée, au champ JSON ou à la ligne CSV ; c'est elle qui fait foi). L'écran **Sources** liste toutes les sources et tous les faits ; la liste « Sources consultées » reste en bas de chaque étape |
| 5. Corriger et relancer | **Corriger la demande** | l'acheteur corrige lui-même, ou l'assistant IA propose une demande corrigée ; une nouvelle évaluation, reliée à l'ancienne, refait toutes les étapes |
| 6. Retrouver une investigation | **Historique** | liste des évaluations (nom, date, projet, décision) ; les évaluations reliées sont montrées ensemble |

### Les pauses
Le pipeline s'arrête et attend l'acheteur dans trois cas seulement :
- **étape 0 AMBIGU** : l'acheteur choisit parmi les candidats (ex. Rexel) ;
- **étape 1 redressement judiciaire** : l'acheteur décide s'il continue ;
- **étape 2 correspondance possible** : « Est-ce la même personne ? ». L'écran montre les deux noms côte à côte, les dates de naissance, la nationalité, les alias, la référence du règlement et la date de la liste. Il n'affiche pas de score.

Les étapes 3 à 6 ne font **jamais** de pause.

### La décision finale
- Un bouton **« J'ai examiné »** (avec un commentaire facultatif) apparaît sur chaque À EXAMINER, CONTRADICTOIRE et NON SATISFAIT. Le statut ne change pas.
- Le bouton **« Valider »** reste grisé tant qu'un point n'est pas examiné.
- La décision se prend avec **Valider / Refuser / Modifier**. Modifier, c'est choisir une autre décision ou ajouter une condition (ex. « commande limitée à 50 000 € »). Le commentaire est facultatif.
- Tout est enregistré dans `actions_acheteur`.

---

## 5. Architecture

### Vue d'ensemble

```
Acheteur → Interface (React) → API (FastAPI) → Orchestrateur (machine d'états)
                                                   │
             ┌─────────────────────────────────────┤
             ▼                                     ▼
   Étapes 0 → 1 → 2 (l'une après l'autre)    Contrôle d'entrée (règles)
             │                                ARRÊT / PAUSE / CONTINUER
             ▼
   Lanceur parallèle : étapes 3, 4 et 6 en même temps, puis 5 après 4
             │
             ▼
   Synthèse (règles) → Projet de décision (règles) → Écran de synthèse → Acheteur
                                                                          │
                                                       actions_acheteur ◄─┘
```

### Les briques

| Brique | Rôle | LLM ? |
|---|---|---|
| **Orchestrateur** | Machine d'états : fait avancer l'évaluation, gère les pauses et la reprise, enregistre l'état. Il applique les décisions mais ne les calcule pas. | non |
| **Contrôle d'entrée** | Petite fonction pure : ResultatEtape des étapes 0 à 2 (+ ChoixAcheteur) → ARRÊT / PAUSE / CONTINUER, avec la raison et le plafond. | non |
| **Lanceur parallèle** | `asyncio.gather` sur les étapes 3, 4 et 6, puis l'étape 5 quand la 4 est finie. Une étape en panne ou trop longue → INFORMATION INSUFFISANTE, sans bloquer les autres. | non |
| **Client HTTP + cache** | Le même pour toutes les sources : cache, nouvelles tentatives, limite de débit (section 9). | non |
| **Extracteur de texte** | HTML → texte nettoyé (trafilatura), sans menus ni pied de page. | non |
| **LLM extracteur** | Texte → faits avec citation exacte. Ne donne jamais de statut. | **oui** |
| **Vérificateur de citation** | Garde un fait seulement si la citation existe mot pour mot dans le texte (après normalisation des espaces, de la casse et des apostrophes) **et** contient la valeur. Il vérifie « le site l'a dit », pas « c'est vrai ». | non |
| **Normaliseur de noms** | La même fonction des deux côtés : minuscules, sans accents ni ponctuation, sans formes juridiques (SAS, GmbH, Sp. z o.o., Oy…), translittération. | non |
| **Moteur de règles (un par étape)** | Faits + réponses des sources → ResultatEtape. Fonctions pures, testées. | non |
| **Synthèse** | Lit les 7 ResultatEtape et range les statuts, les points à examiner et ce qui manque. | non |
| **Projet de décision** | Table de la section 3 ; texte fait de phrases fixes remplies par les règles. | non |
| **Assistant IA de correction** | Propose `{nom, pays, site}` avec la citation de sa source. Il passe par le vérificateur. Il réfléchit d'abord par écrit, puis résume son raisonnement pour l'acheteur (explication non vérifiée). Il ne propose jamais de statut ni de décision. | **oui** |

### Les états d'une évaluation

```
creee → identification → existence → sanctions → etapes_paralleles → synthese → en_attente_decision → decidee
```

- **identification, existence et sanctions** peuvent passer en pause (`pause_identification`, `pause_existence`, `pause_sanctions`). Après la réponse de l'acheteur, l'évaluation reprend au même endroit.
- **identification, existence et sanctions** peuvent aussi finir en **arret** : INTROUVABLE, entreprise cessée, sanction confirmée. La synthèse est quand même produite, avec le projet « Arrêté ».
- Ce sont les seuls états où l'orchestrateur attend l'acheteur ou s'arrête.

---

## 6. Les étapes 0 à 6

Pour chaque étape : les sources, ce que le LLM extrait, et les règles. Les cas détaillés sont dans les notes du dessin.

### Étape 0 · Identité
- **Sources** :
  - registre du pays : France = API Recherche d'entreprises ; Pologne = API KRS ; Finlande = API PRH ;
  - GLEIF (LEI et société mère) ;
  - site du fournisseur.
- **Choix du site** (si l'acheteur ne le donne pas) :
  1. recherche web « nom » et « nom + pays », 5 premiers résultats ;
  2. on écarte les annuaires et places de marché (liste fixe : societe.com, pappers.fr, kompass, LinkedIn, Facebook…) ;
  3. pour chaque site restant, le LLM extrait le SIREN des mentions légales, et le vérificateur contrôle la citation ;
  4. on garde le site dont le SIREN est celui du registre (plusieurs → le domaine le plus ancien ; aucun → on continue avec le registre seul).
- **python-stdnum** vérifie le chiffre de contrôle des numéros (SIREN, NIP, Y-tunnus…).
- **Résolution d'entité** : chaque candidat du registre reçoit un niveau de preuve :
  - **A** : lien direct (le site affiche l'identifiant officiel et le registre le confirme) ;
  - **B** : nom légal et adresse identiques entre le site et le registre ;
  - **C** : lien fait seulement par une source tierce (annuaire) ;
  - **D** : seulement un nom proche.
- **Règles** :
  - un seul candidat de niveau A ou B, aucun autre de niveau ≥ B → **IDENTIFIÉ** ;
  - plusieurs candidats possibles → **AMBIGU** → pause ;
  - une trace mais aucune preuve officielle (pas de registre accessible, chiffre de contrôle faux) → **NON VÉRIFIABLE** → on continue, avec le plafond DÉCLARÉ ;
  - le registre français refuse le nom, trop court (3 lettres minimum par mot, ex. « ST ») → **INTROUVABLE** (R0.5), même avec une trace web → arrêt ; la raison dit de corriger la demande avec le nom légal complet ;
  - aucun candidat nulle part → **INTROUVABLE** → arrêt.

### Étape 1 · Existence légale
- **Sources** : la réponse du registre de l'étape 0, relue dans le cache (état administratif), et le BODACC (procédures collectives).
- **Règles** (sans LLM) :
  - active + aucune procédure → VÉRIFIÉ ;
  - cessée → NON SATISFAIT → arrêt ;
  - active + redressement → VÉRIFIÉ + À EXAMINER → pause ;
  - si le site dit « actif » et le registre « cessée », le registre fait foi.

### Étape 2 · Sanctions
- **Sources** : la liste consolidée UE des sanctions financières, téléchargée une fois par jour et normalisée une seule fois. Les dirigeants (nom, année de naissance) et la société mère (GLEIF) sont relus dans le cache.
- **Comparaison** : rapidfuzz, ordre des mots ignoré, seuil 85, sur l'entreprise, chaque dirigeant et la société mère. Le score est enregistré, mais jamais montré.
- **Règles** (sans LLM) :
  - aucune correspondance → VÉRIFIÉ, avec la liste et sa date ;
  - année de naissance différente → correspondance écartée, raison gardée ;
  - correspondance restante → À EXAMINER → pause.
- **Après la réponse de l'acheteur** :
  - « même personne » → NON SATISFAIT → arrêt. Il n'y a pas de passage outre : c'est une interdiction légale (gel des avoirs) ;
  - « pas la même personne » → VÉRIFIÉ + « écartée par l'acheteur X le … » ;
  - « je ne sais pas » → INFORMATION INSUFFISANTE.

### Étape 3 · Signaux de fraude (sans LLM)
- **Sources** : registre de l'étape 0 (date de création, établissements, NAF), RDAP (date de création du domaine), VIES (numéro de TVA).
- **Signaux** :
  - SIREN du site ≠ registre → CONTRADICTOIRE ;
  - adresse du site (code postal + commune) sans établissement correspondant → CONTRADICTOIRE. Une usine différente du siège n'est pas une contradiction ;
  - domaine de moins de 12 mois pour une entreprise de plus de 3 ans → À EXAMINER ;
  - TVA « non valide » dans VIES → À EXAMINER ;
  - entreprise créée il y a moins de 12 mois → À EXAMINER.
- **Résultat** : un seul résultat qui liste tous les signaux. L'étape affiche toujours le site retenu, la date du domaine et le code NAF.

### Étape 4 · Type et produits
- **Sources** : le code NAF (cache), les pages du site (accueil, à propos, produits) et la nomenclature CPV.
- **LLM** : un seul appel par page extrait tout ce dont les étapes 4 **et** 5 ont besoin : type déclaré, familles de produits, effectif, chiffre d'affaires, surface de l'usine, certifications.
- **Type** :
  - site « fabricant » + NAF fabrication (section C) → VÉRIFIÉ ;
  - site « fabricant » + NAF commerce de gros (46.xx) → CONTRADICTOIRE ;
  - site seul → DÉCLARÉ ;
  - NAF seul → VÉRIFIÉ ;
  - rien → INFORMATION INSUFFISANTE.
- **Produit** (seulement si l'acheteur l'a donné) : la recherche CPV (embeddings + pgvector) garde les **10 codes CPV les plus proches** du produit recherché et de chaque famille du site. Puis **un seul appel LLM groupé** choisit UN code dans la liste de chaque texte (ou aucun). La règle vérifie que le code choisi est bien dans la liste ; sinon (code hors liste, aucun code, LLM ou recherche CPV indisponible) → INFORMATION INSUFFISANTE. Ensuite, la règle compare les codes : même code ou même groupe (3 premiers chiffres) → produit trouvé, **au mieux DÉCLARÉ** (c'est le site qui l'affirme) ; sinon INFORMATION INSUFFISANTE « non trouvé sur le site ».

### Étape 5 · Solidité (sans nouvel appel LLM)
- **Sources** :
  - France : tranche d'effectif, chiffre d'affaires et résultat net (registre, cache) ;
  - Finlande : comptes annuels iXBRL du PRH (données ouvertes) ;
  - les chiffres du site, extraits à l'étape 4, lus dans la table des faits ;
  - Pologne : pas d'accès automatique gratuit → INFORMATION INSUFFISANTE.
- **Règles** :
  - effectif du site dans la tranche du registre → VÉRIFIÉ ; hors de la tranche → CONTRADICTOIRE ;
  - sans montant : résultat négatif 2 années de suite → À EXAMINER ;
  - avec montant :
    - montant ≤ 20 % du chiffre d'affaires → capacité suffisante ;
    - de 20 % à 100 % → À EXAMINER ;
    - montant supérieur au chiffre d'affaires → NON SATISFAIT (ce n'est pas un refus) ;
  - ISO 9001 sur le site → DÉCLARÉ.

### Étape 6 · Événements négatifs
- **Sources** :
  - moteur de recherche : 4 requêtes « nom » + condamnation, fraude, litige et rappel, avec 10 résultats chacune ;
  - RappelConso : fichier complet téléchargé une fois par jour ;
  - Safety Gate (UE), par le moteur de recherche limité à son domaine.

  Les procédures collectives ne sont pas cherchées ici : l'étape 1 le fait déjà.
- **Filtre avant le LLM** : on ignore les URL en double, les annuaires et les textes qui ne contiennent pas le nom normalisé. Au plus 10 articles et 10 alertes Safety Gate vont au LLM.
- **LLM** : articles et alertes Safety Gate suivent le même chemin (LLM → vérificateur → règle). Le LLM extrait de chaque texte le nom de l'entreprise (seulement une **entreprise** : fabricant, vendeur, importateur, entreprise condamnée ; jamais une couleur, un fruit, un matériau ou un mot courant), la **marque** et le **fabricant** du produit, la ville, le SIREN, le dirigeant, la date et le type d'événement. Il ne dit jamais si c'est la même entreprise. Un simple mot trouvé dans le texte ne crée jamais d'alerte. Une alerte Safety Gate sans type extrait compte comme un rappel de produit.
- **Règle de rattachement** :
  - même SIREN → rattaché ;
  - SIREN différent → écarté (raison gardée) ;
  - nom + même ville ou même dirigeant → rattaché ;
  - l'article vise le **groupe**, sans le SIREN de l'entité : le nom cité est celui de la société mère (GLEIF) ou le nom du groupe (le nom de l'entité sans « France », ex. « Rexel » pour « Rexel France ») → **rattaché au groupe** : l'événement est affiché avec l'alerte À EXAMINER « événement visant le groupe (société mère) ». Jamais NON SATISFAIT pour ce seul cas ;
  - nom seul → « articles non rattachés (homonymes possibles) », sans alerte ;
  - le **fabricant** (ou importateur) est traité comme le nom de l'entreprise (mêmes cas) ;
  - **marque ou fabricant identique** au nom du fournisseur après normalisation (comme RappelConso) → rattaché, raison « marque identique au nom du fournisseur (homonyme possible : à vérifier) », alerte À EXAMINER. Un nom seulement proche (« Orangina » pour « Orange ») ne suffit pas ;
  - aucun nom d'entreprise extrait → pas de rattachement, pas d'alerte.
- **Statut** :
  - au moins un événement rattaché (à l'entité ou au groupe) → À EXAMINER, avec la date et la source ;
  - rien → VÉRIFIÉ + la liste des sources consultées ;
  - une source en panne → INFORMATION INSUFFISANTE.

---

## 7. Données

### Les objets échangés (Pydantic)

| Objet | Contenu principal |
|---|---|
| `DemandeEvaluation` | nom, pays, site?, produit?, montant?, acheteur_id, parent_id? |
| `ReponseBrute` | source, clé, URL, statut HTTP, date, hash, contenu |
| `TextePage` | url, hash, texte nettoyé, copie enregistrée (`source_cache_id`), champ JSON qui contient le texte (ex. article dans la réponse du moteur de recherche) |
| `FaitExtrait` | champ, valeur, citation, url (sortie du LLM) |
| `FaitVerifie` | FaitExtrait + hash du texte, version du prompt, modèle, `passage` (la citation telle qu'elle est écrite dans la page) et sa `Preuve` |
| `Preuve` | copie enregistrée (`source_cache_id`), URL, date de récupération, et soit une **citation** (passage exact), soit un **champ JSON** (chemin, ex. `isValid`, `results.0.siren`, ou `colonne=valeur` pour un CSV) avec sa valeur ; lien officiel facultatif ; lien « Ouvrir » (page surlignée `#:~:text=…` ou page officielle) ; libellé pour une ligne calculée qui renvoie aux preuves de ses valeurs (ex. « CA lu dans les comptes ») |
| `Candidat` | schéma (siren, krs, y-tunnus…), numéro, nom légal, adresse, actif, niveau A–D, preuves |
| `EntiteRetenue` | clé (`fr:siren:…`), nom légal, adresse, ville, dirigeants, LEI, site, domaine, niveau de preuve, plafond |
| `ResultatEtape` | étape, statut, alertes, code de la règle (ex. R3.2), raisons, faits utilisés, ce qui manque, sources + dates, version des règles |
| `DecisionControle` | ARRÊT / PAUSE / CONTINUER, raison, plafond |
| `Synthese` | les 7 ResultatEtape, points à examiner, informations manquantes |
| `ProjetDecision` | libellé, phrases fixes, points à examiner, version des règles |
| `ActionAcheteur` | type (choix_pause, examine, decision, correction), étape, valeur, commentaire, projet proposé |

Chaque étape a la même signature : `async def etape_n(ctx: ContexteEvaluation) -> ResultatEtape`.

### Les tables (PostgreSQL 16 + pgvector)

| Table | Colonnes principales | Remarque |
|---|---|---|
| `evaluations` | id, parent_id, acheteur_id, demande (JSON), etat, entite_retenue (JSON), cree_le, maj_le | parent_id relie une demande corrigée à l'ancienne |
| `sources_cache` | id, source, cle, url, statut_http, recupere_le, hash, contenu, texte_nettoye | partagée par toutes les évaluations ; durée de validité selon la source (section 9) |
| `faits` | id, evaluation_id, etape, champ, valeur, citation, url, source_cache_id, hash_texte, version_prompt, modele | sert aussi de cache pour le LLM |
| `resultats_etapes` | id, evaluation_id, etape, statut, alertes, regle, raisons, manque, faits_ids, version_regles, cree_le | un ResultatEtape par étape |
| `actions_acheteur` | id, evaluation_id, acheteur_id, type, etape, affiche (JSON), valeur, commentaire, version_regles, cree_le | **ajout seulement** : jamais modifiée ni effacée (droits SQL : pas d'UPDATE ni de DELETE) |
| `traces_llm` | id, evaluation_id, etape, modele, version_prompt, jetons_entree, jetons_sortie, cout, duree_ms, cree_le | coût et temps par évaluation |
| `liste_sanctions` | date_liste, entree_id, nom_normalise, alias, naissance, nationalite, reglement | remplacée chaque jour |
| `cpv` | code, libelle, embedding (vector) | environ 9 500 libellés, calculés une seule fois |

---

## 8. API (FastAPI)

| Route | Rôle |
|---|---|
| `POST /evaluations` | nouvelle demande (avec `parent_id` pour une demande corrigée) → id |
| `GET /evaluations` | historique, filtre par nom |
| `GET /evaluations/{id}` | état, résultats des étapes, synthèse, projet de décision |
| `GET /evaluations/{id}/sources` | sources de l'évaluation : URL, date, citations |
| `GET /sources/{id}` | contenu enregistré d'une source |
| `POST /evaluations/{id}/choix` | réponse de l'acheteur pendant une pause |
| `POST /evaluations/{id}/examen` | « J'ai examiné » sur un point |
| `POST /evaluations/{id}/decision` | Valider / Refuser / Modifier |
| `POST /evaluations/{id}/suggestion` | l'assistant IA propose une demande corrigée |

Le suivi se fait en interrogeant `GET /evaluations/{id}` toutes les 2 secondes. Le pipeline tourne en tâche de fond dans le même processus (`asyncio`).

---

## 9. Cache, pannes et coûts

### Le cache des sources
- **Clé** : source + requête normalisée (SIREN, domaine, texte de la requête…).
- **Partage** : la table est partagée par toutes les évaluations et tous les acheteurs. Si deux acheteurs évaluent Rexel le même jour, l'API n'est appelée qu'une fois.

| Durée de validité | Sources |
|---|---|
| 24 h | registres (FR, KRS, PRH), BODACC, VIES, liste UE des sanctions, RappelConso |
| 7 jours | moteur de recherche et articles, Safety Gate, GLEIF |
| 30 jours | pages du site, RDAP, comptes annuels |
| sans limite | nomenclature CPV |

- Réponse trop ancienne → nouvel appel. Si le nouvel appel tombe en panne, on garde l'ancienne réponse et on affiche sa date.
- On n'enregistre jamais une panne. Un 404 « aucun résultat » est enregistré, car c'est un fait.

### Les erreurs des services externes

| Réponse | Traitement | Ce que voit l'acheteur |
|---|---|---|
| 200 | réponse normale | — |
| 404 « aucun résultat » | c'est un fait (0 candidat) | ex. INTROUVABLE |
| 429 / 503 / délai dépassé | nouvelles tentatives avec une attente qui augmente (Retry-After), puis ancienne réponse datée ou panne | « registre indisponible », ou INFORMATION INSUFFISANTE |
| 401 (clé refusée) | alerte à l'administrateur | « service indisponible » |

Chaque source a une **limite de débit** (ex. environ 7 requêtes par seconde pour l'API Recherche d'entreprises) : les requêtes en trop attendent leur tour.

### Le LLM
- **Cache** : même texte (hash) + même version du prompt + même modèle → on reprend les faits enregistrés, sans nouvel appel.
- Le LLM reçoit le texte nettoyé, jamais le HTML.
- **Fournisseur** : Command Code, modèle `deepseek/deepseek-v4.1-flash` (payant, depuis le 02/12/2026) ; Groq, modèle `openai/gpt-oss-120b` (offre gratuite), reste disponible avec `LLM_FOURNISSEUR=groq` (voir section 12).
- **Appels prévus par évaluation** : étape 0 (mentions légales, au plus 5 sites), étape 4 (3 à 5 pages, qui servent aussi à l'étape 5), étape 6 (au plus 10 articles), et l'assistant seulement à la demande.
- **Coût et temps** : `traces_llm` enregistre les jetons, le coût et la durée de chaque appel. Le temps de chaque étape est enregistré dans `resultats_etapes`. Les chiffres du rendu seront **mesurés**, pas estimés.

---

## 10. Vérification

### Tests ciblés (pytest)
Les règles sont des fonctions pures : on les teste sans réseau.
- **Contrôle d'entrée** : une ligne de test par cas (INTROUVABLE → ARRÊT, AMBIGU → PAUSE, NON VÉRIFIABLE → CONTINUER avec plafond…).
- **Vérificateur de citation** :
  - citation exacte → gardée ;
  - espaces ou apostrophes différents → gardée ;
  - citation inventée → rejetée ;
  - valeur absente de la citation → rejetée.
- **Normaliseur** : accents, formes juridiques, ordre des mots, cyrillique.
- **python-stdnum** : SIREN valide et SIREN au chiffre de contrôle faux.
- **Règles des étapes** : âge du domaine, seuils de 20 % et 100 %, les 5 cas de rattachement des articles (dont « rattaché au groupe »), la table du projet de décision.
- **Sanctions, réponse connue** : une entrée réelle de la liste UE doit donner À EXAMINER. Un homonyme avec une autre année de naissance doit être écarté.
- **Cache** : réponse trop ancienne → nouvel appel ; panne → ancienne réponse avec sa date.
- **Intégration** : on rejoue des réponses HTTP enregistrées pour 2 fournisseurs, et on doit obtenir les mêmes statuts à chaque fois.

### Fournisseurs de démonstration
Le sous-ensemble est choisi pour montrer des cas différents. Ce sont des **hypothèses à vérifier** pendant la démo, pas des résultats connus :

| Fournisseur | Ce que le cas doit montrer |
|---|---|
| Rexel (France) | plusieurs entités possibles → AMBIGU → l'acheteur choisit |
| ABB (France) | grand groupe : identification de la bonne entité, société mère (GLEIF) |
| Etngroup (France) | flux français complet, du site au registre |
| Int Technics (Pologne) | registre KRS ; finances : INFORMATION INSUFFISANTE |
| Convertwell (Finlande) | registre PRH et comptes iXBRL |
| Moore Automation Limited (Chine) | pas de registre accessible → NON VÉRIFIABLE, plafond DÉCLARÉ |

Les autres fournisseurs de la liste passent par les mêmes chemins (Chine, Turquie, Italie : NON VÉRIFIABLE).

### Mesure de la qualité
- **Pour la démo** : les contrôles automatiques (le site et le registre se recoupent, chiffres de contrôle, test de sanctions avec réponse connue) et le **taux de citations rejetées** par le vérificateur.
- **En entreprise** : la qualité se mesure aux actions des acheteurs (validations, refus, modifications), par règle et par version des règles. Exemple : si les acheteurs valident presque toujours malgré l'alerte « domaine de moins de 12 mois », on teste 6 mois et on compare les deux versions sur la période suivante. Les règles de sanctions ne s'allègent jamais.

### Comparaison avec une approche plus simple
L'approche simple : **un seul appel LLM avec recherche web**, qui donne un avis sur le fournisseur. On compare les deux sur les fournisseurs de la démo :
- part des affirmations reliées à une source vérifiable ;
- erreurs d'homonymes ;
- même réponse si on relance deux fois ;
- temps et coût.

### Une erreur ou une limite observée
Elle sera documentée pendant les tests. Un candidat probable : un homonyme dans les articles de presse, ou un site non trouvé par la recherche web.

---

## 11. Plan de construction

Chaque phase finit par quelque chose qui marche de bout en bout.

1. **Socle** :
   - Docker Compose (PostgreSQL + pgvector, API, interface) ;
   - les tables ;
   - le client HTTP + cache ;
   - `traces_llm`.
2. **Étape 0 pour la France** :
   - API Recherche d'entreprises, recherche du site, extracteur, LLM, vérificateur, stdnum, résolution, règles ;
   - le contrôle d'entrée ;
   - l'écran de pause AMBIGU.
3. **Étapes 1 et 2** : BODACC, liste UE, normaliseur, comparateur, pause sanctions.
4. **Parcours complet** :
   - les écrans Suivi, Synthèse, Sources et Historique ;
   - la synthèse, le projet de décision, « J'ai examiné » et la décision ;
   - `actions_acheteur`.

   À la fin de cette phase, le parcours marche de bout en bout avec les étapes 0 à 2.
5. **Étapes 3, 4 et 6** et le lanceur parallèle, puis l'étape 5.
6. **Pays étrangers** : KRS (Pologne), PRH et iXBRL (Finlande).
7. **Corriger la demande** et l'assistant IA.
8. **Tests, mesures** (temps, coût, comparaison) et préparation de la démo.

### Organisation du code (proposition)

```
backend/app/
  main.py                  # routes FastAPI
  modeles.py               # objets Pydantic
  db.py, migrations/
  orchestrateur.py         # machine d'états, pauses, reprise
  controle_entree.py       # fonction pure
  lanceur.py               # asyncio.gather
  etapes/etape0_identite.py … etape6_evenements.py
  sources/client_http.py   # cache, essais, débit
  sources/recherche_entreprises.py, bodacc.py, sanctions_ue.py, rdap.py, vies.py,
          gleif.py, krs.py, prh.py, recherche_web.py, rappelconso.py, safety_gate.py
  extraction/texte.py, llm.py, verificateur.py, normaliseur.py
  regles/etape0.py … etape6.py   # fonctions pures, testées
  synthese.py, projet_decision.py
frontend/                  # React + Vite : Nouvelle, Suivi, Synthèse, Sources, Historique
tests/                     # unitaires, réponses enregistrées, intégration
docker-compose.yml, .env.example, README.md
```

---

## 12. Décisions, limites et points à revoir

### Décisions prises (01/12/2026)

| Sujet | Décision |
|---|---|
| **LLM** | **Command Code**, modèle **`deepseek/deepseek-v4.1-flash`** (changé le 02/12/2026 par l'utilisateur ; crédits payants). **Groq** (offre gratuite), modèle `openai/gpt-oss-120b`, reste le second fournisseur (`LLM_FOURNISSEUR=groq`). Sortie en JSON, validée par Pydantic ; si le JSON est invalide, un seul nouvel essai, puis l'étape continue sans ces faits (INFORMATION INSUFFISANTE). Le client LLM est isolé dans `extraction/llm.py` : changer de fournisseur ne touche pas le reste du code. |
| **API de recherche web** | Tester 2 API sur les 10 fournisseurs de l'énoncé. Critères : le bon site parmi les 5 premiers résultats, le coût par requête, la limite de débit. |
| **Embeddings pour la recherche CPV** | Un modèle multilingue local (famille e5, par exemple) : pas d'appel payant, et les libellés CPV ne sont calculés qu'une fois. |
| **Traces LLM** | La table `traces_llm` d'abord ; Langfuse en option. |
| **Suivi de l'avancement** | Interrogation toutes les 2 secondes d'abord ; SSE plus tard si besoin. |
| **Déploiement** | **Docker Compose en local.** Pas de déploiement distant pour le moment. |
| **Pays « inconnu »** (ex. GroupABM) | Recherche web avec le nom seul, puis le registre français si le site trouvé est en France ; sinon NON VÉRIFIABLE. |
| **Liquidation judiciaire en cours** (étape 1) | Même traitement qu'une entreprise cessée : NON SATISFAIT → arrêt, avec la raison affichée. |

**Conséquences de l'offre gratuite de Groq (choix du 01/12, remplacé le 02/12 par Command Code) :**
- elle a des **limites de débit** (requêtes et jetons par minute et par jour). Groq est donc traité comme une source du client HTTP : limite de débit, nouvelles tentatives sur 429. Le cache LLM et le filtre de l'étape 6 deviennent encore plus importants ;
- le **coût réel** est de 0 €. Le rendu donnera quand même les jetons par évaluation, et le coût qu'on aurait avec l'offre payante.

### Décisions prises pendant le code

| Sujet | Décision |
|---|---|
| **Recherche web** | Tavily (clé dans `.env`). Le client est isolé dans `sources/recherche_web.py`. |
| **Groq : limite gratuite** | 8 000 jetons par minute. Le texte envoyé au LLM est limité à 5 000 caractères (`LLM_MAX_CARACTERES`), et les pages d'accueil ne vont au LLM que si elles contiennent un identifiant possible. |
| **Cache LLM** | La réponse brute du LLM est gardée dans `sources_cache` (source `commandcode` ou `groq`, clé = modèle + version du prompt + hash du texte, sans limite de durée). La table `faits` garde les faits vérifiés de chaque évaluation. Ainsi, une page sans aucun fait n'est pas relue non plus. |
| **`actions_acheteur`** | Ajout seulement : un déclencheur SQL refuse tout UPDATE et tout DELETE. |
| **Table `evaluations`** | Colonnes en plus : `plafond`, `progression` (état de chaque étape pour la frise), `pause`, `arret`, `synthese`, `projet`, `erreur`. |
| **Plafond DÉCLARÉ** | Appliqué au même endroit pour toutes les étapes, par l'orchestrateur, quand il enregistre un résultat (la raison est ajoutée au résultat). |
| **Étape 0 : un seul candidat C ou D** | AMBIGU aussi : l'acheteur confirme ou écarte ce candidat. Un candidat sans lien prouvé ne peut pas être IDENTIFIÉ. |
| **Étape 0 : « Aucune de ces entreprises »** | Ce choix arrête l'évaluation (projet « Arrêté ») ; l'acheteur peut ensuite corriger la demande. |
| **Étape 0 : candidats D** | Seulement les entreprises actives (s'il en existe), et au plus 8, triées par ressemblance du nom. |
| **Étape 0 : niveau B** | Noms légaux identiques après normalisation ; un mot en plus est toléré (ex. sigle : « ETN – Électrotechnique de Normandie » = « ELECTROTECHNIQUE DE NORMANDIE »). |
| **Étape 0 : site pertinent** | Un lien A ou B ne compte que si le domaine du site contient le nom demandé, ou si le nom du candidat ressemble au nom demandé. Erreur observée : un site d'offres d'emploi affichait son propre SIREN et était pris pour Rexel. Les sites d'emploi ont été ajoutés à la liste des annuaires. |
| **Étape 0 : mentions légales** | Elles citent plusieurs entreprises (éditeur, hébergeur, agence web). Les faits sont regroupés par entreprise (un nom légal, puis son adresse) ; toutes sont comparées au registre. Le registre est aussi cherché avec le nom légal et le code postal lus sur le site, avec et sans sigle. |
| **Étape 0 : texte lu** | Page de mentions légales : texte principal (trafilatura). Page d'accueil : texte complet, car le SIREN est souvent dans le pied de page. Les liens écrits dans le code JavaScript de la page sont aussi cherchés ; à défaut, `/mentions-legales/` est essayé. |
| **Projet de décision et NON VÉRIFIABLE** | Une identité NON VÉRIFIABLE compte comme une réserve : le projet est au mieux « Favorable avec réserves ». |
| **Redémarrage de l'API** | Les évaluations en cours (hors pauses) sont relancées au démarrage ; les étapes déjà finies ne sont pas refaites. |
| **Étape 0 : grands groupes** | Le registre français est cherché avec « nom » puis « nom France » (pour ABB, la filiale française n'était pas dans les 15 premiers résultats). À ressemblance égale, les candidats D sont triés par taille (GE, ETI, PME, puis nombre d'établissements). |
| **Étape 0 : candidat choisi sans lien** | Si l'acheteur choisit un candidat sans site prouvé, le site retenu est le premier site trouvé dont le domaine principal contient le nom (ex. `new.abb.com`) ; la raison « sans preuve de lien » est affichée. |
| **Étape 1** | BODACC en panne → INFORMATION INSUFFISANTE (les procédures ne sont pas vérifiées). Un « plan de redressement » compte comme une procédure en cours ; un jugement de clôture met fin à la procédure. |
| **Étape 2 : comparaison** | Les personnes sont comparées aux personnes de la liste, les entreprises aux entreprises. Pour les personnes, le patronyme peut manquer d'un côté (« Igor Kakidzyanov » = « Igor Evgenevich Kakidzyanov »). Pendant la pause, le statut est INFORMATION INSUFFISANTE + À EXAMINER ; la réponse de l'acheteur donne le statut final. |
| **Étape 3 : VIES** | Une erreur de service de VIES (ex. `MS_MAX_CONCURRENT_REQ`, renvoyée avec un code 200) est une panne, pas « non valide » : elle n'est jamais mise en cache et deux nouveaux essais sont faits. |
| **Étapes 3, 4 et 5 : plusieurs indicateurs** | Chaque étape donne un seul résultat ; le statut est celui de l'indicateur le plus grave (NON SATISFAIT > CONTRADICTOIRE > INFORMATION INSUFFISANTE > DÉCLARÉ > VÉRIFIÉ). Les indicateurs sont tous affichés. |
| **Étape 4 : type déclaré** | Le LLM recopie la phrase du site (ex. « distributeur indépendant ») ; une règle par mots-clés la classe en « fabricant » ou « distributeur ». Site « distributeur » + code 46 → VÉRIFIÉ. Produit : même groupe CPV = 3 premiers chiffres. |
| **Étape 4 : embeddings** | Modèle local `paraphrase-multilingual-MiniLM-L12-v2` (fastembed, ONNX, 220 Mo) au lieu d'un e5 : plus léger. Les 9 454 libellés CPV (fichier officiel TED, versionné) sont calculés une fois au premier démarrage (1 à 2 minutes), puis gardés dans pgvector. |
| **Étape 5** | ISO 9001 est affichée (DÉCLARÉ) sans changer le statut de l'étape. La tranche d'effectif est celle de l'INSEE. La règle « résultat négatif 2 ans » s'applique seulement sans montant, comme prévu. |
| **Étape 6 : textes des articles** | Le texte des articles est fourni par le moteur de recherche (contenu brut Tavily) au lieu de retélécharger chaque page. Hors France, les 4 requêtes sont en anglais avec le pays. |
| **Étape 6 : Safety Gate** | Pas d'API publique utilisable : Safety Gate est interrogé par le moteur de recherche, limité au domaine `ec.europa.eu`. |
| **Pologne (KRS)** | L'API officielle du KRS ne cherche que par numéro. Les numéros viennent du site (KRS ; NIP ou REGON convertis par la liste blanche TVA du ministère des Finances) ou d'une recherche web « nom KRS » (source tierce : niveau C au plus). Les noms des dirigeants sont masqués dans le KRS : seuls l'entreprise et la société mère sont comparées à la liste UE. La TVA (VIES) est vérifiée avec le NIP. |
| **Finlande (PRH)** | Recherche par nom dans l'API YTJ. Comptes : API ouverte `opendata-xbrl-api/v3` (`/financials` puis `/financial`). Le chiffre d'affaires et le résultat sont lus dans les membres `fi_MC:x673` et `fi_MC:x740` de la taxonomie finlandaise (repérés sur Convertwell : le résultat est le même au compte de résultat et au bilan). |
| **Hors France : adresse du site** | Un code postal du site différent du siège n'est pas une contradiction : les autres établissements ne sont pas consultables (signal non vérifié). |
| **Étape 3 : code CEDEX** | Erreur observée : le site de Rexel France affiche « 75838 Paris Cedex 17 », qui n'est pas le code postal d'un établissement → CONTRADICTOIRE à tort. Correction : le code CEDEX du registre est accepté, et une adresse CEDEX du site dans le même département que le siège n'est pas une contradiction. |
| **Assistant de correction** | Il lit les résultats de recherche en cache et les candidats du registre de l'étape 0 (sources numérotées). Sa proposition est gardée seulement si la citation existe mot pour mot dans la source citée et contient le nom ou le site proposé. Il ne crée rien : l'acheteur lance la demande corrigée (action `correction` dans `actions_acheteur` de l'ancienne évaluation). |
| **LLM : 429** | Avant un nouvel essai, on attend le temps indiqué par le fournisseur (`retry-after`, ou `x-ratelimit-reset-tokens` chez Groq), au moins 8 s. |
| **Command Code (02/12/2026)** | API compatible OpenAI (`/provider/v1/chat/completions`), id `deepseek/deepseek-v4.1-flash` vérifié dans la liste publique `/provider/v1/models`. Le modèle renvoie son raisonnement dans un champ à part (`reasoning_content`) : seul `content` est lu (les balises `<think>` et ```` ```json ```` sont aussi retirées). L'option `reasoning_effort` n'est envoyée qu'à Groq. Même logique pour les deux fournisseurs : JSON validé par Pydantic, un seul nouvel essai, attente sur 429, cache, `traces_llm`. Coût réel calculé avec les prix publics de Command Code hors heures de pointe : 0,15 $ (entrée), 0,60 $ (sortie), 0,003 $ (entrée lue en cache) par million de jetons ; les prix doublent de 01 h à 04 h et de 06 h à 10 h UTC en semaine (non pris en compte). Débit : 5 requêtes par seconde au plus. |
| **Étape 4 : choix du code CPV (02/12/2026)** | Erreur observée : le code le plus proche de « variateur de vitesse » était « Limiteurs de vitesse ». Correction : les 10 codes les plus proches (pgvector), puis un seul appel LLM groupé (produit + familles du site) choisit un code par texte ; la règle `choix_cpv` garde ce code seulement s'il est dans la liste. Le choix n'est pas une citation : il n'est pas un fait, seulement une étape de la recherche ; le code gardé pour chaque texte (ou « aucun ») est affiché dans les indicateurs. Pour « variateur de vitesse », DeepSeek répond « aucun » (aucun des 10 libellés ne convient) → INFORMATION INSUFFISANTE au lieu d'un faux code. |
| **Étape 6 : rattachement au groupe (02/12/2026)** | Erreur observée : une amende visant le groupe Rexel n'était pas rattachée à Rexel France (listée parmi les homonymes possibles, sans alerte). Nouveau cas : le nom cité est celui d'une société mère (GLEIF) ou le nom de l'entité sans « France » (« Rexel »), et l'article ne donne pas le SIREN de l'entité → « rattaché au groupe », alerte À EXAMINER (règle R6.7), statut jamais NON SATISFAIT. Le filtre avant le LLM garde aussi les articles qui ne citent que le nom du groupe. Un article qui donne un autre SIREN reste écarté. |
| **Tests sur PostgreSQL (02/12/2026)** | Le port de la base est ouvert seulement sur la machine (`127.0.0.1:5433`, car le 5432 peut être pris). Les tests marqués « postgres » utilisent une base à part, `supplier_test`, créée si besoin : la base de l'application n'est jamais touchée (les actions des acheteurs ne peuvent pas être effacées). Sans serveur, ils sont ignorés. |
| **Smoke test (02/12/2026)** | `GET /sante` vérifie aussi la base (`SELECT 1`) : 503 si elle ne répond pas. Script `outils/smoke.ps1` (Windows PowerShell, comme la machine de développement) : `docker compose up -d --build`, attente de `/sante`, `pytest -m "smoke or postgres"`, `npm run build`. |
| **Étape 0 : registre FR, recherches secondaires (02/12/2026)** | Erreur observée sur ABB : un site tiers belge donnait le code postal « 1170 » ; la recherche « nom légal + code postal » répondait HTTP 400 et toute la recherche était perdue (NON VÉRIFIABLE à tort). Seuls les codes postaux français (5 chiffres) sont envoyés, et l'échec d'une recherche secondaire (nom légal + code postal, SIREN lu sur un site) devient une note au lieu d'effacer les candidats. |
| **Délai du LLM (02/12/2026)** | Délai de lecture de 120 s pour les sources LLM (25 s pour les autres). Erreur observée : le choix CPV groupé de DeepSeek (8 familles × 10 codes) était coupé à 25 s (ReadTimeout) → INFORMATION INSUFFISANTE, ou réussite après plusieurs essais (étape 4 d'Etngroup : 166 s). |
| **Raisonnement de l'assistant (02/12/2026, demande de l'utilisateur)** | La consigne de l'assistant (version `assistant-v2`) demande trois temps, dans l'ordre des clés JSON : `reflexion` (il réfléchit d'abord : pourquoi la demande ne suffit pas, quelles sources garder ou écarter), puis la proposition, puis `resume` (2 à 4 phrases pour l'acheteur). L'écran affiche le résumé, et la réflexion complète dans un bloc dépliable, avec la mention « explication, non vérifiée ». Ce texte ne change ni la proposition ni sa vérification ; il est gardé aussi quand la proposition est rejetée. Le raisonnement interne de DeepSeek (`reasoning_content`) reste ignoré. |
| **Étape 6 : Safety Gate lu par le LLM (02/12/2026)** | Erreur observée sur « Orange » : 3 alertes Safety Gate (hochet orange et vert, projectiles à ventouse orange, poisson orange) étaient rattachées à la société Orange, car une alerte était gardée dès que le nom était trouvé dans le texte. Désormais, les alertes qui contiennent le nom passent par le LLM, le vérificateur et `rattacher()`, comme la presse (au plus 10). Consigne `e6-v2` : nom d'entreprise seulement pour une entreprise ; nouveaux champs `marque` et `fabricant`. Règle : fabricant = nom d'entreprise ; marque ou fabricant identique au nom → rattaché « à vérifier ». Les 3 parcours enregistrés ont été réenregistrés (nouvelle clé du cache LLM). |
| **Preuve sur chaque ligne (02/12/2026, demande de l'utilisateur)** | Chaque indicateur, alerte, candidat, correspondance, événement et fait porte une `Preuve` (voir § 7), affichée dans une colonne « Source ». **Ouvrir** : page d'origine + fragment de texte `#:~:text=…` construit avec le **passage original** retrouvé dans le texte enregistré (le vérificateur sait le retrouver malgré les espaces et les apostrophes) ; plus de 8 mots → forme « début,fin » (4 premiers et 4 derniers mots) ; « - », « , » et « & » encodés. **Copie enregistrée** : `GET /sources/{id}?citation=…&champ=…` renvoie le texte à afficher et la partie surlignée : JSON indenté (ligne du champ), texte extrait d'une page (jamais le HTML), texte d'un article rangé dans un champ JSON, ligne d'un CSV (liste UE : `Entity_LogicalId=…` ; RappelConso : la fiche), membre iXBRL cherché dans le XML brut (`fi_MC:x673`, `fi_MC:x740`). **Liens officiels gardés seulement après vérification (HTTP 200)** : API Recherche d'entreprises (France), fiche YTJ (Finlande), API KRS (Pologne), annonce BODACC (`url_complete`), formulaire VIES (« refaire la vérification »), RDAP, GLEIF. La fiche annuaire-entreprises.data.gouv.fr **n'est pas utilisée** : elle refuse les vérifications automatiques (HTTP 403, protection anti-robot). La liste UE n'a pas de page par entrée : copie enregistrée seulement. VIES répond avec le champ `isValid` (le champ `valid` n'est pas toujours là) : on prend celui qui existe. Une ligne « rien trouvé » (INFORMATION INSUFFISANTE) renvoie aux copies des sources consultées par l'étape. Les étapes 0, 1, 2 et 6 ont maintenant elles aussi un tableau de lignes. |
| **Nom trop court pour le registre français (02/12/2026)** | L'API Recherche d'entreprises refuse certains noms courts : HTTP 400 « 3 caractères minimum pour les termes de la requête » (cas réel : « ST »). Ce n'est pas une panne : « ce qui manque » dit « nom trop court pour le registre (3 lettres minimum par mot) : tapez le nom légal complet, par exemple STMicroelectronics au lieu de ST ». Solution retenue : reconnaître ce HTTP 400 (le client HTTP garde le début de la réponse d'erreur). Pas de vérification avant l'appel : l'API accepte « Rexel SA » ou « Électrotechnique de Normandie », qui ont des mots de moins de 3 lettres. La recherche et le statut ne changent pas (la règle actuelle s'applique). |
| **Nom trop court → INTROUVABLE et arrêt (règle R0.5, 02/12/2026)** | Cas réel (évaluation n° 33, « st », FR) : le registre refusait le nom, ce refus comptait comme « registre non accessible », et un site sans rapport (abbreviationfinder.org) comptait comme une trace → NON VÉRIFIABLE → « Favorable avec réserves ». Désormais `statut_etape0(..., nom_trop_court=True)` donne **INTROUVABLE (R0.5)** quand aucun candidat n'est trouvé, même avec une trace. Le contrôle d'entrée existant fait ARRÊT et affiche la raison : « nom trop court pour le registre (3 lettres minimum par mot) : corrigez la demande avec le nom légal complet, par exemple STMicroelectronics au lieu de ST ». Le registre est compté comme accessible (« registre officiel du pays non accessible » n'est plus affiché). Nouvelle règle R0.5 plutôt qu'une variante de R0.4 : la raison et ce qui manque sont différents. Aucune nouvelle pause : l'acheteur passe par « Corriger la demande ». Pays sans registre (ex. Moore Automation, CN) : R0.3 inchangée. |
| **Libellés NAF** | Fichier officiel de l'INSEE (NAF rév. 2), versionné dans `app/donnees`. |

### À revoir plus tard
- ~~Distinguer « VIES indisponible » (panne) de « non valide ».~~ Fait pendant le code (erreurs de service = panne).
- Plusieurs sites avec le même SIREN ; site français sans mentions légales.
- Changements récents au BODACC (dirigeant, adresse) ; cohérence du code NAF.
- Preuves : ajouter la fiche annuaire-entreprises.data.gouv.fr comme lien officiel pour la France, après une vérification dans un vrai navigateur (refusée aux vérifications automatiques). Le surlignage `#:~:text=` dépend du navigateur (Chrome, Edge, Safari ; Firefox récent) : sinon la page s'ouvre en haut.
- Une trace web peut venir d'un site sans rapport avec l'entreprise (ex. abbreviationfinder.org pour « st ») : vérifier que la trace parle bien de l'entreprise.
- Étape 0 NON VÉRIFIABLE : le site retenu est le premier qui cite le nom, même s'il n'est pas celui de l'entreprise (« ENSTA Paris » sans site → destination-paris-saclay.com, l'office du tourisme ; nom légal et adresse lus sur ce site).
- Recherche CPV : le bon code peut manquer dans les 10 plus proches (pour « variateur de vitesse », ni « Convertisseurs » ni « Convertisseur de fréquence » n'y sont) : modèle d'embeddings plus grand, ou libellés anglais.
- Distributeur agréé par la marque, intermédiaires.
- Ancienneté des événements négatifs (plus de 5 ans) ; Judilibre ; homonymes dans les rappels.
- RappelConso compare la marque exactement, sans le LLM : une marque homonyme du fournisseur (une marque « Orange » d'un autre fabricant) reste possible, signalée À EXAMINER.
- « Je ne sais pas » à l'étape 2 : renvoi au responsable conformité.
- Seuils (rapidfuzz 85, 12 mois, 20 %) : à ajuster avec les actions des acheteurs.
