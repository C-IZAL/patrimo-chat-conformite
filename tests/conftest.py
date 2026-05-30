from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def racine_projet() -> Path:
    return Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def chemin_mini_corpus(racine_projet: Path) -> Path:
    return racine_projet / "data" / "mini_corpus"
