"""VIES : validité d'un numéro de TVA intracommunautaire (Commission européenne)."""

from __future__ import annotations

import asyncio
import json

from ..modeles import ReponseBrute
from .client_http import ClientHTTP, ReponseInvalide, SourceIndisponible, cle_requete

URL = "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{pays}/vat/{numero}"
# userError qui veulent dire « le service n'a pas répondu », pas « numéro non valide ».
ERREURS_SERVICE = {"MS_UNAVAILABLE", "MS_MAX_CONCURRENT_REQ", "TIMEOUT", "SERVICE_UNAVAILABLE",
                   "GLOBAL_MAX_CONCURRENT_REQ", "SERVER_BUSY", "IP_BLOCKED"}


def tva_depuis_identifiant(schema_id: str | None, numero: str | None) -> tuple[str, str] | None:
    """(pays, numéro) pour VIES : SIREN → clé TVA française ; NIP → PL ; Y-tunnus → FI."""
    if not numero:
        return None
    if schema_id == "siren":
        cle = (12 + 3 * (int(numero) % 97)) % 97
        return "FR", f"{cle:02d}{numero}"
    if schema_id == "nip":
        return "PL", numero
    if schema_id == "ytunnus":
        return "FI", numero.replace("-", "")
    return None


def _reponse_de_service(texte: str) -> bool:
    try:
        return json.loads(texte).get("userError") not in ERREURS_SERVICE
    except ValueError:
        return False


async def verifier(http: ClientHTTP, pays: str, numero: str) -> tuple[bool, ReponseBrute]:
    """Renvoie (valide, réponse). Lève SourceIndisponible si VIES ne répond pas vraiment.

    VIES renvoie ses erreurs de service avec un code 200 : elles ne sont jamais mises en cache
    (ce n'est pas un fait sur le fournisseur) et on réessaie deux fois.
    """
    for essai in range(3):
        try:
            rep = await http.obtenir("vies", cle_requete(pays, numero),
                                     URL.format(pays=pays, numero=numero), accepter_404=False,
                                     valider=_reponse_de_service)
        except ReponseInvalide:
            await asyncio.sleep(2 * (essai + 1))
            continue
        d = rep.json_contenu()
        return bool(d.get("isValid", d.get("valid"))), rep
    raise SourceIndisponible("vies", "service indisponible (MS_UNAVAILABLE ou trop de requêtes)")
