"""Client HTTP commun à toutes les sources (DESIGN.md § 9).

1. Regarde d'abord sources_cache : réponse assez récente → relue sans appel.
2. Sinon appelle la source (limite de débit, nouvelles tentatives) et enregistre la réponse brute.
3. 200 et 404 « aucun résultat » sont enregistrés (ce sont des faits) ; une panne ne l'est jamais.
4. Panne après les essais → ancienne réponse datée (perimee=True), sinon SourceIndisponible.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import httpx

from ..modeles import ReponseBrute

log = logging.getLogger(__name__)

H = timedelta(hours=1)
J = timedelta(days=1)

# Durée de validité par source ; None = sans limite.
DUREES: dict[str, timedelta | None] = {
    "recherche_entreprises": 24 * H, "krs": 24 * H, "prh": 24 * H, "wl_mf": 24 * H,
    "bodacc": 24 * H, "vies": 24 * H, "sanctions_ue": 24 * H, "rappelconso": 24 * H,
    "recherche_web": 7 * J, "article": 7 * J, "safety_gate": 7 * J, "gleif": 7 * J,
    "page_site": 30 * J, "rdap": 30 * J, "comptes": 30 * J,
    "cpv": None, "groq": None, "commandcode": None,
}

# Requêtes par seconde au plus, par source.
DEBITS: dict[str, float] = {
    "recherche_entreprises": 7.0, "recherche_web": 3.0, "groq": 1.0, "commandcode": 5.0, "vies": 2.0,
    "krs": 3.0, "prh": 3.0, "gleif": 5.0, "bodacc": 5.0, "rdap": 2.0,
}

# Délai de lecture par source, en secondes (25 s par défaut). Un LLM qui raisonne peut mettre plus
# d'une minute (erreur observée : choix CPV groupé de DeepSeek coupé à 25 s → ReadTimeout).
DELAIS: dict[str, float] = {"commandcode": 120.0, "groq": 120.0}

STATUTS_A_REESSAYER = {429, 500, 502, 503, 504}


class SourceIndisponible(Exception):
    """Panne d'une source (après les essais) : ce n'est pas un fait sur le fournisseur."""

    def __init__(self, source: str, raison: str, statut_http: int | None = None, corps: str = ""):
        super().__init__(f"{source} indisponible : {raison}")
        self.source = source
        self.raison = raison
        self.statut_http = statut_http
        self.corps = corps  # début de la réponse d'erreur (ex. HTTP 400 : la raison donnée par l'API)


class ReponseInvalide(Exception):
    """La réponse a été reçue mais ne passe pas la validation (ex. JSON du LLM)."""


def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8", "replace")).hexdigest()


class LimiteDebit:
    def __init__(self, par_seconde: float):
        self.intervalle = 1.0 / par_seconde
        self._verrou = asyncio.Lock()
        self._dernier = 0.0

    async def attendre(self) -> None:
        async with self._verrou:
            attente = self._dernier + self.intervalle - time.monotonic()
            if attente > 0:
                await asyncio.sleep(attente)
            self._dernier = time.monotonic()


class ClientHTTP:
    def __init__(self, depot, transport: httpx.AsyncBaseTransport | None = None,
                 maintenant: Callable[[], datetime] | None = None,
                 attente_max_s: float = 60.0, attente_base_s: float = 1.0):
        self.depot = depot
        self._http = httpx.AsyncClient(
            transport=transport, timeout=httpx.Timeout(25.0), follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; supplier-vetting/0.1; prototype)"},
        )
        self._limites: dict[str, LimiteDebit] = {}
        self._maintenant = maintenant or (lambda: datetime.now(timezone.utc))
        self.attente_max_s = attente_max_s
        self.attente_base_s = attente_base_s

    async def fermer(self) -> None:
        await self._http.aclose()

    def _limite(self, source: str) -> LimiteDebit:
        if source not in self._limites:
            self._limites[source] = LimiteDebit(DEBITS.get(source, 5.0))
        return self._limites[source]

    async def obtenir(
        self, source: str, cle: str, url: str, *, methode: str = "GET",
        params: dict | None = None, corps: Any = None, entetes: dict | None = None,
        duree: timedelta | None | str = "defaut", essais: int = 3,
        valider: Callable[[str], bool] | None = None,
        nettoyer: Callable[[str], str] | None = None, accepter_404: bool = True,
    ) -> ReponseBrute:
        if duree == "defaut":
            duree = DUREES.get(source, 24 * H)
        ancienne = await self.depot.cache_lire(source, cle)
        if ancienne is not None:
            age = self._maintenant() - ancienne.recupere_le
            if duree is None or age <= duree:
                return ancienne.model_copy(update={"depuis_cache": True})

        try:
            reponse = await self._appeler(source, url, methode, params, corps, entetes, essais)
        except SourceIndisponible:
            if ancienne is not None:
                log.warning("%s en panne : ancienne réponse du %s gardée", source, ancienne.recupere_le)
                return ancienne.model_copy(update={"depuis_cache": True, "perimee": True})
            raise

        if reponse.status_code == 404 and not accepter_404:
            raise SourceIndisponible(source, "404", 404)
        texte = reponse.text
        if reponse.status_code == 200 and valider is not None and not valider(texte):
            raise ReponseInvalide(f"{source} : réponse invalide")
        rep = ReponseBrute(
            source=source, cle=cle, url=str(reponse.request.url) if reponse.request else url,
            statut_http=reponse.status_code, recupere_le=self._maintenant(), hash=empreinte(texte),
            contenu=texte,
            texte_nettoye=nettoyer(texte) if (nettoyer and reponse.status_code == 200) else None,
        )
        return await self.depot.cache_ecrire(rep)

    def _attente(self, rep: httpx.Response, essai: int) -> float:
        """Attente avant un nouvel essai : Retry-After, sinon l'en-tête de Groq
        x-ratelimit-reset-tokens (« 45.9s », « 1m2s »), sinon une attente qui double."""
        attente = self.attente_base_s * 2 ** essai
        retry_after = rep.headers.get("retry-after")
        if retry_after:
            try:
                return max(float(retry_after), attente)
            except ValueError:
                pass
        reset = rep.headers.get("x-ratelimit-reset-tokens")
        if rep.status_code == 429 and reset:
            m = re.fullmatch(r"(?:(\d+)m)?([\d.]+)?s?", reset.strip())
            if m:
                secondes = int(m.group(1) or 0) * 60 + float(m.group(2) or 0)
                return max(secondes + 1, attente)
        if rep.status_code == 429:
            return max(attente, 8 * self.attente_base_s)
        return attente

    async def _appeler(self, source, url, methode, params, corps, entetes, essais) -> httpx.Response:
        derniere_erreur = "inconnue"
        statut = None
        for essai in range(essais):
            await self._limite(source).attendre()
            try:
                rep = await self._http.request(
                    methode, url, params=params,
                    json=corps if not isinstance(corps, (str, bytes)) else None,
                    content=corps if isinstance(corps, (str, bytes)) else None,
                    headers=entetes, timeout=DELAIS.get(source, 25.0))
            except (httpx.TimeoutException, httpx.TransportError) as e:
                derniere_erreur = f"{type(e).__name__}"
                await asyncio.sleep(min(self.attente_base_s * 2 ** essai, self.attente_max_s))
                continue
            statut = rep.status_code
            if statut in (200, 404):
                return rep
            if statut in (401, 403):
                log.error("ALERTE ADMINISTRATEUR : %s refuse l'accès (HTTP %s)", source, statut)
                raise SourceIndisponible(source, f"accès refusé (HTTP {statut})", statut)
            if statut in STATUTS_A_REESSAYER:
                derniere_erreur = f"HTTP {statut}"
                await asyncio.sleep(min(self._attente(rep, essai), self.attente_max_s))
                continue
            # Autre code (400, 410…) : pas de nouvel essai.
            raise SourceIndisponible(source, f"HTTP {statut}", statut, corps=rep.text[:500])
        raise SourceIndisponible(source, derniere_erreur, statut)


def cle_requete(*morceaux: Any) -> str:
    """Clé de cache normalisée : minuscules, espaces simples."""
    return "|".join(" ".join(str(m).lower().split()) for m in morceaux if m is not None)


def cle_corps(corps: Any) -> str:
    return empreinte(json.dumps(corps, sort_keys=True, ensure_ascii=False))
