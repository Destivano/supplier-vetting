"""Enregistrement et rejeu des réponses HTTP (tests d'intégration).

- TransportEnregistreur : laisse passer les requêtes et garde chaque réponse dans un fichier JSON.
- TransportRejoueur : rejoue ce fichier, sans réseau. Une requête inconnue → erreur réseau
  (la source est alors traitée comme en panne, comme en vrai).

La clé d'une requête est : méthode + URL + empreinte du corps. Les en-têtes (où sont les clés
d'API) ne sont jamais enregistrés.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import httpx


REDIRECTIONS = (301, 302, 303, 307, 308)


def lire(chemin: Path) -> dict:
    if chemin.suffix == ".gz":
        return json.loads(gzip.decompress(chemin.read_bytes()).decode("utf-8"))
    return json.loads(chemin.read_text(encoding="utf-8"))


def ecrire(chemin: Path, donnees: dict) -> None:
    texte = json.dumps(donnees, ensure_ascii=False, indent=0)
    if chemin.suffix == ".gz":
        chemin.write_bytes(gzip.compress(texte.encode("utf-8"), mtime=0))
    else:
        chemin.write_text(texte, encoding="utf-8")


def cle(requete: httpx.Request) -> str:
    corps = requete.content or b""
    return f"{requete.method} {requete.url} {hashlib.sha1(corps).hexdigest()[:16]}"


class TransportEnregistreur(httpx.AsyncBaseTransport):
    def __init__(self, chemin: str | Path, ignorer: tuple[str, ...] = ()):
        self.chemin = Path(chemin)
        self.ignorer = ignorer
        self.reponses: dict[str, dict] = lire(self.chemin) if self.chemin.exists() else {}
        self._interne = httpx.AsyncHTTPTransport(retries=0)

    async def handle_async_request(self, requete: httpx.Request) -> httpx.Response:
        await requete.aread()
        rep = await self._interne.handle_async_request(requete)
        contenu = await rep.aread()
        # Toutes les réponses sont gardées (la dernière par requête), erreurs comprises : le rejeu
        # suit ainsi le même chemin (ex. 400 de Groq puis nouvel essai, refus d'une source).
        if not any(i in str(requete.url) for i in self.ignorer):
            self.reponses[cle(requete)] = {
                "statut": rep.status_code,
                "type": rep.headers.get("content-type", ""),
                "location": rep.headers.get("location"),
                "texte": contenu.decode(rep.encoding or "utf-8", "replace"),
            }
            ecrire(self.chemin, self.reponses)
        entetes = {k: v for k, v in rep.headers.items()
                   if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")}
        return httpx.Response(rep.status_code, headers=entetes, content=contenu, request=requete)


class TransportRejoueur(httpx.AsyncBaseTransport):
    def __init__(self, chemin: str | Path | None = None, reponses: dict | None = None,
                 supplementaires: dict[str, tuple[int, str]] | None = None):
        self.reponses = dict(reponses or {})
        if chemin:
            self.reponses.update(lire(Path(chemin)))
        # URL (préfixe) → (statut, texte) : pour remplacer une grosse réponse par un extrait.
        self.supplementaires = supplementaires or {}
        self.inconnues: list[str] = []

    async def handle_async_request(self, requete: httpx.Request) -> httpx.Response:
        await requete.aread()
        url = str(requete.url)
        for prefixe, (statut, texte) in self.supplementaires.items():
            if url.startswith(prefixe):
                return httpx.Response(statut, text=texte, request=requete)
        r = self.reponses.get(cle(requete))
        if r is None:
            self.inconnues.append(cle(requete))
            raise httpx.ConnectError("réponse non enregistrée", request=requete)
        entetes = {"content-type": r["type"] or "text/plain"}
        if r.get("location"):
            entetes["location"] = r["location"]
        return httpx.Response(r["statut"], headers=entetes,
                              content=r["texte"].encode("utf-8"), request=requete)
