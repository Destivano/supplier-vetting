"""Pologne (KRS) et Finlande (PRH, comptes iXBRL) : réponses réelles enregistrées."""

import json
from datetime import datetime, timezone
from pathlib import Path

from app.modeles import ReponseBrute, SourceUtilisee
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


# --- Registre français : erreur observée sur ABB le 02/12/2026 ---------------------------------
# Un site tiers (éditeur belge) donnait le code postal « 1170 ». La recherche « nom légal + code
# postal » envoyait ce code au registre français, qui répondait HTTP 400, et toute la recherche
# était perdue (ABB devenait NON VÉRIFIABLE).

async def test_registre_fr_code_postal_etranger_ignore_et_panne_secondaire_toleree(monkeypatch):
    from types import SimpleNamespace

    from app.etapes import registres
    from app.regles.etape0 import EntiteSite, FaitsSite
    from app.sources.client_http import SourceIndisponible

    appels = []

    class Rep:
        url, id, recupere_le = "https://recherche-entreprises.test", 1, None

        def source_utilisee(self, nom):
            return SourceUtilisee(nom=nom, url="https://recherche-entreprises.test")

    async def chercher_nom(http, nom, code_postal=None):
        appels.append((nom, code_postal))
        if code_postal:
            raise SourceIndisponible("recherche_entreprises", "HTTP 400", statut_http=400)
        return [{"siren": "335146312", "nom_raison_sociale": "ABB FRANCE", "siege": {"code_postal": "92500"}}], Rep()

    monkeypatch.setattr(registres.rne, "chercher_nom", chercher_nom)
    sites = [FaitsSite(url="https://www.pei-france.com/", entites=[
                 EntiteSite(nom_legal="TIMGlobal Media BV", code_postal="1170")]),
             FaitsSite(url="https://new.abb.com/", entites=[EntiteSite(nom_legal="ABB France", code_postal="92500")])]
    cands, _, notes, _ = await registres.RegistreFR().candidats(SimpleNamespace(http=None), "ABB", sites)
    assert all(cp != "1170" for _, cp in appels)  # code postal belge jamais envoyé
    assert [c.numero for c in cands] == ["335146312"]  # la panne secondaire ne fait rien perdre
    assert any("indisponible" in n for n in notes)
