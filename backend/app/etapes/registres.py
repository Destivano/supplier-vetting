"""Registres officiels par pays (utilisés par l'étape 0, relus en cache par les étapes suivantes).

Chaque registre fournit :
- candidats(ctx, nom, sites_faits) → (candidats, sources, notes sur ce qui manque) ;
- entite(ctx, candidat, site, domaine) → (EntiteRetenue, sources).
"""

from __future__ import annotations

import re

from ..modeles import Candidat, EntiteRetenue, SourceUtilisee
from ..regles.etape0 import FaitsSite
from ..sources import recherche_entreprises as rne


class RegistreFR:
    nom = "API Recherche d'entreprises (registre français)"
    schema_id = "siren"

    async def candidats(self, ctx, nom: str, sites_faits: list[FaitsSite]):
        cands, sources, connus = [], [], set()
        # « nom » puis « nom France » : pour un nom court (ABB), la filiale française peut
        # être loin dans la première liste.
        for q in (nom, f"{nom} France"):
            resultats, rep = await rne.chercher_nom(ctx.http, q)
            sources.append(rep.source_utilisee(f"registre FR (recherche « {q} »)"))
            for r in resultats:
                if r.get("siren") and r["siren"] not in connus:
                    connus.add(r["siren"])
                    cands.append(rne.candidat(r, rep))
        # Le nom légal lu sur un site (avec son code postal) est aussi cherché dans le registre.
        paires = {(e.nom_legal, e.code_postal) for s in sites_faits for e in s.entites[:3]
                  if e.nom_legal and e.code_postal}
        requetes = []
        for nom_legal, code_postal in sorted(paires):
            for v in variantes_nom(nom_legal):
                if (v, code_postal) not in requetes:
                    requetes.append((v, code_postal))
        for nom_legal, code_postal in requetes[:10]:
            res2, rep2 = await rne.chercher_nom(ctx.http, nom_legal, code_postal)
            sources.append(rep2.source_utilisee(f"registre FR (« {nom_legal} », {code_postal})"))
            for r in res2:
                if r.get("siren") and r["siren"] not in connus:
                    connus.add(r["siren"])
                    cands.append(rne.candidat(r, rep2))
        # Un SIREN lu sur un site (et valide) est cherché directement dans le registre.
        for s in sites_faits:
            for i in s.identifiants:
                if i.schema_id == "siren" and i.valide and i.numero not in connus:
                    r, rep2 = await rne.chercher_siren(ctx.http, i.numero)
                    sources.append(rep2.source_utilisee(f"registre FR (SIREN {i.numero})"))
                    connus.add(i.numero)
                    if r:
                        cands.append(rne.candidat(r, rep2))
        return cands, sources, []

    async def entite(self, ctx, candidat: Candidat, site: str | None, domaine: str | None):
        r, rep = await rne.chercher_siren(ctx.http, candidat.numero)
        sources = [rep.source_utilisee(f"registre FR (SIREN {candidat.numero})")]
        if r is None:
            return EntiteRetenue(cle=f"fr:siren:{candidat.numero}", pays="FR", schema_id="siren",
                                 numero=candidat.numero, nom_legal=candidat.nom_legal,
                                 adresse=candidat.adresse, code_postal=candidat.code_postal,
                                 ville=candidat.ville, site=site, domaine=domaine,
                                 niveau_preuve=candidat.niveau), sources
        return rne.entite(r, rep, niveau=candidat.niveau, site=site, domaine=domaine), sources


def variantes_nom(nom: str) -> list[str]:
    """« ETN – Électrotechnique de Normandie » → [le nom entier, « Électrotechnique de Normandie »].

    Un sigle ou un tiret gêne parfois la recherche du registre.
    """
    morceaux = [m.strip() for m in re.split(r"[–—|/()]| - ", nom) if m.strip()]
    res = [nom.strip()]
    if len(morceaux) > 1:
        res.append(max(morceaux, key=len))
    return res


REGISTRES: dict[str, object] = {"FR": RegistreFR()}


def registre_pour(pays: str, sites_faits: list[FaitsSite]) -> str | None:
    """Registre à interroger. Pays « inconnu » : registre français si un site est français."""
    if pays in REGISTRES:
        return pays
    if pays == "inconnu":
        for s in sites_faits:
            if any(i.schema_id == "siren" and i.valide for i in s.identifiants):
                return "FR"
            if s.url.rstrip("/").endswith(".fr"):
                return "FR"
    return None


def source_erreur(nom: str, url: str, raison: str) -> SourceUtilisee:
    return SourceUtilisee(nom=nom, url=url, erreur=raison)
