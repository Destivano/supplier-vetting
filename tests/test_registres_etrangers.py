"""Pologne (KRS) et Finlande (PRH, comptes iXBRL) : réponses réelles enregistrées."""

import json
from datetime import datetime, timezone
from pathlib import Path

from app.modeles import ReponseBrute
from app.regles.etape1 import regle_etape1
from app.regles.etape4 import division_nace, nature_code
from app.sources import krs, prh

D = Path(__file__).parent / "donnees"
REP = ReponseBrute(source="x", cle="x", url="https://x", statut_http=200,
                   recupere_le=datetime(2026, 11, 28, tzinfo=timezone.utc), hash="h", contenu="{}", id=1)


def test_krs_int_technics():
    o = json.loads((D / "krs_int_technics.json").read_text(encoding="utf-8"))["odpis"]
    c = krs.candidat(o, REP)
    assert c.numero == "0000349516" and c.code_postal == "33-100" and c.actif
    e = krs.entite(o, REP, niveau="A", site=None, domaine=None)
    assert e.registre["nip"] == "9930606747" and e.date_creation == "2010-02-26"
    assert e.code_activite == "46.69.Z" and nature_code(division_nace(e.code_activite)) == "commerce de gros"
    assert "Pologne" in e.registre["finances_inaccessibles"]
    assert regle_etape1(e.registre["etat"], e.registre["procedures"], registre=krs.SOURCE).statut.value == "VÉRIFIÉ"


def test_prh_convertwell():
    c = json.loads((D / "prh_convertwell.json").read_text(encoding="utf-8"))["companies"][0]
    cand = prh.candidat(c, REP)
    assert cand.numero == "2719467-7" and cand.nom_legal == "Convertwell Oy Ab" and cand.actif
    e = prh.entite(c, REP, niveau="A", site=None, domaine=None)
    assert e.code_activite == "71202" and e.code_postal == "20660"
    assert e.registre["etat"] == "active" and e.registre["procedures"] == []


def test_comptes_ixbrl_convertwell():
    f = prh.lire_xbrl((D / "prh_convertwell_ixbrl_2025.xml").read_text(encoding="utf-8"))
    assert f["2025"] == {"ca": 476709.98, "resultat_net": -226718.35}
    assert f["2024"] == {"ca": 1582659.33, "resultat_net": 310094.68}
