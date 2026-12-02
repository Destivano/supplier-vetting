"""Génère le dessin d'architecture complet (architecture/etape0_synthese.json).

Usage (depuis architecture/outils) :
    python generer_dessin.py ../etape0_synthese.json

Le fichier produit s'ouvre avec le bouton « Ouvrir… » de architecture/lab-architecture-supplier.html.

Conventions :
- N(id, type, label, phase, x, y, w, h, notes) ajoute une brique ; E(de, vers, donnee, kind, label, both, points) ajoute une flèche.
- Les types de briques, les phases et les données (« reponse_brute », « faits_verifies »…) sont ceux du lab.
- DY décale tout le dessin vers le bas : les coordonnées y écrites ici sont donc « avant décalage ».
- Dans les notes, « \\n » est un retour à la ligne.
- Après une modification, vérifier dans le lab avec verifier_dessin.js (aucune flèche ne traverse une brique,
  aucune étiquette ne chevauche une autre étiquette ou une flèche).
"""
import json, sys

OUT = sys.argv[1]
nodes, edges = [], []
DY = 300

def N(id, type, label, phase, x, y, w=176, h=62, notes=""):
    nodes.append(dict(id=id, type=type, label=label, phase=phase, x=x, y=y + DY, w=w, h=h, notes=notes, groupId=""))

order = [0]
def E(f, t, data, kind="donnees", label="", both=False, points=None, curve=False, o=True):
    if o:
        order[0] += 1
    edges.append(dict(id="e%d" % (len(edges) + 1), **{"from": f}, to=t, data=data, label=label, kind=kind,
                      both=both, order=order[0] if o else 0, points=[{"x": a, "y": b + DY} for a, b in (points or [])], curve=curve))

# ---------------- Zones ----------------
N("z_entree", "zone", "Entrée · demande, pauses et suite de l'évaluation", "entree", 40, 40, 1345, 260)
N("z_e0", "zone", "Étape 0 · Identifier l'entreprise (de quelle entreprise exacte parle-t-on ?)", "e0", 40, 360, 970, 1180)
N("z_stock", "zone", "Stockage (PostgreSQL) et traces", "stock", 1050, 360, 380, 1000)
N("z_e1", "zone", "Étape 1 · Existence légale (l'entreprise fonctionne-t-elle aujourd'hui ?)", "e1", 1470, 360, 820, 760)

# ---------------- Entrée ----------------
N("acheteur", "acheteur", "Acheteur", "entree", 60, 90,
  notes="Saisit la demande : nom du fournisseur et pays. Facultatif : type de produit recherché (ex. « variateur de vitesse 15 kW »), montant de la commande (ex. 200 000 €), site web si connu.")
N("ui", "ui", "Interface web", "entree", 390, 90,
  notes="Nouvelle évaluation : le formulaire (nom, pays, site, type de produit, montant).\n"
  "Suivi : la frise des étapes 0 à 6, l'une sous l'autre, mise à jour toutes les 2 secondes. Chaque ligne dit son état : en attente, « en cours… », finie (avec le statut), en pause, non lancée. Une étape en cours a en plus un reflet qui la balaie de gauche à droite (pas d'animation si l'utilisateur réduit les animations). Les étapes 3, 4 et 6 peuvent être en cours en même temps.")
N("api", "api", "API (FastAPI)", "entree", 820, 90,
  notes="POST /evaluations : nouvelle demande.\nPOST /evaluations/{id}/choix : réponse de l'acheteur pendant une pause.")
N("orch", "orchestrateur", "Orchestrateur (machine d'états)", "entree", 1130, 80, 200, 100, notes=
  "Fait avancer l'évaluation et enregistre son état dans la table evaluations.\n"
  "Il ne calcule pas lui-même ARRÊT / PAUSE / CONTINUER : après les étapes 0, 1 et 2, il envoie les résultats au contrôle d'entrée et applique sa décision.\n\n"
  "Après l'étape 0 :\n"
  "- IDENTIFIÉ → lance l'étape 1 avec l'EntiteRetenue (SIREN + autres identifiants officiels).\n"
  "- AMBIGU → PAUSE : montre les candidats, l'acheteur choisit, puis reprise.\n"
  "- NON VÉRIFIABLE → continue, mais aucun statut ne pourra dépasser DÉCLARÉ (plafond).\n"
  "- INTROUVABLE → ARRÊT, la raison (règle + ce qui manque) est affichée.\n"
  "- Source en panne → ce n'est pas un fait sur le fournisseur : nouvel essai plus tard, ou réponse en cache avec sa date, ou message « registre indisponible ».\n\n"
  "Après l'étape 1 :\n"
  "- VÉRIFIÉ (active, aucune procédure) → lance l'étape 2.\n"
  "- NON SATISFAIT (cessée) → ARRÊT, la raison est affichée.\n"
  "- VÉRIFIÉ + alerte À EXAMINER (redressement) → PAUSE : l'acheteur décide s'il continue.\n\n"
  "Après l'étape 2 :\n"
  "- VÉRIFIÉ (aucune correspondance) → lance les étapes 3 à 6 (voir plus bas).\n"
  "- À EXAMINER (correspondance possible) → PAUSE : « Est-ce la même personne ? ».\n"
  "- Réponse de l'acheteur → enregistrée dans actions_acheteur, puis renvoyée au moteur de règles de l'étape 2, qui donne le statut final.\n"
  "- NON SATISFAIT (même personne) → ARRÊT. L'acheteur ne peut pas passer outre : c'est une interdiction légale.\n\n"
  "Étapes 3 à 6 (jamais de pause ni d'arrêt) :\n"
  "- dès que le contrôle d'entrée dit CONTINUER après l'étape 2, l'orchestrateur passe la main au lanceur parallèle et attend ses 4 résultats.\n"
  
  "- chaque statut va dans la synthèse finale. NON SATISFAIT à l'étape 5 (montant > chiffre d'affaires) n'est pas un refus ; un événement négatif (étape 6) n'est pas une interdiction légale (≠ sanction de l'étape 2).\n"
  "- une étape en panne n'arrête pas les autres : son statut est INFORMATION INSUFFISANTE.\n\n"
  "Fin : quand les étapes 3 à 6 sont toutes finies, ou après un ARRÊT, lance la synthèse (zone « Fin »). L'état passe à « en attente de décision ».\n"
  "Les points À EXAMINER, CONTRADICTOIRE et NON SATISFAIT sont examinés par l'acheteur à la fin ; leur statut ne change jamais.")
N("acheteurP", "acheteur", "Acheteur · choisit, confirme ou donne son accord", "entree", 60, 200)
N("uiP", "ui", "Interface · écran de pause ou d'arrêt", "entree", 390, 200,
  notes="Montre le statut, la règle, les preuves et la date de chaque source.\nPAUSE : liste des candidats (AMBIGU) ou alerte (redressement) + boutons.\nARRÊT : la raison du stop.\n\n"
  "Sanctions (étape 2) : les deux noms côte à côte, dates de naissance, nationalité, alias, référence du règlement et date de la liste. Pas de score.\n"
  "Boutons : « C'est la même personne » / « Ce n'est pas la même personne » / « Je ne sais pas » + commentaire facultatif.")

# ---------------- Étape 0 ----------------
N("norm0", "normaliseur", "Normaliseur de noms", "e0", 700, 400)
N("http0", "fetcher", "Client HTTP + cache", "e0", 360, 520, notes=
  "1. Regarde d'abord sources_cache : si la réponse existe et n'est pas trop ancienne (durées dans sources_cache), on la relit sans rappeler l'API.\n"
  "2. Sinon, il appelle la source et enregistre la réponse brute (URL, date, statut HTTP, hash).\n\n"
  "Codes de réponse :\n"
  "- 200 → réponse normale, transmise.\n"
  "- 404 « aucun résultat » → ce n'est PAS une panne : c'est un fait (0 candidat), il continue vers la résolution et les règles.\n"
  "- 429 / 503 / délai dépassé → nouvelles tentatives avec une attente qui augmente (Retry-After). Si ça échoue encore : panne → orchestrateur.\n"
  "- 401 (clé refusée) → alerte à l'administrateur, pas à l'acheteur.\n\n"
  "Limite de débit par source (ex. environ 7 requêtes par seconde pour l'API Recherche d'entreprises) : les requêtes en trop attendent leur tour au lieu d'échouer.\nLe même client sert à toutes les étapes : mêmes règles de cache, d'essais et de débit.")
N("fr0", "src_fr", "API Recherche d'entreprises (FR)", "e0", 70, 420)
N("krs0", "src_krs", "API KRS (PL)", "e0", 70, 510)
N("prh0", "src_prh", "API PRH (FI)", "e0", 70, 600)
N("gleif0", "src_gleif", "GLEIF (LEI)", "e0", 70, 690)
N("site0", "src_site", "Site du fournisseur (moteur de recherche + mentions légales)", "e0", 70, 780, notes=
  "Comment le site est choisi (l'acheteur ne donne que le nom et le pays) :\n"
  "1. Recherche « nom » et « nom + pays », 5 premiers résultats.\n"
  "2. On écarte les annuaires et places de marché (liste fixe : societe.com, pappers.fr, kompass, LinkedIn, Facebook…).\n"
  "3. Pour chaque site restant, le LLM extrait le SIREN des mentions légales, le vérificateur contrôle la citation.\n"
  "4. On garde les sites dont le SIREN est celui du registre. Plusieurs → le domaine le plus ancien (signal pour l'étape 3, plus tard). Aucun → on continue avec le registre seul.\n"
  "À ajouter au dessin plus tard : la brique « moteur de recherche ».")
N("txt0", "extract_html", "Extracteur de texte", "e0", 400, 660)
N("llm0", "llm", "LLM extracteur", "e0", 400, 790,
  notes="Lit le texte du site et renvoie des faits {champ, valeur, citation exacte, url} : SIREN, nom légal, adresse, TVA… Il ne donne jamais de statut.\n\n"
  "Avant chaque appel : si le même texte (hash du TextePage) a déjà été lu avec la même version du prompt et le même modèle, on reprend les faits déjà enregistrés, sans nouvel appel.\n"
  "Le LLM reçoit le texte nettoyé (sans menus ni pied de page), jamais le HTML.")
N("ver0", "verif", "Vérificateur de citation", "e0", 400, 920,
  notes="Garde seulement les faits dont la citation existe mot pour mot dans le TextePage. Les autres sont rejetés et comptés.")
N("std0", "stdnum", "python-stdnum", "e0", 720, 920,
  notes="Vérifie le chiffre de contrôle du SIREN lu sur le site ET du SIREN donné par le registre. Un SIREN au chiffre de contrôle faux ne peut pas servir de preuve.")
N("res0", "resolveur", "Résolution d'entité (niveaux A–D)", "e0", 700, 1040,
  notes="Compare les candidats du registre aux faits vérifiés du site (nom, adresse, numéro) et donne un niveau de preuve A–D à chaque candidat.")
N("rg0", "regles", "Moteur de règles · étape 0", "e0", 700, 1210, notes=
  "Règles :\n"
  "- un seul candidat de niveau A/B → IDENTIFIÉ\n"
  "- plusieurs candidats possibles (ex. Rexel) → AMBIGU\n"
  "- une trace mais aucune preuve officielle (registre étranger non accessible, SIREN au chiffre de contrôle faux) → NON VÉRIFIABLE\n"
  "- le registre refuse le nom, trop court (3 lettres minimum par mot, ex. « ST ») → INTROUVABLE (R0.5), même avec une trace web : corriger la demande avec le nom légal complet\n"
  "- aucun candidat dans aucune source (réponse « 0 résultat ») → INTROUVABLE\n\n"
  "Le ResultatEtape contient : statut, code de la règle (R0.x), faits utilisés, ce qui manque, sources et dates. "
  "C'est lui qui explique le statut à l'acheteur : pas besoin d'un LLM pour l'expliquer.")
# cas de l'étape 0
N("c0_ok", "note", "IDENTIFIÉ → l'orchestrateur lance l'étape 1", "e0", 60, 1345, 220, 80)
N("c0_amb", "note", "AMBIGU (ex. Rexel) → PAUSE : l'acheteur choisit parmi les candidats", "e0", 300, 1345, 220, 80)
N("c0_nv", "note", "NON VÉRIFIABLE → on continue, plafond DÉCLARÉ pour toute la suite", "e0", 540, 1345, 220, 80)
N("c0_int", "note", "INTROUVABLE (ou nom trop court) → ARRÊT, raison affichée", "e0", 780, 1345, 210, 80)
N("c0_panne", "note", "Panne (429/503/délai) → nouveaux essais, puis cache daté ou « registre indisponible ». 404 = 0 résultat, pas une panne.", "e0", 60, 1440, 460, 80)
N("c0_401", "note", "401 (clé d'API refusée) → alerte à l'administrateur : toutes les évaluations sont touchées.", "e0", 540, 1440, 450, 80)

# ---------------- Stockage ----------------
N("db_eval", "db_eval", "Table evaluations", "stock", 1150, 400,
  notes="Écrite par l'orchestrateur : demande, état courant (identification, en_pause, existence, arret…), entité retenue.")
N("db_cache", "db_cache", "Table sources_cache", "stock", 1150, 520,
  notes="Réponses brutes de toutes les sources : URL, date de collecte, statut HTTP, hash.\n"
  "Clé : source + requête normalisée (SIREN, domaine, texte de la requête…). La table est partagée par toutes les évaluations et tous les acheteurs : si deux acheteurs évaluent Rexel le même jour, l'API n'est appelée qu'une fois.\n\n"
  "Durée de validité (vérifiée à chaque lecture) :\n"
  "- 24 h : registres (FR, KRS, PRH), BODACC, VIES, liste UE des sanctions, RappelConso\n"
  "- 7 jours : moteur de recherche et articles, Safety Gate, GLEIF\n"
  "- 30 jours : pages du site, RDAP, comptes annuels (PRH iXBRL)\n"
  "- sans limite : nomenclature CPV (fixe)\n"
  "Trop ancienne → nouvel appel. Nouvel appel en panne → on garde l'ancienne réponse et on affiche sa date.\n"
  "On n'enregistre jamais une panne (429, 503, délai). Un 404 « aucun résultat » est enregistré : c'est un fait.")
N("db_traces", "langfuse", "Traces LLM", "stock", 1150, 700,
  notes="Chaque appel LLM : modèle, version du prompt, jetons en entrée et en sortie, coût, durée. Sert à calculer le coût et le temps par évaluation, demandés dans l'énoncé.")
N("db_preuves", "db_preuves", "Tables preuves et faits", "stock", 1150, 840,
  notes="Chaque fait vérifié garde : valeur, citation, url, date, hash du texte de la page, version du prompt, modèle.\n"
  "Sert aussi de cache pour le LLM : même texte + même prompt + même modèle → pas de nouvel appel.")
N("db_actions", "db_actions", "Table actions_acheteur (ajout seulement)", "stock", 1150, 1000,
  notes="Une ligne par décision de l'acheteur, jamais modifiée ni effacée : c'est la piste d'audit.\n"
  "Contient : id de l'acheteur, date et heure, étape, ce qui était affiché (ex. id de l'entrée de la liste UE + date de la liste), la réponse, le commentaire.\n"
  "Exemple : « pas la même personne : né en 1985, la personne de la liste est née en 1962 ».\n\n"
  "Fin de l'évaluation : chaque « J'ai examiné », puis la décision (Valider / Refuser / Modifier) avec le projet proposé et la version des règles. C'est cette table qui mesure la qualité de l'outil.")
N("db_res", "db_resultats", "Table resultats_etapes", "stock", 1150, 1280,
  notes="Un ResultatEtape par étape : statut, règle, faits, ce qui manque, alertes, version des règles.")

# ---------------- Étape 1 ----------------
N("http1", "fetcher", "Client HTTP + cache", "e1", 1530, 520, notes=
  "Avec le SIREN, plus besoin de chercher par nom ni de normaliser.\n"
  "1. Relit dans sources_cache la réponse SIRENE de l'étape 0 : elle contient déjà l'état administratif (A = active, C = cessée). Pas de nouvel appel.\n"
  "2. Appelle le BODACC avec le SIREN : procédures collectives (redressement, liquidation).\n"
  "3. Rappelle l'API Recherche d'entreprises seulement si la réponse en cache a plus de 24 h (en pratique jamais : l'étape 0 vient de l'appeler).")
N("fr1", "src_fr", "API Recherche d'entreprises (FR) · seulement si le cache a plus de 24 h", "e1", 1990, 430, 220, 72)
N("bod1", "src_bodacc", "BODACC (procédures collectives)", "e1", 1990, 600, 220, 62)
N("rg1", "regles", "Moteur de règles · étape 1 (sans LLM)", "e1", 1530, 700, notes=
  "Pas de LLM : les données sont déjà des champs (etatAdministratif, familleavis, jugement).\n"
  "- active + aucune procédure → VÉRIFIÉ\n"
  "- cessée → NON SATISFAIT\n"
  "- liquidation judiciaire en cours → NON SATISFAIT (comme une entreprise cessée)\n"
  "- active + redressement judiciaire → VÉRIFIÉ + alerte À EXAMINER\n"
  "- étape 0 NON VÉRIFIABLE → au mieux DÉCLARÉ\n"
  "- le site répond (il semble actif) mais le registre dit « cessée » → le registre fait foi")
N("c1_ok", "note", "Active, aucune procédure → VÉRIFIÉ → l'orchestrateur lance l'étape 2", "e1", 1540, 840, 340, 70)
N("c1_ces", "note", "Cessée → NON SATISFAIT → ARRÊT, la raison est affichée", "e1", 1900, 840, 340, 70)
N("c1_red", "note", "Active + redressement → VÉRIFIÉ + alerte À EXAMINER → PAUSE : l'acheteur décide", "e1", 1540, 925, 340, 70)
N("c1_nv", "note", "Étape 0 NON VÉRIFIABLE → au mieux DÉCLARÉ", "e1", 1900, 925, 340, 70)
N("c1_site", "note", "Site « actif » mais registre « cessée » → le registre fait foi", "e1", 1540, 1010, 340, 70)
N("c1_liq", "note", "Liquidation judiciaire en cours → NON SATISFAIT → ARRÊT (comme cessée)", "e1", 1900, 1010, 340, 70)

# ---------------- Flèches : entrée et étape 0 ----------------
E("acheteur", "ui", "demande")
E("ui", "api", "demande", "requete", points=[(690, 121)])
E("api", "orch", "demande")
E("orch", "norm0", "demande")
E("norm0", "http0", "requete_registre", "requete")
E("http0", "db_cache", "reponse_brute", label="Cache : lu avant l'appel, écrit après", both=True)
for s in ["fr0", "krs0", "prh0", "gleif0"]:
    E("http0", s, "reponse_brute", "requete", both=True)
E("http0", "site0", "reponse_brute", "requete", label="Page HTML", both=True, points=[(290, 600), (290, 811)])
E("http0", "txt0", "reponse_brute", label="HTML du site")
E("txt0", "llm0", "page_texte")
E("txt0", "ver0", "page_texte", points=[(350, 691), (350, 951)])
E("llm0", "ver0", "faits")
E("llm0", "db_traces", "trace", "support")
E("ver0", "db_preuves", "faits_verifies", points=[(620, 880)])
E("ver0", "std0", "faits_verifies", label="SIREN du site")
E("http0", "std0", "reponse_brute", label="SIREN du registre", points=[(640, 600)])
E("http0", "res0", "candidats", points=[(625, 615), (625, 1071)])
E("std0", "res0", "validation", "support")
E("ver0", "res0", "faits_verifies")
E("res0", "rg0", "candidats", label="Candidats notés A–D")
E("rg0", "db_res", "resultat_etape", label="ResultatEtape : statut, règle, faits, manque")
E("rg0", "orch", "entite", label="EntiteRetenue + statut",
  points=[(788, 1300), (1030, 1300), (1030, 315), (1180, 315)])
E("orch", "db_eval", "etat")
E("http0", "orch", "autre", "support", label="Panne : 429/503/délai après essais",
  points=[(448, 338), (1280, 338)])
# pause / arrêt
E("orch", "uiP", "resultat_etape", label="Pause ou arrêt : statut + raison")
E("uiP", "acheteurP", "candidats", label="Candidats ou alerte")
E("acheteurP", "uiP", "choix")
E("uiP", "api", "choix", "requete")
E("api", "orch", "choix", points=[(1000, 80)], curve=True)

# ---------------- Flèches : étape 1 ----------------
E("orch", "http1", "entite", label="EntiteRetenue (SIREN)", points=[(1618, 108)])
E("http1", "db_cache", "reponse_brute", label="SIRENE (étape 0)", both=True)
E("http1", "bod1", "reponse_brute", "requete", label="Annonces BODACC", both=True)
E("http1", "fr1", "reponse_brute", "requete", both=True)
E("http1", "rg1", "reponse_brute", label="État administratif + annonces BODACC")
E("rg1", "db_res", "resultat_etape", points=[(1495, 760), (1495, 1311)])
E("rg1", "orch", "resultat_etape", label="ResultatEtape : statut + alerte",
  points=[(1450, 731), (1450, 165)])
E("http1", "orch", "autre", "support", label="Panne après essais", points=[(1572, 140)])

# ---------------- Étape 2 ----------------
N("z_e2", "zone", "Étape 2 · Sanctions (l'entreprise, ses dirigeants ou sa société mère sont-ils sur une liste ?)", "e2", 2330, 360, 1000, 760)
N("http2", "fetcher", "Client HTTP + cache", "e2", 2370, 520, notes=
  "1. Télécharge la liste consolidée UE une fois par jour (un seul fichier) et la range dans sources_cache avec sa date. Si le téléchargement échoue, on garde la liste de la veille et on affiche sa date.\n"
  "2. Relit dans sources_cache les réponses de l'étape 0 : dirigeants (API Recherche d'entreprises : nom, prénoms, année de naissance, qualité) et société mère (GLEIF : parent direct et parent ultime).\n"
  "Pas de nouvel appel pour l'entreprise : tout est déjà en cache.")
N("san2", "src_sanctions", "Liste consolidée UE des sanctions financières", "e2", 2780, 520, 230, 62, notes=
  "Contient : noms, alias, date et lieu de naissance, nationalité, parfois un numéro de passeport, référence du règlement, date d'inscription. Presque jamais de SIREN : on compare donc des noms.")
N("norm2", "normaliseur", "Normaliseur de noms (mêmes règles des deux côtés)", "e2", 2370, 680, 176, 72, notes=
  "La même fonction pour les noms du fournisseur et pour les noms et alias de la liste : minuscules, sans accents ni ponctuation, sans formes juridiques (SAS, SARL, GmbH, Sp. z o.o., Oy), translittération (cyrillique → latin).\n"
  "La liste est normalisée une seule fois par jour, au téléchargement.")
N("cmp2", "matcher", "Comparateur de noms (rapidfuzz, seuil 85)", "e2", 2370, 830, notes=
  "Compare chaque nom (entreprise, chaque dirigeant, société mère) à chaque nom et alias de la liste. Ordre des mots ignoré.\n"
  "Garde les paires avec un score ≥ 85, avec les données de l'entrée (date de naissance, nationalité, règlement).\n"
  "Le score est enregistré mais jamais montré à l'acheteur. Seuil à ajuster plus tard avec les réponses des acheteurs.")
N("rg2", "regles", "Moteur de règles · étape 2 (sans LLM)", "e2", 2370, 980, notes=
  "Pas de LLM : noms, dates et nationalités sont déjà des champs.\n"
  "- aucune correspondance → VÉRIFIÉ, avec ce qui a été comparé, la liste et sa date\n"
  "- année de naissance du dirigeant ≠ année de l'entrée → correspondance écartée (raison gardée)\n"
  "- correspondance restante → À EXAMINER → pause\n"
  "Après la réponse de l'acheteur :\n"
  "- même personne → NON SATISFAIT\n"
  "- pas la même personne → VÉRIFIÉ + « écartée par l'acheteur X le … »\n"
  "- je ne sais pas → INFORMATION INSUFFISANTE\n"
  "- étape 0 NON VÉRIFIABLE → au mieux DÉCLARÉ")
c2 = [
  ("c2_ok", "Aucune correspondance → VÉRIFIÉ : « entreprise, 2 dirigeants, société mère ; liste UE du 29/11/2026 » → étape 3"),
  ("c2_an", "Année de naissance différente → correspondance écartée par la règle, raison gardée"),
  ("c2_pos", "Correspondance possible → À EXAMINER → PAUSE : « Est-ce la même personne ? »"),
  ("c2_meme", "« Même personne » → NON SATISFAIT → ARRÊT. Interdiction légale : pas de passage outre"),
  ("c2_pas", "« Pas la même personne » → VÉRIFIÉ + « écartée par l'acheteur X le … » → étape 3"),
  ("c2_nsp", "« Je ne sais pas » → INFORMATION INSUFFISANTE (à revoir : renvoi au responsable conformité)"),
  ("c2_nv", "Étape 0 NON VÉRIFIABLE → au mieux DÉCLARÉ"),
  ("c2_lim", "Limites : liste UE seulement (pas ONU, OFAC, Royaume-Uni) ; règle des 50 % non couverte"),
]
for i, (nid, txt) in enumerate(c2):
    N(nid, "note", txt, "e2", 2630 + 350 * (i % 2), 680 + 90 * (i // 2), 330, 76)

E("orch", "http2", "entite", label="EntiteRetenue (SIREN, LEI)", points=[(1290, 25), (2500, 25), (2500, 505)])
E("http2", "san2", "liste_sanctions", "requete", label="Téléchargement quotidien", both=True)
E("http2", "db_cache", "reponse_brute", label="Liste du jour, dirigeants, société mère (cache)", both=True,
  points=[(2420, 505), (2420, 345), (1380, 345), (1380, 551)])
E("http2", "norm2", "liste_sanctions", label="Noms du fournisseur + entrées de la liste")
E("norm2", "cmp2", "noms_normalises")
E("cmp2", "rg2", "correspondances", label="Correspondances ≥ 85")
E("rg2", "db_res", "resultat_etape", points=[(2458, 1160), (1238, 1160)])
E("rg2", "orch", "resultat_etape", label="ResultatEtape ⇄ réponse de l'acheteur (identité)", both=True,
  points=[(2310, 1011), (2310, 50), (1310, 50)])
E("orch", "db_actions", "action", label="ChoixAcheteur (qui, quoi, quand)", points=[(1410, 170), (1410, 1031)])

# ---------------- Étape 3 ----------------
N("z_e3", "zone", "Étape 3 · Signaux de fraude (ce que montre l'entreprise est-il cohérent avec les sources officielles ?)", "e3", 3370, 360, 1000, 760)
N("http3", "fetcher", "Client HTTP + cache", "e3", 3410, 520, notes=
  "1. Relit dans sources_cache la réponse du registre de l'étape 0 : date de création, liste des établissements (SIRET + adresse), code NAF.\n"
  "2. Appelle RDAP avec le domaine du site retenu : date de création du domaine (serveur de l'Afnic pour les .fr).\n"
  "3. Appelle VIES avec le numéro de TVA (calculé à partir du SIREN pour la France).\n"
  "Les réponses RDAP et VIES sont rangées dans sources_cache avec leur date.\n"
  "VIES « service indisponible » = panne, pas « non valide » (à revoir plus tard).")
N("rdap3", "src_rdap", "RDAP (date de création du domaine)", "e3", 3820, 430, 230, 62)
N("vies3", "src_vies", "VIES (numéro de TVA UE)", "e3", 3820, 600, 230, 62)
N("rg3", "regles", "Moteur de règles · étape 3 (sans LLM)", "e3", 3410, 700, notes=
  "Pas de LLM : il relit les faits vérifiés du site (étape 0) et compare avec les champs des sources.\n"
  "- SIREN du site ≠ SIREN du registre → CONTRADICTOIRE\n"
  "- code postal + commune du site ≠ ceux de TOUS les établissements (SIRET) → CONTRADICTOIRE\n"
  "- domaine de moins de 12 mois et entreprise de plus de 3 ans → À EXAMINER\n"
  "- TVA « non valide » dans VIES → À EXAMINER\n"
  "- entreprise créée il y a moins de 12 mois → À EXAMINER\n\n"
  "Statut de l'étape (un seul résultat qui liste tous les signaux) :\n"
  "- au moins un CONTRADICTOIRE → CONTRADICTOIRE\n"
  "- sinon au moins un À EXAMINER → VÉRIFIÉ + alerte À EXAMINER\n"
  "- sinon → VÉRIFIÉ\n"
  "- aucun site trouvé → signaux du site : INFORMATION INSUFFISANTE\n"
  "- étape 0 NON VÉRIFIABLE → au mieux DÉCLARÉ\n\n"
  "Affiche toujours : site retenu + date de création du domaine, code NAF et son libellé (sans règle : l'acheteur juge).")
c3 = [
  ("c3_ok", "Aucun signal → VÉRIFIÉ : « 5 contrôles sans signal ; site cablesmartin.fr, domaine créé en 2003 »"),
  ("c3_siren", "SIREN du site ≠ registre → CONTRADICTOIRE, les deux numéros sont affichés"),
  ("c3_adr", "Adresse du site sans établissement correspondant → CONTRADICTOIRE (usine ≠ siège n'est pas une contradiction)"),
  ("c3_dom", "Domaine < 12 mois pour une entreprise > 3 ans → À EXAMINER (ex. faux site cables-martin-industrie.fr)"),
  ("c3_tva", "TVA « non valide » dans VIES → À EXAMINER"),
  ("c3_jeune", "Entreprise créée il y a moins de 12 mois → À EXAMINER"),
  ("c3_pause", "Pas de pause : les signaux vont dans la synthèse finale, l'acheteur juge à la fin. Jamais de refus automatique"),
  ("c3_tard", "Plus tard : site FR sans mentions légales, plusieurs sites avec le même SIREN, changements BODACC, code NAF, panne VIES"),
]
for i, (nid, txt) in enumerate(c3):
    N(nid, "note", txt, "e3", 3650 + 350 * (i % 2), 700 + 90 * (i // 2), 330, 76)

E("lanc", "http3", "entite", label="EntiteRetenue + site retenu", points=[(2300, 10), (3540, 10), (3540, 505)])
E("http3", "db_cache", "reponse_brute", label="Registre, RDAP, VIES", both=True,
  points=[(3500, 505), (3500, 320), (1334, 320), (1334, 505)])
E("http3", "rdap3", "reponse_brute", "requete", label="Date du domaine", both=True)
E("http3", "vies3", "reponse_brute", "requete", label="TVA valide ?", both=True)
E("http3", "rg3", "reponse_brute", label="Création, établissements, domaine, TVA")
E("db_preuves", "rg3", "faits_verifies", label="Faits vérifiés du site (SIREN, adresse)",
  points=[(1340, 871), (1340, 1180), (3540, 1180), (3540, 780)])
E("rg3", "db_res", "resultat_etape", points=[(3460, 780), (3460, 1200), (1290, 1200), (1290, 1265)])
E("rg3", "lanc", "resultat_etape", label="ResultatEtape : statut + signaux",
  points=[(3350, 731), (3350, 65), (2445, 65)])

# ---------------- Étape 4 ----------------
N("z_e4", "zone", "Étape 4 · Type et produits (fabricant, distributeur ou intermédiaire ? vend-il le produit recherché ?)", "e4", 4410, 360, 1390, 790)
N("http4", "fetcher", "Client HTTP + cache", "e4", 4490, 520, notes=
  "1. Relit dans sources_cache le code NAF du registre (étape 0).\n"
  "2. Télécharge les pages utiles du site retenu : accueil, « qui sommes-nous », produits / catalogue. Elles sont rangées dans sources_cache avec leur date.\n"
  "3. Charge une seule fois la nomenclature CPV (codes + libellés) pour la recherche CPV.\n"
  "4. Transmet le produit recherché par l'acheteur, s'il l'a donné.\n"
  "Les pages sont téléchargées une seule fois : l'étape 5 utilise les faits extraits ici.")
N("site4", "src_site", "Site du fournisseur (accueil, à propos, produits)", "e4", 5000, 410, 220, 62)
N("cpvl4", "src_cpv", "Nomenclature CPV (liste UE, chargée une fois)", "e4", 5000, 520, 220, 62)
N("txt4", "extract_html", "Extracteur de texte", "e4", 4490, 650)
N("llm4", "llm", "LLM extracteur", "e4", 4490, 780,
  notes="Lit le texte des pages et renvoie des faits {champ, valeur, citation exacte, url} :\n"
  "- type déclaré : « fabricant », « distributeur », « revendeur »…\n"
  "- familles de produits : « convertisseurs de fréquence », « disjoncteurs »…\n"
  "- pour l'étape 5 : effectif déclaré, chiffre d'affaires déclaré, surface de l'usine, certifications (« certifié ISO 9001 »)\n"
  "Un seul appel par page pour les étapes 4 et 5 : l'étape 5 ne relit pas les pages. Même cache LLM qu'à l'étape 0. Il ne donne jamais de statut.")
N("ver4", "verif", "Vérificateur de citation", "e4", 4490, 910,
  notes="Relit le texte de la page (TextePage) et garde seulement les faits dont la citation existe mot pour mot.")
N("cpv4", "cpv_search", "Recherche CPV (embeddings + pgvector)", "e4", 5000, 680, 220, 62, notes=
  "Donne un code CPV :\n"
  "- à chaque famille de produits vérifiée du site ;\n"
  "- au produit recherché par l'acheteur (s'il l'a donné).\n"
  "1. Elle garde les 10 codes les plus proches par le sens (pgvector).\n"
  "2. Un seul appel LLM groupé (produit + familles) choisit UN code dans la liste de chaque texte, ou aucun.\n"
  "3. La règle vérifie que le code choisi est dans la liste ; sinon INFORMATION INSUFFISANTE.\n"
  "Erreur corrigée : le plus proche de « variateur de vitesse » était « Limiteurs de vitesse ».\n"
  "Les libellés CPV (environ 9 500) sont transformés en vecteurs une seule fois et rangés dans pgvector. Par évaluation, un seul appel groupé calcule les vecteurs des familles et du produit (gardés par texte : pas de nouveau calcul pour le même texte).\n"
  "À revoir plus tard : le bon code peut manquer dans les 10 plus proches (modèle d'embeddings plus grand).")
N("rg4", "regles", "Moteur de règles · étape 4 (sans LLM)", "e4", 4490, 1040, notes=
  "Type (toujours) : compare le type déclaré sur le site au code NAF du registre.\n"
  "- site « fabricant » + NAF fabrication (section C) → VÉRIFIÉ\n"
  "- site « fabricant » + NAF commerce de gros (46.xx) → CONTRADICTOIRE\n"
  "- site seul, pas de registre accessible → DÉCLARÉ\n"
  "- rien sur le site, NAF fabrication → VÉRIFIÉ (le registre suffit)\n"
  "- ni site ni registre → INFORMATION INSUFFISANTE\n\n"
  "Produit (seulement si l'acheteur l'a donné) : compare les codes CPV.\n"
  "- code choisi par le LLM absent des 10 plus proches, aucun code, LLM ou recherche CPV indisponible → INFORMATION INSUFFISANTE\n"
  "- même code ou même famille (mêmes premiers chiffres) → produit trouvé, au mieux DÉCLARÉ (seul le site le dit)\n"
  "- aucune famille correspondante → INFORMATION INSUFFISANTE « produit non trouvé sur le site »\n\n"
  "- étape 0 NON VÉRIFIABLE → au mieux DÉCLARÉ\n"
  "À revoir plus tard : distributeur agréé par la marque, intermédiaires.")
c4 = [
  ("c4_fab", "Site « fabricant » + NAF fabrication (section C) → VÉRIFIÉ"),
  ("c4_contra", "Site « fabricant » + NAF commerce de gros (46.xx) → CONTRADICTOIRE, les deux sont affichés"),
  ("c4_decl", "Site « fabricant », pas de registre accessible (ex. Chine) → DÉCLARÉ"),
  ("c4_naf", "Rien sur le site, NAF fabrication → VÉRIFIÉ : le registre suffit"),
  ("c4_ii", "Ni site ni registre → INFORMATION INSUFFISANTE"),
  ("c4_sans", "Sans produit : l'étape décrit le type et les familles de produits. Pas de pause : résultat vers la synthèse"),
  ("c4_prod_ok", "Avec produit : même famille CPV sur le site → produit trouvé, au mieux DÉCLARÉ"),
  ("c4_prod_ko", "Avec produit : aucune famille CPV correspondante → INFORMATION INSUFFISANTE « non trouvé sur le site »"),
]
for i, (nid, txt) in enumerate(c4):
    N(nid, "note", txt, "e4", 5270 + 260 * (i % 2), 430 + 92 * (i // 2), 240, 82)

E("lanc", "http4", "entite", label="EntiteRetenue + produit recherché (facultatif)",
  points=[(2320, -65), (4510, -65), (4510, 505)])
E("http4", "db_cache", "reponse_brute", label="NAF, pages du site, liste CPV (cache)", both=True,
  points=[(4560, 505), (4560, 335), (1350, 335), (1350, 570)])
E("http4", "site4", "reponse_brute", "requete", label="Pages HTML", both=True, points=[(4700, 441)])
E("http4", "cpvl4", "reponse_brute", "requete", label="Fichier CPV", both=True)
E("http4", "txt4", "reponse_brute", label="HTML des pages")
E("txt4", "llm4", "page_texte")
E("llm4", "ver4", "faits")
E("llm4", "db_traces", "trace", "support",
  points=[(4780, 811), (4780, 1265), (1425, 1265), (1425, 800), (1260, 800)])
E("ver4", "db_preuves", "faits_verifies",
  points=[(4460, 941), (4460, 1240), (1390, 1240), (1390, 890)])
E("ver4", "cpv4", "faits_verifies", label="Familles de produits", points=[(4760, 941)])
E("http4", "cpv4", "codes_cpv", label="Liste CPV + produit recherché")
E("ver4", "rg4", "faits_verifies", label="Type déclaré")
E("cpv4", "rg4", "codes_cpv", label="Codes CPV", points=[(5060, 1058)])
E("http4", "rg4", "reponse_brute", label="Code NAF",
  points=[(4440, 551), (4440, 1071)])
E("rg4", "db_res", "resultat_etape", points=[(4578, 1380), (1200, 1380)])
E("rg4", "lanc", "resultat_etape", label="ResultatEtape : type + produit",
  points=[(4720, 1088), (5830, 1088), (5830, -50), (2460, -50)])

# ---------------- Étape 5 ----------------
N("z_e5", "zone", "Étape 5 · Solidité (le fournisseur peut-il livrer cette commande sans faire défaut ?)", "e5", 5870, 360, 1420, 790)
N("http5", "fetcher", "Client HTTP + cache", "e5", 5950, 520, notes=
  "1. Relit dans sources_cache la réponse du registre de l'étape 0. France (API Recherche d'entreprises) : tranche d'effectif, chiffre d'affaires et résultat net quand les comptes sont publics. Pas de nouvel appel.\n"
  "2. Ne relit pas les pages du site : les chiffres déclarés (effectif, chiffre d'affaires, ISO 9001) ont été extraits à l'étape 4, dans le même appel LLM, et sont lus dans la table preuves et faits.\n"
  "3. Finlande : appelle les données ouvertes du PRH (comptes annuels iXBRL : chiffre d'affaires, résultat, capitaux propres). À coder après le flux français.\n"
  "Pologne : comptes déposés, mais pas d'accès automatique gratuit (portail protégé contre les robots). Chine, Turquie… : pas de registre accessible.\n"
  "4. Transmet le montant de la commande, si l'acheteur l'a donné.")
N("prh5", "src_prh", "PRH · comptes annuels iXBRL (Finlande)", "e5", 6460, 410, 230, 62)
N("rg5", "regles", "Moteur de règles · étape 5 (sans LLM)", "e5", 5950, 1040, notes=
  "Effectif : site comparé à la tranche du registre\n"
  "- dans la tranche → VÉRIFIÉ ; hors de la tranche → CONTRADICTOIRE\n"
  "- site seul (pas de registre) → DÉCLARÉ ; rien → INFORMATION INSUFFISANTE\n\n"
  "Finances (chiffre d'affaires, résultat) :\n"
  "- registre ou PRH → chiffres officiels ; site seul → DÉCLARÉ\n"
  "- comptes confidentiels, Pologne → INFORMATION INSUFFISANTE\n"
  "- sans montant : résultat négatif 2 années de suite → À EXAMINER\n"
  "- avec montant : ≤ 20 % du CA → capacité suffisante ; 20 % à 100 % → À EXAMINER ; > CA → NON SATISFAIT\n\n"
  "Certification : ISO 9001 sur le site → DÉCLARÉ (vérification dans une base : à revoir).\n\n"
  "Chiffres du site : lus dans la table preuves et faits (extraits et vérifiés à l'étape 4).\n"
  "Un seul résultat qui liste les indicateurs. Étape 0 NON VÉRIFIABLE → au mieux DÉCLARÉ.")
c5 = [
  ("c5_eff", "Site « 200 salariés » : registre 200 à 249 → VÉRIFIÉ ; registre 10 à 19 → CONTRADICTOIRE"),
  ("c5_decl", "Pas de registre accessible (Chine, Turquie) → chiffres du site : DÉCLARÉ"),
  ("c5_ii", "Comptes confidentiels, ou Pologne (pas d'accès automatique) → INFORMATION INSUFFISANTE"),
  ("c5_neg", "Sans montant : l'étape décrit. Résultat négatif 2 années de suite → À EXAMINER"),
  ("c5_20", "Avec montant ≤ 20 % du chiffre d'affaires → capacité suffisante"),
  ("c5_100", "Montant entre 20 % et 100 % du chiffre d'affaires → À EXAMINER"),
  ("c5_ns", "Montant > chiffre d'affaires → NON SATISFAIT. Pas un refus : l'acheteur décide à la fin"),
  ("c5_iso", "ISO 9001 sur le site → DÉCLARÉ. Vérification dans une base (IAF CertSearch, payante) : à revoir"),
]
for i, (nid, txt) in enumerate(c5):
    N(nid, "note", txt, "e5", 6760 + 260 * (i % 2), 430 + 92 * (i // 2), 240, 82)

E("lanc", "http5", "entite", label="EntiteRetenue + montant (facultatif)",
  points=[(2340, -105), (6115, -105), (6115, 505)])
E("http5", "db_cache", "reponse_brute", label="Registre, pages du site (cache)", both=True,
  points=[(6720, 551), (6720, 308), (1100, 308), (1100, 530)])
E("http5", "prh5", "reponse_brute", "requete", label="Comptes iXBRL", both=True, points=[(6160, 441)])
E("db_preuves", "rg5", "faits_verifies", label="Chiffres du site (étape 4)",
  points=[(1260, 950), (1365, 950), (1365, 1300), (5990, 1300), (5990, 1120)])
E("http5", "rg5", "reponse_brute", label="Effectif, CA",
  points=[(5900, 551), (5900, 1071)])
E("rg5", "db_res", "resultat_etape", points=[(6038, 1400), (1270, 1400)])
E("rg5", "lanc", "resultat_etape", label="ResultatEtape : indicateurs",
  points=[(6180, 1088), (7320, 1088), (7320, -90), (2475, -90)])

# ---------------- Étape 6 ----------------
N("z_e6", "zone", "Étape 6 · Événements négatifs (condamnation, fraude, litige ou rappel de produit lié à ce fournisseur ?)", "e6", 7330, 360, 1420, 790)
N("http6", "fetcher", "Client HTTP + cache", "e6", 7410, 520, notes=
  "1. Moteur de recherche : 4 requêtes « nom » + condamnation, + fraude, + litige, + rappel (avec le pays hors France), 10 premiers résultats par requête. Les URL en double et les annuaires sont écartés avant le téléchargement. Résultats et articles gardés 7 jours.\n"
  "2. RappelConso (données ouvertes, France) : le fichier complet est téléchargé une fois par jour pour toutes les évaluations, puis on y cherche le fournisseur (marque ou entreprise citée). Pas d'appel par fournisseur.\n"
  "3. Safety Gate (UE) : recherche par nom limitée à son domaine, réponse gardée 7 jours. Les alertes qui contiennent le nom vont à l'extracteur de texte puis au LLM, comme les articles (au plus 10).\n"
  "4. Transmet au moteur de règles les rappels trouvés et l'identité de l'étape 0 (SIREN, nom, ville, dirigeants).\n"
  "Pas de recherche de procédure collective ici : déjà faite à l'étape 1 (BODACC), pas de doublon.\n"
  "Panne ou pas de réponse → noté pour le moteur de règles (INFORMATION INSUFFISANTE).")
N("srch6", "src_search", "API moteur de recherche (presse)", "e6", 7920, 410, 230, 62)
N("rc6", "registres", "RappelConso (rappels de produits, FR)", "e6", 7920, 520, 230, 62)
N("sg6", "registres", "Safety Gate (alertes produits, UE)", "e6", 7920, 630, 230, 62)
N("txt6", "extract_html", "Extracteur de texte", "e6", 7410, 650, notes=
  "Nettoie chaque article (sans menus ni publicités), puis filtre avant le LLM :\n"
  "- le texte ne contient pas le nom du fournisseur (après normalisation) → article ignoré : il ne parle pas de lui\n"
  "- sinon → envoyé au LLM, au plus 10 articles et 10 alertes Safety Gate par évaluation, dans l'ordre du moteur de recherche (nombre à ajuster avec les mesures de coût)\n"
  "Ce filtre ne décide rien sur le fournisseur : il évite de payer le LLM pour des pages hors sujet. Les articles ignorés sont comptés dans le résultat.")
N("llm6", "llm", "LLM extracteur", "e6", 7410, 780,
  notes="Lit chaque article et chaque alerte Safety Gate, et renvoie des faits {champ, valeur, citation exacte, url} :\n"
  "- nom de l'entreprise citée (seulement une entreprise : jamais une couleur, un fruit ou un mot courant, ex. « couleur : orange »), ville, SIREN, nom du dirigeant\n"
  "- marque et fabricant (ou importateur) du produit\n"
  "- date de l'événement\n"
  "- type : condamnation, fraude, litige, rappel\n"
  "Il ne dit jamais si c'est la même entreprise et ne donne jamais de statut. Ses appels vont aussi dans Traces LLM (flèche non dessinée pour garder le dessin lisible). Même cache LLM qu'à l'étape 0 : un article déjà lu n'est pas relu.")
N("ver6", "verif", "Vérificateur de citation", "e6", 7410, 910,
  notes="Relit le texte de l'article et garde seulement les faits dont la citation existe mot pour mot et contient la valeur (ex. les 9 chiffres du SIREN, le nom de la ville).")
N("rg6", "regles", "Moteur de règles · étape 6 (sans LLM)", "e6", 7410, 1040, notes=
  "Rattachement : compare les faits de chaque article à l'identité de l'étape 0.\n"
  "- même SIREN → même entreprise → événement rattaché\n"
  "- SIREN différent → article écarté (raison gardée)\n"
  "- nom + même ville ou même dirigeant → événement rattaché\n"
  "- l'article vise le GROUPE (société mère GLEIF, ou nom sans « France » : « Rexel » pour « Rexel France »), sans le SIREN de l'entité → « rattaché au groupe » : affiché avec l'alerte À EXAMINER « événement visant le groupe (société mère) », jamais NON SATISFAIT\n"
  "- nom seul → pas d'alerte : « articles non rattachés (homonymes possibles) »\n"
  "- fabricant du produit → traité comme le nom de l'entreprise\n"
  "- marque ou fabricant IDENTIQUE au nom du fournisseur → rattaché « homonyme possible : à vérifier » (un nom seulement proche ne suffit pas)\n"
  "- aucun nom d'entreprise extrait → pas d'alerte (un mot trouvé dans le texte ne suffit jamais)\n"
  "RappelConso : marque = nom du fournisseur → rattaché.\n\n"
  "Statut de l'étape :\n"
  "- au moins un événement rattaché → À EXAMINER, avec type, date et source de chacun\n"
  "- rien trouvé → VÉRIFIÉ + « aucun événement trouvé dans : RappelConso, Safety Gate, 40 résultats de recherche, le … »\n"
  "- recherche ou source en panne → INFORMATION INSUFFISANTE\n"
  "- étape 0 NON VÉRIFIABLE → au mieux DÉCLARÉ\n\n"
  "À revoir : règle d'ancienneté (plus de 5 ans), homonymes dans les rappels.")
c6 = [
  ("c6_siren", "Article avec le même SIREN → même entreprise → À EXAMINER, avec la date et la source"),
  ("c6_ville", "« Martin SARL, Lyon » : nom + même ville (ou même dirigeant) → À EXAMINER"),
  ("c6_hom", "Nom seul → pas d'alerte : listé dans « articles non rattachés (homonymes possibles) »"),
  ("c6_autre", "SIREN différent → article écarté, la raison est gardée"),
  ("c6_groupe", "« Le groupe Rexel condamné » pour Rexel France → rattaché au groupe : À EXAMINER « événement visant le groupe »"),
  ("c6_rappel", "Rappel de produit (RappelConso ; Safety Gate : marque ou fabricant identique au nom) → À EXAMINER ; « couleur : orange » → rien"),
  ("c6_rien", "Rien trouvé → VÉRIFIÉ : « aucun événement dans RappelConso, Safety Gate, 40 résultats, le 01/12/2026 »"),
  ("c6_panne", "Recherche ou source en panne → INFORMATION INSUFFISANTE (pas VÉRIFIÉ)"),
  ("c6_fin", "Pas de pause. À la fin : « J'ai examiné » + commentaire → actions_acheteur. Le statut reste À EXAMINER"),
  ("c6_tard", "À revoir : ancienneté (> 5 ans), décisions de justice (Judilibre), presse en chinois ou en turc"),
]
for i, (nid, txt) in enumerate(c6):
    N(nid, "note", txt, "e6", 8200 + 260 * (i % 2), 430 + 92 * (i // 2), 240, 82)

E("lanc", "http6", "entite", label="EntiteRetenue (nom, SIREN, ville, dirigeants)",
  points=[(2360, -130), (7430, -130), (7430, 505)])
E("http6", "db_cache", "reponse_brute", label="Articles, rappels (cache)", both=True,
  points=[(7500, 505), (7500, 268), (1085, 268), (1085, 545)])
E("http6", "srch6", "reponse_brute", "requete", label="Articles (4 requêtes)", both=True, points=[(7700, 441)])
E("http6", "rc6", "reponse_brute", "requete", label="Rappels FR", both=True)
E("http6", "sg6", "reponse_brute", "requete", label="Alertes UE", both=True, points=[(7690, 575), (7690, 661)])
E("http6", "txt6", "reponse_brute", label="Pages des articles")
E("txt6", "llm6", "page_texte")
E("llm6", "ver6", "faits")
E("ver6", "db_preuves", "faits_verifies",
  points=[(7380, 941), (7380, 1320), (1355, 1320), (1355, 960), (1280, 960)])
E("ver6", "rg6", "faits_verifies", label="Faits des articles")
E("http6", "rg6", "reponse_brute", label="Rappels",
  points=[(7366, 551), (7366, 1071)])
E("rg6", "db_res", "resultat_etape", points=[(7498, 1420), (1250, 1420)])
E("rg6", "lanc", "resultat_etape", label="ResultatEtape : événements + articles écartés",
  points=[(7640, 1088), (8770, 1088), (8770, -145), (2490, -145)])

# ---------------- Fin : synthèse et décision ----------------
N("z_fin", "zone", "Fin · synthèse, projet de décision et décision de l'acheteur", "synth", 1050, 1460, 1640, 440)
N("synthF", "synthese", "Synthèse (règles, sans LLM)", "synth", 1090, 1520, notes=
  "Lancée par l'orchestrateur quand les étapes 3 à 6 sont toutes finies, ou après un ARRÊT.\n"
  "Lit les ResultatEtape des étapes 0 à 6 dans resultats_etapes et range :\n"
  "- le statut de chaque étape, avec sa règle et ses preuves\n"
  "- les points à examiner : À EXAMINER, CONTRADICTOIRE, NON SATISFAIT\n"
  "- les INFORMATION INSUFFISANTE (ce qui manque)\n"
  "- le plafond DÉCLARÉ si l'étape 0 est NON VÉRIFIABLE\n"
  "Pas de score, pas de LLM.")
N("projetF", "projet", "Projet de décision (règles)", "synth", 1400, 1520, notes=
  "- Favorable : rien à examiner\n"
  "- Favorable avec réserves : au moins un À EXAMINER ou INFORMATION INSUFFISANTE\n"
  "- À approfondir : au moins un CONTRADICTOIRE ou NON SATISFAIT\n"
  "- Arrêté : entreprise cessée (étape 1) ou sanction confirmée (étape 2), pas de bouton « Valider »\n"
  "Jamais « défavorable » : aucun refus automatique.\n\n"
  "Texte : phrases fixes remplies par les règles, ex. « Domaine créé il y a 8 mois (règle : moins de 12 mois) ». Garde la version des règles.\n"
  "Ex. Câbles Martin (domaine récent, comptes confidentiels) → Favorable avec réserves.")
N("uiF", "ui", "Interface · écran de synthèse", "synth", 1720, 1520, notes=
  "En haut : bandeau avec le projet de décision et le nombre de points à examiner.\n"
  "Puis les étapes 0 à 6 l'une sous l'autre, dans l'ordre (une seule colonne). Chaque statut avec sa règle, ses preuves et la date de chaque source.\n"
  "Colonne « Source » sur chaque ligne (indicateur, point à examiner, candidat, correspondance, événement) : « Ouvrir ↗ » (page d'origine surlignée à la phrase exacte, ou page officielle pour une API) et « Copie du jj/mm/aaaa » (copie de sources_cache surlignée à la phrase, au champ JSON ou à la ligne CSV ; elle fait foi).\n\n"
  "Bouton « J'ai examiné » (+ commentaire facultatif) sur chaque À EXAMINER, CONTRADICTOIRE et NON SATISFAIT. « Valider » reste grisé tant qu'un point n'est pas examiné.\n"
  "Décision : Valider / Refuser / Modifier (autre décision ou condition, ex. « commande limitée à 50 000 € »). Commentaire facultatif.\n"
  "Liens : « Corriger la demande » et « Proposer une correction » (assistant IA).")
N("acheteurF", "acheteur", "Acheteur · décision finale", "synth", 2040, 1520, 180, 62,
  notes="Examine les points, puis valide, refuse ou modifie le projet de décision. Il peut aussi corriger sa demande.")
N("apiF", "api", "API (FastAPI) · décision", "synth", 1720, 1690, notes=
  "Même API que dans l'entrée, dessinée ici pour la lisibilité.\n"
  "- POST /evaluations/{id}/examen et /decision → table actions_acheteur\n"
  "- POST /evaluations/{id}/suggestion → assistant IA\n"
  "- Corriger la demande : POST /evaluations avec l'id de l'ancienne évaluation. La nouvelle évaluation repart de l'entrée (orchestrateur, étape 0) : toutes les étapes sont refaites.")
N("llmA", "llm", "Assistant IA · propose une demande corrigée", "synth", 2070, 1690, notes=
  "Seulement quand l'acheteur clique « Proposer une correction » (utile après INTROUVABLE ou AMBIGU).\n"
  "Lit la demande et le résultat de l'étape 0 (candidats du registre, ce qui manque, résultats de recherche en cache).\n"
  "Propose {nom, pays, site} avec la citation de la source, ex. « Rexel France, site rexel.fr ».\n"
  "Ne propose jamais de statut ni de décision. Ses appels vont dans Traces LLM (flèche non dessinée).")
N("verA", "verif", "Vérificateur de citation", "synth", 2400, 1690, notes=
  "Garde la proposition seulement si le nom ou le site proposé existe mot pour mot dans la source citée.\n"
  "La proposition ne valide rien : l'acheteur la lance, et toutes les étapes sont refaites.")
cfin = [
  ("cf_proj", "Projet de décision : Favorable, Favorable avec réserves, À approfondir, Arrêté. Jamais « défavorable »"),
  ("cf_exam", "« J'ai examiné » obligatoire pour À EXAMINER, CONTRADICTOIRE et NON SATISFAIT avant de valider"),
  ("cf_corr", "Corriger la demande → nouvelle évaluation reliée à l'ancienne, toutes les étapes refaites"),
  ("cf_qual", "Qualité : taux de validations, refus et modifications par règle et par version des règles"),
  ("cf_une", "Une seule flèche vers la synthèse : la table resultats_etapes contient déjà les 7 résultats (étapes 0 à 6)"),
]
for i, (nid, txt) in enumerate(cfin):
    N(nid, "note", txt, "synth", 1090 + 310 * i, 1790, 290, 82)

E("db_res", "synthF", "resultat_etape", label="Résultats 0 à 6", points=[(1170, 1360), (1170, 1500)])
E("synthF", "projetF", "synthese")
E("projetF", "uiF", "projet")
E("uiF", "acheteurF", "projet", label="Écran final")
E("acheteurF", "uiF", "action", label="Examiné, décision",
  points=[(2080, 1610), (1860, 1610)])
E("uiF", "apiF", "action", "requete")
E("apiF", "db_actions", "action", label="ActionAcheteur (qui, quoi, quand)",
  points=[(1760, 1770), (1282, 1770), (1282, 1440), (1335, 1440), (1335, 1050)])
E("apiF", "llmA", "demande", label="Demande + étape 0")
E("llmA", "verA", "faits")
E("verA", "uiF", "demande", label="Demande corrigée proposée",
  points=[(2488, 1500), (1870, 1500)])

# ---------------- Contrôle d'entrée et lanceur parallèle ----------------
N("z_ctl", "zone", "Contrôle d'entrée et lancement des étapes 3 à 6", "", 1720, -290, 820, 125)
N("ctrl", "controle", "Contrôle d'entrée (règles, sans LLM)", "ctrl", 1750, -255, 190, 62, notes=
  "Petite fonction sans réseau ni base : ResultatEtape des étapes 0 à 2 (+ ChoixAcheteur) → DecisionControle.\n"
  "- étape 0 INTROUVABLE → ARRÊT\n"
  "- étape 0 AMBIGU → PAUSE (choix du candidat)\n"
  "- étape 0 NON VÉRIFIABLE → CONTINUER avec un plafond DÉCLARÉ\n"
  "- étape 1 cessée → ARRÊT ; redressement → PAUSE\n"
  "- étape 2 correspondance possible → PAUSE ; même personne → ARRÊT (pas de passage outre)\n"
  "- sinon → CONTINUER\n"
  "Chaque décision donne sa raison. Testée seule : « 3 résultats en entrée → décision attendue ».")
N("lanc", "parallele", "Lanceur parallèle (asyncio.gather)", "entree", 2250, -255, 260, 62, notes=
  "Reçoit l'EntiteRetenue + site retenu + produit et montant (facultatifs).\n"
  "- lance en même temps les étapes 3, 4 et 6 : elles ne dépendent pas l'une de l'autre\n"
  "- lance l'étape 5 quand l'étape 4 est finie (elle relit les chiffres du site extraits à l'étape 4)\n"
  "- attend les 4 résultats ; une étape en panne ou trop longue → INFORMATION INSUFFISANTE, les autres continuent\n"
  "Pas de « collecte commune » séparée : le cache (sources_cache) garantit déjà qu'une page est téléchargée une seule fois et que toutes les étapes lisent la même version.")
E("orch", "ctrl", "resultat_etape", label="ResultatEtape 0 à 2 ⇄ DecisionControle", both=True,
  points=[(1345, 100), (1345, -224)])
E("orch", "lanc", "entite", label="EntiteRetenue ⇄ ResultatEtape 3 à 6", both=True,
  points=[(1365, 120), (1365, -170), (2280, -170)])

json.dump({"version": 1, "nodes": nodes, "edges": edges}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(len(nodes), "nodes", len(edges), "edges")
