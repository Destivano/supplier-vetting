"""Orchestrateur : pauses, reprise, arrêt, plafond, étape parallèle en panne (étapes simulées)."""

import asyncio
from datetime import date

from app.db import DepotMemoire
from app.modeles import (
    ActionAcheteur, Alerte, Candidat, DemandeEvaluation, EntiteRetenue, ResultatEtape, Statut,
)
from app.orchestrateur import Orchestrateur

V = Statut.VERIFIE


def fixe(n, statut, alertes=(), details=None, entite=None):
    async def etape(ctx):
        if entite is not None:
            ctx.entite = entite
        return ResultatEtape(etape=n, statut=statut, regle=f"R{n}",
                             alertes=[Alerte(code=a, message=a) for a in alertes], details=details or {})
    return etape


ENTITE = EntiteRetenue(cle="fr:siren:1", pays="FR", nom_legal="X")


def orch(depot, etapes, **kw):
    return Orchestrateur(depot, None, None, etapes, aujourdhui=lambda: date(2026, 12, 1), **kw)


async def creer(depot):
    return await depot.evaluation_creer(DemandeEvaluation(nom="X", pays="FR"))


def toutes(remplace=None):
    e = {0: fixe(0, Statut.IDENTIFIE, entite=ENTITE), 1: fixe(1, V), 2: fixe(2, V),
         3: fixe(3, V), 4: fixe(4, V), 5: fixe(5, V), 6: fixe(6, V)}
    e.update(remplace or {})
    return e


async def test_parcours_complet_favorable():
    depot = DepotMemoire()
    id_ = await creer(depot)
    await orch(depot, toutes()).executer(id_)
    ev = await depot.evaluation_lire(id_)
    assert ev["etat"] == "en_attente_decision" and ev["projet"]["libelle"] == "Favorable"
    assert set(ev["progression"].values()) == {"finie"}


async def test_pause_ambigu_puis_reprise():
    depot = DepotMemoire()
    id_ = await creer(depot)
    cand = Candidat(schema_id="siren", numero="309304616", nom_legal="REXEL FRANCE", niveau="D")
    appels = []

    async def entite_pour_candidat(ctx, c, r0):
        appels.append(c.numero)
        return EntiteRetenue(cle=f"fr:siren:{c.numero}", pays="FR", nom_legal=c.nom_legal)

    o = orch(depot, toutes({0: fixe(0, Statut.AMBIGU, details={"candidats": [cand.model_dump(mode="json")]})}),
             entite_pour_candidat=entite_pour_candidat)
    await o.executer(id_)
    ev = await depot.evaluation_lire(id_)
    assert ev["etat"] == "pause_identification" and ev["pause"]["type"] == "identification"
    assert 1 not in await depot.resultats_lire(id_)

    await depot.action_ajouter(ActionAcheteur(evaluation_id=id_, type="choix_pause",
                                              valeur={"pause": "identification", "candidat": "siren:309304616"}))
    await o.executer(id_)
    ev = await depot.evaluation_lire(id_)
    assert appels == ["309304616"]
    assert ev["entite_retenue"]["cle"] == "fr:siren:309304616"
    assert ev["etat"] == "en_attente_decision"


async def test_arret_cessee_produit_quand_meme_la_synthese():
    depot = DepotMemoire()
    id_ = await creer(depot)
    await orch(depot, toutes({1: fixe(1, Statut.NON_SATISFAIT)})).executer(id_)
    ev = await depot.evaluation_lire(id_)
    assert ev["projet"]["libelle"] == "Arrêté" and ev["arret"]["etape"] == 1
    assert set(await depot.resultats_lire(id_)) == {0, 1}


async def test_pause_sanctions_puis_meme_personne_arret():
    depot = DepotMemoire()
    id_ = await creer(depot)

    def reprise(r2, choix):
        r = r2.model_copy(deep=True)
        r.alertes, r.statut = [], Statut.NON_SATISFAIT
        r.details["reponses_acheteur"] = choix["reponses"]
        return r

    o = orch(depot, toutes({2: fixe(2, Statut.INFO_INSUFFISANTE, ["correspondance_sanction"])}),
             reprise_sanctions=reprise)
    await o.executer(id_)
    assert (await depot.evaluation_lire(id_))["etat"] == "pause_sanctions"
    await depot.action_ajouter(ActionAcheteur(evaluation_id=id_, type="choix_pause",
                                              valeur={"pause": "sanctions", "reponses": {"a": "meme"}}))
    await o.executer(id_)
    ev = await depot.evaluation_lire(id_)
    assert ev["projet"]["libelle"] == "Arrêté" and ev["arret"]["etape"] == 2


async def test_plafond_declare_applique_aux_etapes_suivantes():
    depot = DepotMemoire()
    id_ = await creer(depot)
    await orch(depot, toutes({0: fixe(0, Statut.NON_VERIFIABLE, entite=ENTITE)})).executer(id_)
    res = await depot.resultats_lire(id_)
    assert {res[n].statut for n in range(1, 7)} == {Statut.DECLARE}
    assert (await depot.evaluation_lire(id_))["plafond"] == "DÉCLARÉ"


async def test_etape_parallele_en_panne_ou_trop_longue():
    depot = DepotMemoire()
    id_ = await creer(depot)

    async def panne(ctx):
        raise RuntimeError("source cassée")

    async def lente(ctx):
        await asyncio.sleep(5)

    await orch(depot, toutes({3: panne, 6: lente}), delai_etape_s=0.2).executer(id_)
    res = await depot.resultats_lire(id_)
    assert res[3].statut == res[6].statut == Statut.INFO_INSUFFISANTE
    assert res[4].statut == res[5].statut == V  # les autres continuent
    assert (await depot.evaluation_lire(id_))["projet"]["libelle"] == "Favorable avec réserves"


async def test_etape5_apres_etape4():
    depot = DepotMemoire()
    id_ = await creer(depot)
    ordre = []

    def trace(n, attente=0.0):
        async def e(ctx):
            await asyncio.sleep(attente)
            ordre.append(n)
            return ResultatEtape(etape=n, statut=V)
        return e

    await orch(depot, toutes({3: trace(3, 0.05), 4: trace(4, 0.1), 5: trace(5), 6: trace(6, 0.02)})).executer(id_)
    assert ordre.index(5) > ordre.index(4)
    assert ordre[0] == 6  # 3, 4 et 6 en parallèle
