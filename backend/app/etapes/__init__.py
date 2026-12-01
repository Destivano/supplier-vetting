"""Étapes 0 à 6. Même signature : async def etape_n(ctx) -> ResultatEtape."""

from __future__ import annotations

from ..extraction.llm import LLMIndisponible
from ..extraction.verificateur import verifier_faits
from ..modeles import FaitVerifie, TextePage


async def extraire_et_verifier(ctx, *, consigne: str, version_prompt: str, page: TextePage,
                               etape: int) -> tuple[list[FaitVerifie], list[dict], str | None]:
    """LLM extracteur puis vérificateur de citation.

    Renvoie (faits gardés, faits rejetés, erreur éventuelle du LLM).
    """
    try:
        bruts = await ctx.llm.extraire(consigne=consigne, version_prompt=version_prompt, texte=page,
                                       evaluation_id=ctx.evaluation_id, etape=etape)
    except LLMIndisponible as e:
        return [], [], str(e)
    gardes, rejetes = verifier_faits(bruts, page, etape=etape, version_prompt=version_prompt,
                                     modele=ctx.llm.modele)
    return gardes, rejetes, None
