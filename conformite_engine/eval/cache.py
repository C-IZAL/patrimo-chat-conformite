"""Cache disque des sorties pipeline — obligatoire (arbitrage 1).

Le pipeline (retrieval Voyage + génération Anthropic) est coûteux ; on le passe UNE fois sur le golden
et on persiste chaque sortie. Pistes A/B/C relisent le cache, jamais le réseau → résultats
reproductibles, calibration rejouable sans re-dépenser. Un fichier JSON par question (id assaini).
Le cache vit sous `data/eval_cache/` (gitignored : artefact + sorties LLM).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_SANS = re.compile(r"[^a-zA-Z0-9_.-]+")


class CacheDisque:
    def __init__(self, racine: str | Path) -> None:
        self._racine = Path(racine)
        self._racine.mkdir(parents=True, exist_ok=True)

    def _chemin(self, ident: str) -> Path:
        return self._racine / f"{_SANS.sub('_', ident)}.json"

    def existe(self, ident: str) -> bool:
        return self._chemin(ident).exists()

    def charger(self, ident: str) -> dict | None:
        p = self._chemin(ident)
        return json.loads(p.read_text("utf-8")) if p.exists() else None

    def enregistrer(self, ident: str, obj: dict) -> None:
        self._chemin(ident).write_text(
            json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8"
        )
