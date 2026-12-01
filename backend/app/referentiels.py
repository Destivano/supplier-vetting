"""Nomenclatures fixes (fichiers versionnés dans app/donnees)."""

from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

DONNEES = Path(__file__).parent / "donnees"


@lru_cache(maxsize=1)
def libelles_naf() -> dict[str, str]:
    with open(DONNEES / "naf_rev2.csv", encoding="utf-8") as f:
        return {r["code"]: r["libelle"] for r in csv.DictReader(f)}


def libelle_naf(code: str | None) -> str | None:
    return libelles_naf().get(code or "")


def lignes_cpv() -> list[dict]:
    with open(DONNEES / "cpv_2008.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))
