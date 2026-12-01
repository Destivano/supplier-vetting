"""Vérificateur de citation (DESIGN.md § 10)."""

from app.extraction.verificateur import verifier_fait, verifier_faits
from app.modeles import FaitExtrait, TextePage

TEXTE = ("ELECTROTECHNIQUE DE NORMANDIE, SARL au capital de 1 000 000 €, "
         "RCS Rouen 670 500 412. Siège : 115 rue Edmée Chandon, 76800 Saint-Étienne-du-Rouvray. "
         "L’entreprise est fabricant d’armoires électriques.")


def fait(valeur, citation, champ="x"):
    return FaitExtrait(champ=champ, valeur=valeur, citation=citation, url="https://etn.test")


def test_citation_exacte_gardee():
    assert verifier_fait(fait("670 500 412", "RCS Rouen 670 500 412"), TEXTE)[0]


def test_espaces_et_apostrophes_differents_gardee():
    # apostrophe droite au lieu de typographique, espaces multiples, casse différente
    ok, _ = verifier_fait(fait("fabricant", "l'entreprise   est FABRICANT d'armoires"), TEXTE)
    assert ok


def test_valeur_sans_espaces_gardee():
    assert verifier_fait(fait("670500412", "RCS Rouen 670 500 412", "siren"), TEXTE)[0]


def test_citation_inventee_rejetee():
    ok, raison = verifier_fait(fait("670500412", "SIREN 670500412 certifié ISO 9001"), TEXTE)
    assert not ok and raison == "citation absente du texte"


def test_valeur_absente_de_la_citation_rejetee():
    ok, raison = verifier_fait(fait("Paris", "RCS Rouen 670 500 412"), TEXTE)
    assert not ok and raison == "valeur absente de la citation"


def test_verifier_faits_compte_les_rejets():
    page = TextePage(url="https://etn.test", hash="h", texte=TEXTE, source_cache_id=7)
    gardes, rejetes = verifier_faits(
        [fait("670 500 412", "RCS Rouen 670 500 412", "siren"), fait("ISO 9001", "ISO 9001")],
        page, etape=0, version_prompt="v", modele="m")
    assert len(gardes) == 1 and gardes[0].source_cache_id == 7 and gardes[0].hash_texte == "h"
    assert len(rejetes) == 1 and rejetes[0]["champ"] == "x"
