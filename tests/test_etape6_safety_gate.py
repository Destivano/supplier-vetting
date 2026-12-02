"""Étape 6 · Safety Gate : même chemin que la presse (LLM → vérificateur → rattacher()).

Cas réel (Orange, 02/12/2026) : des alertes Safety Gate sur des produits de couleur orange étaient
rattachées à la société Orange parce que le mot « orange » était dans le texte. Désormais, seul un
fait cité (fabricant, marque, entreprise) peut rattacher une alerte, et c'est la règle qui décide.
LLM simulé, aucun réseau.
"""

from datetime import date, datetime, timezone

import pytest

from app.contexte import ContexteEvaluation
from app.db import DepotMemoire
from app.etapes import etape6_evenements as e6
from app.modeles import DemandeEvaluation, EntiteRetenue, FaitExtrait, ReponseBrute
from app.regles.etape6 import Identite, rattacher

URL_SG = "https://ec.europa.eu/safety-gate-alerts/screen/webReport/alertDetail/"


def rep(source="test"):
    return ReponseBrute(source=source, cle="k", url="https://x", statut_http=200,
                        recupere_le=datetime(2026, 12, 2, tzinfo=timezone.utc), hash="h", contenu="")


class FauxLLM:
    """Renvoie, pour chaque texte, les faits (champ, valeur) prévus par le test, cités mot pour mot."""
    modele = "faux"

    def __init__(self, faits_par_texte: dict[str, list[tuple[str, str]]]):
        self.faits = faits_par_texte
        self.appels = 0

    async def extraire(self, *, texte, **kw):
        self.appels += 1
        for cle, faits in self.faits.items():
            if cle in texte.texte:
                return [FaitExtrait(champ=c, valeur=v, citation=v, url=texte.url) for c, v in faits]
        return []


async def etape6_orange(monkeypatch, alertes: list[str], faits) -> tuple:
    async def faux_rechercher(http, requete, n=5, contenu_brut=False, domaines=None):
        if domaines:  # Safety Gate
            return [{"url": f"{URL_SG}{38090 + i}", "title": "Safety Gate alert", "raw_content": t}
                    for i, t in enumerate(alertes)], rep()
        return [], rep()

    async def faux_rappelconso(http):
        r = rep("rappelconso")
        r.contenu = "numero_fiche;date_publication;libelle;marque_produit;motif_rappel;lien_vers_la_fiche_rappel\n"
        return r

    monkeypatch.setattr(e6, "rechercher", faux_rechercher)
    monkeypatch.setattr(e6.rappelconso, "telecharger", faux_rappelconso)
    llm = FauxLLM(faits)
    ctx = ContexteEvaluation(
        evaluation_id=1, demande=DemandeEvaluation(nom="Orange", pays="FR"), depot=DepotMemoire(),
        http=None, llm=llm, aujourdhui=date(2026, 12, 2),
        entite=EntiteRetenue(cle="fr:siren:380129866", pays="FR", schema_id="siren", numero="380129866",
                             nom_legal="ORANGE", ville="Paris"))
    return await e6.etape6(ctx), llm


async def test_couleur_orange_aucune_alerte(monkeypatch):
    texte = "Produit : peluche. Couleur : orange et bleu. Fabricant : Shenzhen XYZ Toys Co. Risque d'étouffement."
    r, llm = await etape6_orange(monkeypatch, [texte], {"peluche": [
        ("fabricant", "Shenzhen XYZ Toys Co."), ("type_evenement", "Risque d'étouffement")]})
    assert llm.appels == 1  # le texte contient « orange » : il est lu par le LLM…
    assert r.alertes == [] and r.details["evenements"] == []  # … mais rien ne le rattache
    assert r.statut.value == "VÉRIFIÉ" and r.regle == "R6.0"


async def test_fabricant_orange_sa_a_paris_rattache(monkeypatch):
    texte = "Produit : routeur. Fabricant : Orange SA, Paris. Rappel du produit : risque d'électrocution."
    r, _ = await etape6_orange(monkeypatch, [texte], {"routeur": [
        ("fabricant", "Orange SA"), ("ville", "Paris"), ("type_evenement", "Rappel du produit")]})
    assert len(r.alertes) == 1 and r.regle == "R6.5"
    assert "Safety Gate : même nom et même ville (Paris)" in r.alertes[0].message


async def test_marque_orange_identique_rattache(monkeypatch):
    texte = "Produit : chargeur. Marque : Orange. Risque d'incendie."
    r, _ = await etape6_orange(monkeypatch, [texte], {"chargeur": [("marque", "Orange")]})
    assert len(r.alertes) == 1  # type « rappel » par défaut : c'est une alerte produit
    assert "marque identique au nom du fournisseur (homonyme possible : à vérifier)" in r.alertes[0].message


async def test_marque_orangina_non_rattachee(monkeypatch):
    texte = "Produit : boisson. Marque : Orangina. Couleur : orange. Risque chimique."
    r, _ = await etape6_orange(monkeypatch, [texte], {"boisson": [("marque", "Orangina")]})
    assert r.alertes == [] and len(r.details["non_rattaches"]) == 1


async def test_au_plus_10_alertes_safety_gate_lues(monkeypatch):
    r, llm = await etape6_orange(monkeypatch, [f"alerte {i} : couleur orange" for i in range(15)], {})
    assert llm.appels == e6.MAX_SAFETY_GATE == 10


ID = Identite(numero="380129866", noms=["Orange", "ORANGE"], ville="Paris")


@pytest.mark.parametrize("faits, decision", [
    ({"fabricant": ["Orange SA"], "ville": ["Paris"]}, "rattache"),          # comme nom_entreprise
    ({"fabricant": ["Orange"]}, "rattache"),                                  # fabricant identique
    ({"fabricant": ["Orange Bricolage"]}, "non_rattache"),                    # nom seul, pas identique
    ({"marque": ["ORANGE"]}, "rattache"),                                     # marque identique
    ({"marque": ["Orangina"]}, "non_rattache"),                               # nom seulement proche
    ({"siren": ["552100554"], "marque": ["Orange"]}, "ecarte"),               # SIREN différent d'abord
    ({"type_evenement": ["rappel"]}, "non_rattache"),                         # aucun nom extrait
])
def test_regle_marque_et_fabricant(faits, decision):
    assert rattacher(faits, ID)[0] == decision
