"""Registres officiels par pays (utilisés par l'étape 0, relus en cache par les étapes suivantes).

Chaque registre fournit :
- candidats(ctx, nom, sites_faits) → (candidats, sources, notes sur ce qui manque) ;
- entite(ctx, candidat, site, domaine) → (EntiteRetenue, sources).
"""

from __future__ import annotations

import re

from ..modeles import Candidat, EntiteRetenue, SourceUtilisee
from ..regles.etape0 import FaitsSite
from ..regles.etape0 import numeros_tiers
from ..sources import krs, prh, recherche_entreprises as rne
from ..sources.client_http import SourceIndisponible
from ..sources.recherche_web import rechercher


class RegistreFR:
    nom = "API Recherche d'entreprises (registre français)"
    schema_id = "siren"

    async def candidats(self, ctx, nom: str, sites_faits: list[FaitsSite]):
        cands, sources, connus, notes = [], [], set(), []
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
        # Seulement un code postal français (5 chiffres) : erreur observée, le code belge « 1170 »
        # d'un site tiers faisait refuser la requête (HTTP 400) et perdre tous les candidats d'ABB.
        paires = {(e.nom_legal, e.code_postal) for s in sites_faits for e in s.entites[:3]
                  if e.nom_legal and e.code_postal and re.fullmatch(r"\d{5}", e.code_postal.strip())}
        requetes = []
        for nom_legal, code_postal in sorted(paires):
            for v in variantes_nom(nom_legal):
                if (v, code_postal) not in requetes:
                    requetes.append((v, code_postal))
        for nom_legal, code_postal in requetes[:10]:
            try:
                res2, rep2 = await rne.chercher_nom(ctx.http, nom_legal, code_postal)
            except SourceIndisponible as e:  # recherche secondaire : on garde les autres candidats
                notes.append(f"recherche « {nom_legal} », {code_postal} indisponible ({e.raison})")
                continue
            sources.append(rep2.source_utilisee(f"registre FR (« {nom_legal} », {code_postal})"))
            for r in res2:
                if r.get("siren") and r["siren"] not in connus:
                    connus.add(r["siren"])
                    cands.append(rne.candidat(r, rep2))
        # Un SIREN lu sur un site (et valide) est cherché directement dans le registre.
        for s in sites_faits:
            for i in s.identifiants:
                if i.schema_id == "siren" and i.valide and i.numero not in connus:
                    try:
                        r, rep2 = await rne.chercher_siren(ctx.http, i.numero)
                    except SourceIndisponible as e:
                        notes.append(f"recherche du SIREN {i.numero} indisponible ({e.raison})")
                        continue
                    sources.append(rep2.source_utilisee(f"registre FR (SIREN {i.numero})"))
                    connus.add(i.numero)
                    if r:
                        cands.append(rne.candidat(r, rep2))
        return cands, sources, notes, set()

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


class RegistrePL:
    """KRS : l'API officielle ne cherche que par numéro. Les numéros viennent du site (KRS, NIP,
    REGON → liste blanche) ou de sources tierces (recherche « nom KRS » : niveau C au mieux)."""
    nom = "KRS (registre polonais)"
    schema_id = "krs"

    async def candidats(self, ctx, nom: str, sites_faits: list[FaitsSite]):
        sources, notes, numeros = [], ["le KRS ne permet pas la recherche par nom (API officielle par numéro seulement)"], []
        for s in sites_faits:
            for i in s.identifiants:
                if not i.valide:
                    continue
                if i.schema_id == "krs":
                    numeros.append(i.numero)
                elif i.schema_id in ("nip", "regon"):
                    try:
                        n, rep = await krs.krs_depuis(ctx.http, i.schema_id, i.numero, ctx.aujourdhui)
                        sources.append(rep.source_utilisee(f"liste blanche TVA ({i.schema_id.upper()} {i.numero})"))
                        if n:
                            numeros.append(n)
                    except SourceIndisponible as e:
                        sources.append(source_erreur("liste blanche TVA", krs.URL_WL, e.raison))
        tiers: set[str] = set()
        try:
            res, rep = await rechercher(ctx.http, f"{nom} KRS", 10)
            sources.append(rep.source_utilisee(f"recherche web « {nom} KRS »"))
            tiers = numeros_tiers([f"{r.get('url', '')} {r.get('title', '')} {r.get('content', '')}" for r in res], "krs")
        except SourceIndisponible as e:
            notes.append(f"recherche des numéros KRS indisponible ({e.raison})")
        cands = []
        for n in list(dict.fromkeys(numeros + sorted(tiers)))[:5]:
            o, rep = await krs.odpis(ctx.http, n)
            sources.append(rep.source_utilisee(f"KRS {n}"))
            if o:
                cands.append(krs.candidat(o, rep))
        return cands, sources, notes, tiers

    async def entite(self, ctx, candidat: Candidat, site: str | None, domaine: str | None):
        o, rep = await krs.odpis(ctx.http, candidat.numero)
        return krs.entite(o, rep, niveau=candidat.niveau, site=site, domaine=domaine), [rep.source_utilisee(f"KRS {candidat.numero}")]


class RegistreFI:
    nom = "PRH (registre finlandais)"
    schema_id = "ytunnus"

    async def candidats(self, ctx, nom: str, sites_faits: list[FaitsSite]):
        res, rep = await prh.chercher_nom(ctx.http, nom)
        sources = [rep.source_utilisee(f"PRH (recherche « {nom} »)")]
        cands = [prh.candidat(c, rep) for c in res if c.get("businessId")]
        connus = {c.numero for c in cands}
        for s in sites_faits:
            for i in s.identifiants:
                if i.schema_id == "ytunnus" and i.valide and i.numero not in connus:
                    c, rep2 = await prh.chercher_ytunnus(ctx.http, i.numero)
                    sources.append(rep2.source_utilisee(f"PRH (Y-tunnus {i.numero})"))
                    connus.add(i.numero)
                    if c:
                        cands.append(prh.candidat(c, rep2))
        return cands, sources, [], set()

    async def entite(self, ctx, candidat: Candidat, site: str | None, domaine: str | None):
        c, rep = await prh.chercher_ytunnus(ctx.http, candidat.numero)
        sources = [rep.source_utilisee(f"PRH (Y-tunnus {candidat.numero})")]
        e = prh.entite(c, rep, niveau=candidat.niveau, site=site, domaine=domaine)
        finances, srcs = await prh.comptes(ctx.http, candidat.numero)
        e.registre["finances"] = finances
        e.registre["source_finances"] = "PRH : comptes annuels iXBRL (données ouvertes)"
        e.registre["sources_finances"] = srcs
        if not finances:
            e.registre["finances_inaccessibles"] = "aucun compte iXBRL déposé au PRH"
        return e, sources


REGISTRES: dict[str, object] = {"FR": RegistreFR(), "PL": RegistrePL(), "FI": RegistreFI()}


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
