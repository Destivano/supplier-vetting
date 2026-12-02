"""Recherche CPV (étape 4) : les 10 codes les plus proches, puis le LLM en choisit un ; la règle
vérifie que le code choisi est dans la liste. LLM simulé, aucun réseau.

Erreur corrigée : avant, « variateur de vitesse » recevait le code le plus proche par embeddings,
« Limiteurs de vitesse » (38571000-8).
"""

from datetime import date

import numpy as np

from app.contexte import ContexteEvaluation
from app.db import DepotMemoire
from app.etapes.etape4_produits import etape4
from app.extraction.llm import LLMIndisponible
from app.modeles import DemandeEvaluation, EntiteRetenue, FaitVerifie, SourceUtilisee, Statut, TextePage
from app.regles.etape4 import choix_cpv

# Les 10 codes réellement les plus proches de « variateur de vitesse » (modèle local du 02/12/2026).
PROCHES_VARIATEUR = [
    ("38571000-8", "Limiteurs de vitesse", 0.71), ("34321000-3", "Essieux et boîtes de vitesses", 0.62),
    ("34321200-5", "Boîtes de vitesses", 0.61), ("38561100-6", "Indicateurs de vitesse pour véhicules", 0.58),
    ("34971000-4", "Caméras de contrôle de la vitesse", 0.55), ("38434220-4", "Analyseurs de la vitesse du son", 0.52),
    ("31643100-6", "Accélérateurs linéaires", 0.48), ("44161700-3", "Racleurs de conduites", 0.45),
    ("34132000-1", "Traîneaux à moteur", 0.44), ("33192130-2", "Lits à moteur", 0.43),
]


class CPVSimulee:
    def __init__(self, candidats):
        self._candidats = candidats

    async def candidats(self, textes, n=10):
        return {t: self._candidats[t] for t in textes if t in self._candidats}


class LLMSimule:
    def __init__(self, reponse=None, panne=False):
        self.reponse, self.panne, self.messages = reponse, panne, []

    async def completer_json(self, *, consigne, message, version_prompt, evaluation_id, etape):
        self.messages.append(message)
        if self.panne:
            raise LLMIndisponible("HTTP 503")
        return self.reponse


async def lancer_etape4(cpv, llm, produit="variateur de vitesse"):
    depot = DepotMemoire()
    ctx = ContexteEvaluation(
        evaluation_id=1, demande=DemandeEvaluation(nom="ABB", pays="FR", produit=produit),
        depot=depot, http=None, llm=llm, aujourdhui=date(2026, 12, 2), cpv=cpv,
        entite=EntiteRetenue(cle="fr:siren:1", pays="FR", nom_legal="ABB FRANCE", code_activite="27.11Z"))
    r = await etape4(ctx)
    return next(i for i in r.details["indicateurs"] if i["nom"].startswith("Produit recherché")), r


# --- Règle pure ---------------------------------------------------------------------------------

def test_choix_cpv_code_de_la_liste_accepte():
    assert choix_cpv("34321200-5", PROCHES_VARIATEUR) == (("34321200-5", "Boîtes de vitesses"), None)
    assert choix_cpv("34321200", PROCHES_VARIATEUR)[0] == ("34321200-5", "Boîtes de vitesses")  # sans clé


def test_choix_cpv_code_hors_liste_rejete():
    code, raison = choix_cpv("31121110-4", PROCHES_VARIATEUR)  # « Convertisseurs » : pas dans la liste
    assert code is None and "rejeté" in raison


def test_choix_cpv_aucun_code():
    code, raison = choix_cpv(None, PROCHES_VARIATEUR)
    assert code is None and "aucun des 10" in raison


# --- Étape 4 avec LLM simulé --------------------------------------------------------------------

async def test_variateur_de_vitesse_ne_donne_plus_limiteurs_de_vitesse():
    llm = LLMSimule({"choix": [{"id": 1, "code": None}]})  # aucun libellé ne désigne un variateur
    ind, r = await lancer_etape4(CPVSimulee({"variateur de vitesse": PROCHES_VARIATEUR}), llm)
    assert "Limiteurs de vitesse" in llm.messages[0]  # la liste des 10 est bien montrée au LLM
    assert ind["statut"] == Statut.INFO_INSUFFISANTE.value
    assert "Limiteurs" not in ind["valeur"] and "38571000" not in ind["valeur"]
    assert "aucun des 10 codes" in ind["valeur"]
    assert r.statut != Statut.VERIFIE


async def test_code_hors_de_la_liste_rejete():
    llm = LLMSimule({"choix": [{"id": 1, "code": "31121110-4"}]})
    ind, _ = await lancer_etape4(CPVSimulee({"variateur de vitesse": PROCHES_VARIATEUR}), llm)
    assert ind["statut"] == Statut.INFO_INSUFFISANTE.value and "rejeté" in ind["valeur"]


async def test_recherche_cpv_indisponible():
    ind, _ = await lancer_etape4(CPVSimulee({}), LLMSimule({"choix": []}))
    assert ind["statut"] == Statut.INFO_INSUFFISANTE.value and "recherche CPV indisponible" in ind["valeur"]
    ind, _ = await lancer_etape4(None, LLMSimule({"choix": []}))
    assert "recherche CPV indisponible" in ind["valeur"]


async def test_llm_indisponible_pour_le_choix():
    ind, _ = await lancer_etape4(CPVSimulee({"variateur de vitesse": PROCHES_VARIATEUR}), LLMSimule(panne=True))
    assert ind["statut"] == Statut.INFO_INSUFFISANTE.value and "LLM" in ind["valeur"]


async def test_produit_et_familles_en_un_seul_appel_groupe(monkeypatch):
    """Produit trouvé sur le site : même groupe CPV (3 chiffres) → au mieux DÉCLARÉ."""
    from app.etapes import etape4_produits as module

    class Rep:  # page du site simulée
        url, contenu = "https://abb.test", "<html></html>"

        def source_utilisee(self, nom):
            return SourceUtilisee(nom=nom, url=self.url)

    async def telecharger(http, url):
        return Rep()

    async def faits_simules(ctx, **kw):
        return [FaitVerifie(etape=4, champ="famille_produit", valeur="disjoncteurs basse tension",
                            citation="disjoncteurs basse tension", url="https://abb.test")], [], None

    monkeypatch.setattr(module.site_web, "telecharger", telecharger)
    monkeypatch.setattr(module.site_web, "texte_page",
                        lambda rep, complet=False: TextePage(url=rep.url, hash="h", texte="disjoncteurs basse tension"))
    monkeypatch.setattr(module, "extraire_et_verifier", faits_simules)
    cpv = CPVSimulee({
        "disjoncteur": [("31212000-5", "Disjoncteurs", 0.9), ("31682000-0", "Fournitures électriques", 0.6)],
        "disjoncteurs basse tension": [("31212000-5", "Disjoncteurs", 0.8), ("31211000-8", "Tableaux", 0.6)],
    })
    llm = LLMSimule({"choix": [{"id": 1, "code": "31212000-5"}, {"id": 2, "code": "31212000-5"}]})
    ctx = ContexteEvaluation(
        evaluation_id=1, demande=DemandeEvaluation(nom="ABB", pays="FR", produit="disjoncteur"),
        depot=DepotMemoire(), http=None, llm=llm, aujourdhui=date(2026, 12, 2), cpv=cpv,
        entite=EntiteRetenue(cle="fr:siren:1", pays="FR", nom_legal="ABB FRANCE", site="https://abb.test"))
    r = await etape4(ctx)
    assert len(llm.messages) == 1  # un seul appel groupé pour le produit et les familles
    ind = next(i for i in r.details["indicateurs"] if i["nom"].startswith("Produit recherché"))
    assert ind["statut"] == Statut.DECLARE.value and "31212000-5" in ind["valeur"]


async def test_depot_memoire_dix_plus_proches():
    depot = DepotMemoire()
    await depot.cpv_inserer([("A", "a", [1, 0, 0]), ("B", "b", [0.9, 0.1, 0]), ("C", "c", [0, 1, 0])])
    proches = await depot.cpv_plus_proches(list(np.array([1.0, 0.05, 0])), 2)
    assert [p[0] for p in proches] == ["A", "B"]
    assert (await depot.cpv_plus_proche([0, 1, 0]))[0] == "C"
