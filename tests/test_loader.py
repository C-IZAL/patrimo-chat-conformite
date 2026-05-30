"""Tests hors-ligne de la logique d'énumération du périmètre codes (parsing + prédicats de bloc)."""
from __future__ import annotations

from conformite_engine.ingestion.loader import (
    PERIMETRE_TOC,
    parser_num,
    selectionner,
)

_CMF = next(c for c in PERIMETRE_TOC if c.source == "CMF")
_ASSUR = next(c for c in PERIMETRE_TOC if c.source == "Code assurances")


def test_parser_num():
    assert parser_num("L533-12-4") == ("L", (533, 12, 4))
    assert parser_num("R521-1") == ("R", (521, 1))
    assert parser_num("D541-9") == ("D", (541, 9))
    assert parser_num("L321-1") == ("L", (321, 1))


def _art(num, etat="VIGUEUR"):
    return {"num": num, "etat": etat, "id": "LEGIARTI" + num, "chemin": ""}


def test_blocs_cmf_bornes_et_exclusions():
    articles = [
        _art("L541-1"), _art("L541-9-1"), _art("R541-11"), _art("D541-8"),
        _art("L533-10"),     # < 11 → hors périmètre
        _art("L533-11"), _art("L533-12-4"), _art("L533-22-4"),
        _art("L533-23"),     # 23 → hors périmètre (gap)
        _art("L533-24"), _art("L533-24-1"), _art("L533-24-1-1"),  # gouvernance produit → retenus
        _art("L533-24-2"), _art("L533-24-3"),  # Section 8 gouv. entreprise → hors périmètre
        _art("D533-5"),
        _art("L321-1"), _art("L321-2"), _art("L321-3"),  # 3 → hors périmètre
    ]
    par_bloc = selectionner(articles, _CMF.blocs)
    nums = {label: [a["num"] for a in arts] for label, arts in par_bloc.items()}
    assert nums["CIF L.541-x"] == ["L541-1", "L541-9-1"]
    assert nums["CIF R/D.541-x"] == ["R541-11", "D541-8"]
    assert nums["PSI L.533-11→22-4"] == ["L533-11", "L533-12-4", "L533-22-4"]
    assert nums["PSI D.533-x"] == ["D533-5"]
    assert nums["L.533-24 gouv. produit"] == ["L533-24", "L533-24-1", "L533-24-1-1"]
    assert nums["L.321-1/2"] == ["L321-1", "L321-2"]
    # exclusions : gap 23, série gouv. entreprise 24-2/24-3, et 321-3
    retenus = [n for arts in par_bloc.values() for n in [a["num"] for a in arts]]
    for exclu in ("L533-10", "L533-23", "L533-24-2", "L533-24-3", "L321-3"):
        assert exclu not in retenus


def test_blocs_assurances_borne_522_et_oras_exclu():
    articles = [
        _art("L521-1"), _art("L522-7"), _art("L522-8"),  # 522-8 → hors (>7)
        _art("L512-1"),  # ORIAS → exclu (aucun bloc)
        _art("R521-3"), _art("R522-2"),
        _art("L511-1"), _art("L516-1"), _art("L516-2"), _art("L516-3"),  # 516-3 → hors
    ]
    par_bloc = selectionner(articles, _ASSUR.blocs)
    nums = {label: [a["num"] for a in arts] for label, arts in par_bloc.items()}
    assert nums["L.521-1→522-7"] == ["L521-1", "L522-7"]
    assert nums["R.521/522-x"] == ["R521-3", "R522-2"]
    assert nums["L.511-1"] == ["L511-1"]
    assert nums["L.516-1/2"] == ["L516-1", "L516-2"]
    retenus = [n for arts in par_bloc.values() for n in [a["num"] for a in arts]]
    assert "L522-8" not in retenus and "L512-1" not in retenus and "L516-3" not in retenus


def test_vigueur_seul_retenu():
    articles = [_art("L541-1", etat="ABROGE"), _art("L541-2", etat="VIGUEUR")]
    par_bloc = selectionner(articles, _CMF.blocs)
    assert [a["num"] for a in par_bloc["CIF L.541-x"]] == ["L541-2"]  # abrogé écarté
