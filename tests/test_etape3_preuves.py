"""Étape 3 : chaque ligne renvoie à sa preuve (exemple de l'utilisateur : ENSTA Paris).

« TVA (VIES) : valide » → copie enregistrée de la réponse VIES, champ « valid » ; « Identifiant du
site » → la phrase du site qui contient le SIREN (page surlignée). Sans réseau.
"""

import json
from datetime import date, datetime, timezone

from app.contexte import ContexteEvaluation
from app.db import DepotMemoire
from app.etapes import etape3_fraude as e3
from app.extraction.verificateur import verifier_faits
from app.modeles import (
    DemandeEvaluation, EntiteRetenue, FaitExtrait, ReponseBrute, ResultatEtape, Statut, TextePage,
)
from app.preuves import valeur_chemin

QUAND = datetime(2026, 12, 2, tzinfo=timezone.utc)
SITE = "https://www.ensta.fr/"
TEXTE = "Mentions légales. ENSTA Paris, établissement public. SIRET : 197 513 214 00027. 828 boulevard des Maréchaux, 91120 Palaiseau."


async def stocker(depot, source, url, contenu):
    return await depot.cache_ecrire(ReponseBrute(source=source, cle=url, url=url, statut_http=200,
                                                 recupere_le=QUAND, hash="h", contenu=contenu))


async def test_tva_et_identifiant_du_site_ont_leur_preuve(monkeypatch):
    depot = DepotMemoire()
    registre = await stocker(depot, "recherche_entreprises", "https://recherche-entreprises.api.gouv.fr/search?q=197513214",
                             json.dumps({"results": [{"siren": "197513214", "date_creation": "1970-01-01",
                                                      "activite_principale": "85.42Z", "siege": {"code_postal": "91120"}}]}))
    vies = await stocker(depot, "vies", "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/FR/vat/63197513214",
                         json.dumps({"isValid": True, "valid": True, "name": "ENSTA"}))
    rdap = await stocker(depot, "rdap", "https://rdap.org/domain/ensta.fr",
                         json.dumps({"events": [{"eventAction": "registration", "eventDate": "1996-03-11T00:00:00Z"}]}))
    page_rep = await stocker(depot, "page_site", SITE + "mentions-legales", "<html>" + TEXTE + "</html>")

    async def faux_rdap(http, d):
        return "1996-03-11", rdap

    async def faux_vies(http, pays, numero):
        return True, vies

    monkeypatch.setattr(e3.rdap, "date_creation", faux_rdap)
    monkeypatch.setattr(e3.vies, "verifier", faux_vies)
    page = TextePage(url=SITE + "mentions-legales", hash="h", texte=TEXTE, source_cache_id=page_rep.id, recupere_le=QUAND)
    faits, _ = verifier_faits([FaitExtrait(champ="siret", valeur="197 513 214 00027",
                                           citation="SIRET : 197 513 214 00027")], page, etape=0, version_prompt="v", modele="m")
    r0 = ResultatEtape(etape=0, statut=Statut.IDENTIFIE, faits=faits, details={"sites": [{
        "url": SITE, "identifiants": [{"schema": "siren", "numero": "197513214", "valide": True}],
        "code_postal": "91120", "adresse": "828 boulevard des Maréchaux", "ville": "Palaiseau"}]})
    ctx = ContexteEvaluation(
        evaluation_id=1, demande=DemandeEvaluation(nom="ENSTA Paris", pays="FR"), depot=depot, http=None, llm=None,
        aujourdhui=date(2026, 12, 2), resultats={0: r0},
        entite=EntiteRetenue(cle="fr:siren:197513214", pays="FR", schema_id="siren", numero="197513214",
                             nom_legal="ENSTA PARIS", code_postal="91120", site=SITE, domaine="www.ensta.fr",
                             code_activite="85.42Z", date_creation="1970-01-01", source_registre_id=registre.id))
    r = await e3.etape3(ctx)
    lignes = {i["nom"]: i for i in r.details["indicateurs"]}

    tva = lignes["TVA (VIES)"]["preuves"][0]
    assert (tva["source_cache_id"], tva["champ_json"], tva["valeur"]) == (vies.id, "valid", "True")
    assert tva["ouvrir"] == "https://ec.europa.eu/taxation_customs/vies/#/vat-validation"

    ident = lignes["Identifiant du site"]["preuves"]
    assert ident[0]["citation"] == "SIRET : 197 513 214 00027" and ident[0]["source_cache_id"] == page_rep.id
    assert ident[0]["ouvrir"] == SITE + "mentions-legales#:~:text=SIRET%20%3A%20197%20513%20214%2000027"
    assert ident[1]["champ_json"] == "results.0.siren"  # et le même numéro dans le registre

    dom = lignes["Date de création du domaine"]["preuves"][0]
    assert dom["champ_json"] == "events.0.eventDate" and dom["ouvrir"] == "https://rdap.org/domain/ensta.fr"
    # Chaque chemin JSON existe dans la réponse enregistrée.
    for i in r.details["indicateurs"]:
        if i.get("statut"):
            assert i["preuves"], i["nom"]
        for p in i["preuves"]:
            if p.get("champ_json"):
                rep = await depot.cache_par_id(p["source_cache_id"])
                assert str(valeur_chemin(json.loads(rep.contenu), p["champ_json"])) == p["valeur"]
