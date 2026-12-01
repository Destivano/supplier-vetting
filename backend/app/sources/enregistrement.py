"""Enregistrement et rejeu des réponses HTTP (tests d'intégration).

- TransportEnregistreur : laisse passer les requêtes et garde chaque réponse dans un fichier JSON.
- TransportRejoueur : rejoue ce fichier, sans réseau. Une requête inconnue → erreur réseau
  (la source est alors traitée comme en panne, comme en vrai).

La clé d'une requête est : méthode + URL + empreinte du corps. Les en-têtes (où sont les clés
d'API) ne sont jamais enregistrés.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx


def cle(requete: httpx.Request) -> str:
    corps = requete.content or b""
    return f"{requete.method} {requete.url} {hashlib.sha1(corps).hexdigest()[:16]}"


class TransportEnregistreur(httpx.AsyncBaseTransport):
    def __init__(self, chemin: str | Path, ignorer: tuple[str, ...] = ()):
        self.chemin = Path(chemin)
        self.ignorer = ignorer
        self.reponses: dict[str, dict] = (
            json.loads(self.chemin.read_text(encoding="utf-8")) if self.chemin.exists() else {})
        self._interne = httpx.AsyncHTTPTransport(retries=0)

    async def handle_async_request(self, requete: httpx.Request) -> httpx.Response:
        rep = await self._interne.handle_async_request(requete)
        contenu = await rep.aread()
        if not any(i in str(requete.url) for i in self.ignorer) and rep.status_code in (200, 404):
            self.reponses[cle(requete)] = {
                "statut": rep.status_code,
                "type": rep.headers.get("content-type", ""),
                "texte": contenu.decode(rep.encoding or "utf-8", "replace"),
            }
            self.chemin.write_text(json.dumps(self.reponses, ensure_ascii=False, indent=0),
                                   encoding="utf-8")
        entetes = {k: v for k, v in rep.headers.items()
                   if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")}
        return httpx.Response(rep.status_code, headers=entetes, content=contenu, request=requete)


class TransportRejoueur(httpx.AsyncBaseTransport):
    def __init__(self, chemin: str | Path | None = None, reponses: dict | None = None,
                 supplementaires: dict[str, tuple[int, str]] | None = None):
        self.reponses = dict(reponses or {})
        if chemin:
            self.reponses.update(json.loads(Path(chemin).read_text(encoding="utf-8")))
        # URL (préfixe) → (statut, texte) : pour remplacer une grosse réponse par un extrait.
        self.supplementaires = supplementaires or {}
        self.inconnues: list[str] = []

    async def handle_async_request(self, requete: httpx.Request) -> httpx.Response:
        url = str(requete.url)
        for prefixe, (statut, texte) in self.supplementaires.items():
            if url.startswith(prefixe):
                return httpx.Response(statut, text=texte, request=requete)
        r = self.reponses.get(cle(requete))
        if r is None:
            self.inconnues.append(cle(requete))
            raise httpx.ConnectError("réponse non enregistrée", request=requete)
        return httpx.Response(r["statut"], headers={"content-type": r["type"] or "text/plain"},
                              content=r["texte"].encode("utf-8"), request=requete)
