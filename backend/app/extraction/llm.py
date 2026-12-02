"""Client LLM. Seul fichier qui connaît les fournisseurs de LLM.

Deux fournisseurs, choisis par LLM_FOURNISSEUR dans .env (même API compatible OpenAI) :
- « commandcode » (par défaut) : Command Code, modèle deepseek/deepseek-v4.1-flash (payant) ;
- « groq » : Groq, modèle openai/gpt-oss-120b (offre gratuite, limitée).

- Le LLM reçoit un texte nettoyé et renvoie des faits {champ, valeur, citation}. Jamais de statut.
- Le LLM est une source externe : il passe par le client HTTP (limite de débit, essais sur 429).
- Cache : même texte + même version du prompt + même modèle → réponse enregistrée, sans appel.
- JSON invalide → un seul nouvel essai, puis l'étape continue sans ces faits.
- Si le modèle renvoie aussi un raisonnement (champ à part, ou balises <think>), on ne garde
  que la réponse.
- Chaque vrai appel est écrit dans traces_llm (jetons, coût réel au prix du fournisseur, durée).
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from ..config import reglages
from ..modeles import FaitExtrait, TextePage
from ..sources.client_http import ClientHTTP, ReponseInvalide, SourceIndisponible, cle_corps, cle_requete

log = logging.getLogger(__name__)

CONSIGNE_COMMUNE = """Tu es un extracteur de faits. Tu lis un texte et tu recopies des informations.
Règles strictes :
- Réponds uniquement avec un objet JSON : {"faits": [{"champ": "...", "valeur": "...", "citation": "..."}]}.
- "citation" est un passage COPIÉ MOT POUR MOT du texte (au plus 200 caractères), qui contient la valeur.
- "valeur" est recopiée telle qu'elle apparaît dans la citation.
- N'invente rien. Si une information est absente, ne renvoie pas ce champ.
- Tu ne donnes jamais d'avis, de note ou de conclusion sur l'entreprise."""

# Sources du client HTTP qui sont des LLM (jamais montrées comme « sources » à l'acheteur).
SOURCES_LLM = {"commandcode", "groq"}


class LLMIndisponible(Exception):
    pass


@dataclass(frozen=True)
class Fournisseur:
    nom: str            # aussi le nom de la source dans le client HTTP et le cache
    modele: str
    url: str
    cle_api: str
    nom_cle: str        # nom de la variable d'environnement (pour les messages d'erreur)
    prix_entree: float  # USD par million de jetons
    prix_sortie: float
    prix_cache: float   # jetons d'entrée lus dans le cache du fournisseur
    options: dict       # champs propres au fournisseur ajoutés au corps de la requête


def fournisseur(nom: str | None = None) -> Fournisseur:
    nom = (nom or reglages.llm_fournisseur or "commandcode").lower()
    if nom == "groq":
        return Fournisseur("groq", reglages.groq_modele, reglages.groq_url, reglages.groq_api_key,
                           "GROQ_API_KEY", reglages.groq_prix_entree, reglages.groq_prix_sortie,
                           reglages.groq_prix_entree, {"reasoning_effort": "low"})
    return Fournisseur("commandcode", reglages.commandcode_modele, reglages.commandcode_url,
                       reglages.commandcode_api_key, "COMMANDCODE_API_KEY",
                       reglages.commandcode_prix_entree, reglages.commandcode_prix_sortie,
                       reglages.commandcode_prix_cache, {})


class _Reponse(BaseModel):
    faits: list[FaitExtrait]


_PENSEE = re.compile(r"<think>.*?</think>", re.S | re.I)
_BLOC = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.S)


def contenu_reponse(texte_http: str) -> Any:
    """Le JSON de la réponse du modèle, sans le raisonnement ni les balises ```json."""
    message = json.loads(texte_http)["choices"][0]["message"]
    contenu = _PENSEE.sub("", message.get("content") or "").strip()
    m = _BLOC.match(contenu)
    if m:
        contenu = m.group(1)
    return json.loads(contenu)


def _faits_valides(texte_http: str) -> bool:
    try:
        _Reponse.model_validate(contenu_reponse(texte_http))
        return True
    except (KeyError, IndexError, TypeError, ValueError, ValidationError):
        return False


def _objet_json(texte_http: str) -> bool:
    try:
        return isinstance(contenu_reponse(texte_http), dict)
    except (KeyError, IndexError, TypeError, ValueError):
        return False


class ClientLLM:
    def __init__(self, http: ClientHTTP, depot, modele: str | None = None,
                 cle_api: str | None = None, url: str | None = None, fournisseur_llm: str | None = None):
        self.http = http
        self.depot = depot
        self.f = fournisseur(fournisseur_llm)
        self.modele = modele or self.f.modele
        self.cle_api = cle_api if cle_api is not None else self.f.cle_api
        self.url = url or self.f.url

    @property
    def configure(self) -> bool:
        return bool(self.cle_api)

    def _corps(self, systeme: str, utilisateur: str) -> dict:
        return {
            "model": self.modele, "temperature": 0, **self.f.options,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": systeme},
                         {"role": "user", "content": utilisateur}],
        }

    async def _appeler(self, cle: str, corps: dict, valider):
        return await self.http.obtenir(
            self.f.nom, cle, self.url, methode="POST", corps=corps,
            entetes={"Authorization": f"Bearer {self.cle_api}"}, essais=6,
            valider=valider, accepter_404=False)

    async def extraire(self, *, consigne: str, version_prompt: str, texte: TextePage,
                       evaluation_id: int | None, etape: int) -> list[FaitExtrait]:
        """Renvoie les faits bruts (à passer ensuite au vérificateur de citation)."""
        if not self.cle_api:
            raise LLMIndisponible(f"{self.f.nom_cle} manquante")
        for relance in (False, True):
            utilisateur = f"URL : {texte.url}\n\nTEXTE :\n<<<\n{texte.texte}\n>>>"
            if relance:
                utilisateur += "\n\nTa réponse précédente n'était pas un JSON valide. Réponds seulement avec le JSON demandé."
            corps = self._corps(CONSIGNE_COMMUNE + "\n\n" + consigne, utilisateur)
            cle = cle_requete(self.modele, version_prompt, texte.hash, "relance" if relance else "")
            debut = time.monotonic()
            try:
                rep = await self._appeler(cle, corps, _faits_valides)
            except ReponseInvalide:
                log.warning("LLM : JSON invalide (étape %s, %s)", etape, texte.url)
                continue
            except SourceIndisponible as e:
                if e.statut_http == 400:
                    # Groq renvoie 400 quand le modèle ne produit pas un JSON valide en mode JSON.
                    log.warning("LLM : HTTP 400, JSON non produit (étape %s, %s)", etape, texte.url)
                    continue
                raise LLMIndisponible(str(e)) from e
            if not rep.depuis_cache:
                await self._tracer(rep.json_contenu(), evaluation_id, etape, version_prompt,
                                   int((time.monotonic() - debut) * 1000))
            faits = _Reponse.model_validate(contenu_reponse(rep.contenu)).faits
            return [f.model_copy(update={"url": texte.url}) for f in faits]
        raise LLMIndisponible("JSON invalide deux fois : page lue sans faits")

    async def completer_json(self, *, consigne: str, message: str, version_prompt: str,
                             evaluation_id: int | None, etape: int | None) -> dict[str, Any]:
        """Appel libre qui renvoie un objet JSON (assistant de correction, choix CPV)."""
        if not self.cle_api:
            raise LLMIndisponible(f"{self.f.nom_cle} manquante")
        corps = self._corps(consigne, message)
        debut = time.monotonic()
        try:
            rep = await self._appeler(cle_requete(self.modele, version_prompt, cle_corps(corps)),
                                      corps, _objet_json)
        except (SourceIndisponible, ReponseInvalide) as e:
            raise LLMIndisponible(str(e)) from e
        if not rep.depuis_cache:
            await self._tracer(rep.json_contenu(), evaluation_id, etape, version_prompt,
                               int((time.monotonic() - debut) * 1000))
        return contenu_reponse(rep.contenu)

    def cout(self, usage: dict) -> float:
        entree = int(usage.get("prompt_tokens") or 0)
        sortie = int(usage.get("completion_tokens") or 0)
        en_cache = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        return ((entree - en_cache) * self.f.prix_entree + en_cache * self.f.prix_cache
                + sortie * self.f.prix_sortie) / 1_000_000

    async def _tracer(self, donnees: dict, evaluation_id, etape, version_prompt, duree_ms) -> None:
        usage = donnees.get("usage") or {}
        await self.depot.trace_ajouter({
            "evaluation_id": evaluation_id, "etape": etape, "modele": self.modele,
            "version_prompt": version_prompt,
            "jetons_entree": int(usage.get("prompt_tokens") or 0),
            "jetons_sortie": int(usage.get("completion_tokens") or 0),
            "cout": self.cout(usage), "duree_ms": duree_ms,
        })
