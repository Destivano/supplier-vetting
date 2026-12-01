"""Pages du site du fournisseur (téléchargées une fois, gardées 30 jours)."""

from __future__ import annotations

from ..extraction.texte import texte_complet, texte_principal
from ..modeles import ReponseBrute, TextePage
from .client_http import ClientHTTP, SourceIndisponible, cle_requete, empreinte


async def telecharger(http: ClientHTTP, url: str) -> ReponseBrute | None:
    try:
        rep = await http.obtenir("page_site", cle_requete(url.rstrip("/")), url, essais=2,
                                 nettoyer=texte_complet)
    except SourceIndisponible:
        return None
    if rep.statut_http != 200 or "<" not in rep.contenu[:2000]:
        return None
    return rep


def texte_page(rep: ReponseBrute, complet: bool) -> TextePage | None:
    texte = (rep.texte_nettoye or texte_complet(rep.contenu)) if complet else texte_principal(rep.contenu)
    if not texte or len(texte) < 30:
        return None
    return TextePage(url=rep.url, hash=empreinte(texte), texte=texte, source_cache_id=rep.id,
                     recupere_le=rep.recupere_le)


def reduire(page: TextePage, texte_reduit: str) -> TextePage:
    """Même page, texte raccourci (le hash suit le texte envoyé au LLM)."""
    if texte_reduit == page.texte:
        return page
    return page.model_copy(update={"texte": texte_reduit, "hash": empreinte(texte_reduit)})
