"""Client LLM (Groq, modèle openai/gpt-oss-120b). Seul fichier qui connaît le fournisseur.

- Le LLM reçoit un texte nettoyé et renvoie des faits {champ, valeur, citation}. Jamais de statut.
- Groq est une source externe : il passe par le client HTTP (limite de débit, essais sur 429).
- Cache : même texte + même version du prompt + même modèle → réponse enregistrée, sans appel.
- JSON invalide → un seul nouvel essai, puis l'étape continue sans ces faits.
- Chaque vrai appel est écrit dans traces_llm (jetons, coût estimé, durée).
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from pydantic import BaseModel, ValidationError

from ..config import reglages
from ..modeles import FaitExtrait, TextePage
from ..sources.client_http import ClientHTTP, ReponseInvalide, SourceIndisponible, cle_requete

log = logging.getLogger(__name__)

CONSIGNE_COMMUNE = """Tu es un extracteur de faits. Tu lis un texte et tu recopies des informations.
Règles strictes :
- Réponds uniquement avec un objet JSON : {"faits": [{"champ": "...", "valeur": "...", "citation": "..."}]}.
- "citation" est un passage COPIÉ MOT POUR MOT du texte (au plus 200 caractères), qui contient la valeur.
- "valeur" est recopiée telle qu'elle apparaît dans la citation.
- N'invente rien. Si une information est absente, ne renvoie pas ce champ.
- Tu ne donnes jamais d'avis, de note ou de conclusion sur l'entreprise."""


class LLMIndisponible(Exception):
    pass


class _Reponse(BaseModel):
    faits: list[FaitExtrait]


def _contenu_valide(texte_http: str) -> bool:
    try:
        contenu = json.loads(texte_http)["choices"][0]["message"]["content"]
        _Reponse.model_validate(json.loads(contenu))
        return True
    except (KeyError, IndexError, TypeError, ValueError, ValidationError):
        return False


class ClientLLM:
    def __init__(self, http: ClientHTTP, depot, modele: str | None = None,
                 cle_api: str | None = None, url: str | None = None):
        self.http = http
        self.depot = depot
        self.modele = modele or reglages.groq_modele
        self.cle_api = cle_api if cle_api is not None else reglages.groq_api_key
        self.url = url or reglages.groq_url

    def _corps(self, consigne: str, texte: TextePage, relance: bool) -> dict:
        utilisateur = f"URL : {texte.url}\n\nTEXTE :\n<<<\n{texte.texte}\n>>>"
        if relance:
            utilisateur += "\n\nTa réponse précédente n'était pas un JSON valide. Réponds seulement avec le JSON demandé."
        return {
            "model": self.modele,
            "temperature": 0,
            "reasoning_effort": "low",
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": CONSIGNE_COMMUNE + "\n\n" + consigne},
                {"role": "user", "content": utilisateur},
            ],
        }

    async def extraire(self, *, consigne: str, version_prompt: str, texte: TextePage,
                       evaluation_id: int | None, etape: int) -> list[FaitExtrait]:
        """Renvoie les faits bruts (à passer ensuite au vérificateur de citation)."""
        if not self.cle_api:
            raise LLMIndisponible("GROQ_API_KEY manquante")
        for relance in (False, True):
            corps = self._corps(consigne, texte, relance)
            cle = cle_requete(self.modele, version_prompt, texte.hash, "relance" if relance else "")
            debut = time.monotonic()
            try:
                rep = await self.http.obtenir(
                    "groq", cle, self.url, methode="POST", corps=corps,
                    entetes={"Authorization": f"Bearer {self.cle_api}"}, essais=6,
                    valider=_contenu_valide, accepter_404=False)
            except ReponseInvalide:
                log.warning("LLM : JSON invalide (étape %s, %s)", etape, texte.url)
                continue
            except SourceIndisponible as e:
                if e.statut_http == 400:
                    # Groq renvoie 400 quand le modèle ne produit pas un JSON valide en mode JSON.
                    log.warning("LLM : HTTP 400, JSON non produit (étape %s, %s)", etape, texte.url)
                    continue
                raise LLMIndisponible(str(e)) from e
            donnees = rep.json_contenu()
            if not rep.depuis_cache:
                await self._tracer(donnees, evaluation_id, etape, version_prompt,
                                   int((time.monotonic() - debut) * 1000))
            contenu = json.loads(donnees["choices"][0]["message"]["content"])
            faits = _Reponse.model_validate(contenu).faits
            return [f.model_copy(update={"url": texte.url}) for f in faits]
        raise LLMIndisponible("JSON invalide deux fois : page lue sans faits")

    async def completer_json(self, *, consigne: str, message: str, version_prompt: str,
                             evaluation_id: int | None, etape: int | None) -> dict[str, Any]:
        """Appel libre qui renvoie un objet JSON (assistant de correction)."""
        if not self.cle_api:
            raise LLMIndisponible("GROQ_API_KEY manquante")
        corps = {
            "model": self.modele, "temperature": 0, "reasoning_effort": "low",
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": consigne},
                         {"role": "user", "content": message}],
        }

        def valide(t: str) -> bool:
            try:
                json.loads(json.loads(t)["choices"][0]["message"]["content"])
                return True
            except (KeyError, IndexError, TypeError, ValueError):
                return False

        from ..sources.client_http import cle_corps
        debut = time.monotonic()
        try:
            rep = await self.http.obtenir(
                "groq", cle_requete(self.modele, version_prompt, cle_corps(corps)), self.url,
                methode="POST", corps=corps, entetes={"Authorization": f"Bearer {self.cle_api}"},
                essais=6, valider=valide, accepter_404=False)
        except (SourceIndisponible, ReponseInvalide) as e:
            raise LLMIndisponible(str(e)) from e
        donnees = rep.json_contenu()
        if not rep.depuis_cache:
            await self._tracer(donnees, evaluation_id, etape, version_prompt,
                               int((time.monotonic() - debut) * 1000))
        return json.loads(donnees["choices"][0]["message"]["content"])

    async def _tracer(self, donnees: dict, evaluation_id, etape, version_prompt, duree_ms) -> None:
        usage = donnees.get("usage") or {}
        entree = int(usage.get("prompt_tokens") or 0)
        sortie = int(usage.get("completion_tokens") or 0)
        cout = (entree * reglages.prix_entree_par_million
                + sortie * reglages.prix_sortie_par_million) / 1_000_000
        await self.depot.trace_ajouter({
            "evaluation_id": evaluation_id, "etape": etape, "modele": self.modele,
            "version_prompt": version_prompt, "jetons_entree": entree, "jetons_sortie": sortie,
            "cout": cout, "duree_ms": duree_ms,
        })
