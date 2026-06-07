"""Invariants des chaînes d'interface (design system V4 : pas d'emoji, lien officiel générique)."""
from __future__ import annotations

import re

from ui import textes

# Plages d'emoji courantes (emoticônes, symboles, pictogrammes, drapeaux, flèches, divers).
_EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\U00002190-\U000021FF\U00002B00-\U00002BFF]"
)


def _toutes_les_chaines():
    for nom in dir(textes):
        if nom.startswith("_"):
            continue
        val = getattr(textes, nom)
        if isinstance(val, str):
            yield nom, val
        elif isinstance(val, tuple):
            for i, item in enumerate(val):
                if isinstance(item, str):
                    yield f"{nom}[{i}]", item


def test_aucun_emoji_dans_les_chaines_ui():
    fautifs = [nom for nom, val in _toutes_les_chaines() if _EMOJI.search(val)]
    assert not fautifs, f"emoji interdit (invariant V4) dans : {fautifs}"


def test_cinq_suggestions_non_vides():
    assert len(textes.SUGGESTIONS) == 5
    assert all(q.strip().endswith("?") for q in textes.SUGGESTIONS)


def test_lien_officiel_generique():
    assert textes.LIEN_OFFICIEL_URL.startswith("https://")
    assert "legifrance" in textes.LIEN_OFFICIEL_URL.lower()


def test_disclaimer_produit_prudentiel():
    assert "ne constitue pas un conseil juridique" in textes.DISCLAIMER_PRODUIT
