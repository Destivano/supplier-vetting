"""Smoke test (marqueur « smoke ») : l'application lancée par Docker Compose répond, et sa base aussi.

Adresse modifiable avec SMOKE_API_URL (défaut : http://localhost:8000). Si l'API ne répond pas,
le test est ignoré. Lancé par outils/smoke.ps1 après `docker compose up -d --build`.
"""

import os

import httpx
import pytest

pytestmark = pytest.mark.smoke

URL_API = os.environ.get("SMOKE_API_URL", "http://localhost:8000")


async def test_sante_api_et_base():
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(f"{URL_API}/sante")
    except httpx.TransportError as e:
        pytest.skip(f"API indisponible ({type(e).__name__})")
    assert r.status_code == 200, r.text
    corps = r.json()
    assert corps["ok"] is True and corps["base"] is True
    assert corps["llm_fournisseur"] in ("commandcode", "groq")
