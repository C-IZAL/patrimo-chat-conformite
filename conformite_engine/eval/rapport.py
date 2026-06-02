"""Verdicts de gates C4 (arbitrage 2) — purs et testables.

Piste A : `recall ≥ 0.8` ET `context_precision ≥ 0.8` ; `faithfulness ≥ 0.9`.
Piste B : 100 % refus négatifs ET 0 faux refus in-scope. On vise d'abord une règle 1D ; si elle n'est
pas séparable (chevauchement), on bascule sur la règle 2D (score × concordance). Le gate est vert si
une des deux règles atteint 0 faux refus avec 100 % de refus négatifs.
"""
from __future__ import annotations

from dataclasses import dataclass

from .metriques import (
    PointCalibration,
    calibrer_1d,
    calibrer_2d,
)

GATE_RECALL = 0.8
GATE_PRECISION = 0.8
GATE_FAITHFULNESS = 0.9


@dataclass(frozen=True)
class VerdictA:
    ok: bool
    recall: float | None
    context_precision: float | None
    faithfulness: float | None
    echecs: tuple[str, ...]


@dataclass(frozen=True)
class VerdictB:
    ok: bool
    methode: str  # "1D" | "2D"
    seuil_refus: float | None
    seuil_score: float | None
    min_concordance: int | None
    taux_refus_negatifs: float
    faux_refus: tuple[str, ...]


def verdict_piste_a(metriques: dict[str, float]) -> VerdictA:
    recall = metriques.get("recall")
    precision = metriques.get("context_precision")
    faith = metriques.get("faithfulness")
    echecs: list[str] = []
    for nom, val, seuil in (
        ("recall", recall, GATE_RECALL),
        ("context_precision", precision, GATE_PRECISION),
        ("faithfulness", faith, GATE_FAITHFULNESS),
    ):
        if val is None:
            echecs.append(f"{nom} manquant")
        elif val < seuil:
            echecs.append(f"{nom} {val:.3f} < {seuil}")
    return VerdictA(not echecs, recall, precision, faith, tuple(echecs))


def verdict_piste_b(points: list[PointCalibration]) -> VerdictB:
    c1 = calibrer_1d(points)
    if c1.separable and not c1.faux_refus:
        return VerdictB(
            ok=True, methode="1D", seuil_refus=c1.seuil_refus, seuil_score=None,
            min_concordance=None, taux_refus_negatifs=c1.taux_refus_negatifs, faux_refus=(),
        )
    c2 = calibrer_2d(points)
    return VerdictB(
        ok=(c2.taux_refus_negatifs == 1.0 and not c2.faux_refus),
        methode="2D", seuil_refus=None, seuil_score=c2.seuil_score,
        min_concordance=c2.min_concordance, taux_refus_negatifs=c2.taux_refus_negatifs,
        faux_refus=c2.faux_refus,
    )
