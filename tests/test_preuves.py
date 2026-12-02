"""Preuves : fragment de texte (#:~:text=…), passage original retrouvé, chemins JSON."""

from datetime import datetime, timezone

from app.extraction.verificateur import verifier_faits
from app.modeles import FaitExtrait, ReponseBrute, TextePage
from app.preuves import (
    chemin_json, lien_fragment, lien_officiel, preuve_json, trouver_passage, trouver_position, valeur_chemin,
)

PAGE = ("Mentions légales\nETN – Électrotechnique de Normandie, SAS au capital de 500 000 €.\n"
        "SIREN : 670 500 412 – RCS Rouen. L’entreprise est située rue de l’Industrie, 76800 Saint-Étienne-du-Rouvray.")


def test_fragment_accents_et_caracteres_speciaux():
    lien = lien_fragment("https://www.etngroup.com/mentions-legales", "ETN – Électrotechnique de Normandie")
    assert lien == ("https://www.etngroup.com/mentions-legales#:~:text="
                    "ETN%20%E2%80%93%20%C3%89lectrotechnique%20de%20Normandie")
    # « - », « , » et « & » doivent être encodés (ils ont un sens dans un fragment de texte).
    frag = lien_fragment("https://x.fr/", "Saint-Étienne, A&B").split("#:~:text=")[1]
    assert "-" not in frag and "," not in frag and "&" not in frag
    assert "%2D" in frag and "%2C" in frag and "%26" in frag


def test_fragment_citation_longue_debut_fin():
    citation = "SIREN : 670 500 412 – RCS Rouen. L’entreprise est située rue de l’Industrie"
    frag = lien_fragment("https://x.fr/page#ancre", citation).split("#:~:text=")[1]
    debut, fin = frag.split(",")
    assert debut == "SIREN%20%3A%20670%20500"
    assert fin == "situ%C3%A9e%20rue%20de%20l%E2%80%99Industrie"
    assert lien_fragment("https://x.fr/page#ancre", citation).startswith("https://x.fr/page#:~:text=")  # ancre retirée


def test_fragment_sans_passage():
    assert lien_fragment("https://x.fr/", None) == "https://x.fr/"
    assert lien_fragment("https://x.fr/", "  ") == "https://x.fr/"


def test_apostrophe_typographique_retrouvee_dans_le_texte_original():
    # Le LLM écrit une apostrophe droite et des espaces simples ; la page a « ’ » et un retour à la ligne.
    passage = trouver_passage("rcs rouen. l'entreprise est située", PAGE)
    assert passage == "RCS Rouen. L’entreprise est située"
    assert trouver_passage("ETN - Électrotechnique de Normandie", PAGE) == "ETN – Électrotechnique de Normandie"
    assert trouver_passage("mentions légales etn", PAGE) == "Mentions légales\nETN"
    assert trouver_passage("absente", PAGE) is None
    debut, fin = trouver_position("670 500 412", PAGE)
    assert PAGE[debut:fin] == "670 500 412"


def test_le_verificateur_garde_le_passage_original_et_la_preuve():
    page = TextePage(url="https://www.etngroup.com/mentions-legales", hash="h", texte=PAGE, source_cache_id=7,
                     recupere_le=datetime(2026, 12, 2, tzinfo=timezone.utc))
    gardes, _ = verifier_faits([FaitExtrait(champ="nom_legal", valeur="Électrotechnique de Normandie",
                                            citation="ETN - Electrotechnique de Normandie".replace("Electro", "Électro"))],
                               page, etape=0, version_prompt="v", modele="m")
    f = gardes[0]
    assert f.passage == "ETN – Électrotechnique de Normandie"
    assert f.preuve.source_cache_id == 7 and f.preuve.citation == f.passage
    assert f.preuve.ouvrir.startswith("https://www.etngroup.com/mentions-legales#:~:text=ETN%20%E2%80%93")


VIES = {"isValid": True, "requestDate": "2026-12-02", "valid": True, "name": "ENSTA"}
RNE = {"results": [{"siren": "111111111", "nom_raison_sociale": "AUTRE"},
                   {"siren": "670500412", "nom_raison_sociale": "ELECTROTECHNIQUE DE NORMANDIE",
                    "siege": {"code_postal": "76800"}, "finances": {"2025": {"ca": 41700000, "resultat_net": 1700000}}}]}
RDAP = {"events": [{"eventAction": "last changed", "eventDate": "2025-01-01T00:00:00Z"},
                   {"eventAction": "registration", "eventDate": "1999-10-08T00:00:00Z"}]}


def test_chemins_json():
    assert chemin_json(VIES, "valid") == "valid"
    assert chemin_json(RNE, "siren", "670500412") == "results.1.siren"
    assert chemin_json(RNE, None, "76800") == "results.1.siege.code_postal"
    assert chemin_json(RNE, "ca", dans="results.1.finances.2025") == "results.1.finances.2025.ca"
    assert chemin_json(RDAP, "eventAction", "registration") == "events.1.eventAction"
    assert chemin_json(RNE, "siren", "999") is None
    assert valeur_chemin(RNE, "results.1.finances.2025.ca") == 41700000
    try:
        valeur_chemin(RNE, "results.5.siren")
        assert False
    except KeyError:
        pass


def test_preuve_json_garde_le_chemin_et_la_valeur():
    rep = ReponseBrute(id=3, source="vies", cle="k", url="https://ec.europa.eu/taxation_customs/vies/rest-api/ms/FR/vat/1",
                       statut_http=200, recupere_le=datetime(2026, 12, 2, tzinfo=timezone.utc), hash="h", contenu="{}")
    p = preuve_json(rep, VIES, "valid", lien="https://ec.europa.eu/taxation_customs/vies/#/vat-validation")
    assert (p.champ_json, p.valeur, p.source_cache_id) == ("valid", "True", 3)
    assert p.ouvrir == p.lien_officiel


def test_liens_officiels():
    assert lien_officiel("siren", "670500412") == "https://recherche-entreprises.api.gouv.fr/search?q=670500412"
    assert lien_officiel("ytunnus", "2719467-7") == "https://tietopalvelu.ytj.fi/yritys/2719467-7"
    assert lien_officiel("krs", "0000349516").startswith("https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/0000349516")
    assert lien_officiel(None, None) is None
