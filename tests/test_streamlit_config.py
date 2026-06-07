"""Garde-fou : le thème de l'UI reste sur les tokens PATRIMO V3 « Bleu & acier »."""
from __future__ import annotations

import tomllib
from pathlib import Path

_CONFIG = Path(__file__).resolve().parent.parent / ".streamlit" / "config.toml"

_TOKENS_V3 = {
    "primaryColor": "#023E7D",
    "backgroundColor": "#F4F6F9",
    "secondaryBackgroundColor": "#E7ECF2",
    "textColor": "#001233",
}


def test_config_toml_porte_les_tokens_v3():
    theme = tomllib.loads(_CONFIG.read_text(encoding="utf-8"))["theme"]
    for cle, valeur in _TOKENS_V3.items():
        assert theme[cle] == valeur, (cle, theme.get(cle))
