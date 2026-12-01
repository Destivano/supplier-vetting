"""Étape 2 · Sanctions : l'entreprise, ses dirigeants ou sa société mère sont-ils sur la liste UE ?

Sources : la liste consolidée UE (téléchargée une fois par jour) ; les dirigeants et la société
mère sont relus dans l'EntiteRetenue (réponses en cache de l'étape 0). Pas de LLM.
"""

from __future__ import annotations

from ..contexte import ContexteEvaluation
from ..modeles import ResultatEtape, Statut
from ..regles.etape2 import IndexListe, NomCompare, apres_reponse, comparer
from ..sources.client_http import SourceIndisponible

_index_cache: dict[int, IndexListe] = {}


def noms_a_comparer(ctx: ContexteEvaluation) -> list[NomCompare]:
    e = ctx.entite
    noms: list[NomCompare] = []

    def ajouter(n: NomCompare) -> None:
        if n.nom and not any(x.nom.lower() == n.nom.lower() and x.personne == n.personne for x in noms):
            noms.append(n)

    ajouter(NomCompare(ctx.demande.nom, "entreprise (nom demandé)"))
    if e:
        ajouter(NomCompare(e.nom_legal, "entreprise (nom légal)"))
        for d in e.dirigeants:
            if d.type == "morale":
                ajouter(NomCompare(d.nom, f"dirigeant ({d.qualite or 'personne morale'})"))
            else:
                prenom = (d.prenoms or "").split(" ")[0]
                ajouter(NomCompare(f"{prenom} {d.nom}".strip(), f"dirigeant ({d.qualite or 'personne'})",
                                   personne=True, annee_naissance=d.annee_naissance))
        for m in e.societe_mere:
            ajouter(NomCompare(m.get("nom") or "", f"société mère ({m.get('relation')})"))
    return noms


async def etape2(ctx: ContexteEvaluation) -> ResultatEtape:
    try:
        date_liste, entrees, source = await ctx.sanctions.obtenir()
    except SourceIndisponible as e:
        return ResultatEtape(etape=2, statut=Statut.INFO_INSUFFISANTE, regle="R2.6",
                             raisons=["liste UE des sanctions indisponible"],
                             manque=[f"liste UE des sanctions ({e.raison})"])
    index = _index_cache.get(id(entrees))
    if index is None:
        _index_cache.clear()
        index = _index_cache[id(entrees)] = IndexListe(entrees)
    noms = noms_a_comparer(ctx)
    c = comparer(noms, index, date_liste)
    manque = []
    if ctx.entite and ctx.entite.schema_id == "krs":
        manque.append("noms des dirigeants masqués dans le KRS : seuls l'entreprise et la société mère sont comparées")
    if ctx.entite and not ctx.entite.schema_id:
        manque.append("dirigeants inconnus (pas de registre accessible)")
    return ResultatEtape(
        etape=2, statut=c.statut, regle=c.regle, raisons=c.raisons, alertes=c.alertes,
        manque=manque, sources=[source],
        details={"date_liste": date_liste, "noms_compares": [n.__dict__ for n in noms],
                 "correspondances": c.correspondances, "ecartees": c.ecartees,
                 "perimetre": "liste consolidée UE seulement (pas ONU, OFAC, Royaume-Uni ; règle des 50 % non couverte)"},
        details_internes={"scores": c.scores},
    )


def reprise_sanctions(r2: ResultatEtape, choix: dict) -> ResultatEtape:
    return apres_reponse(r2, choix)
