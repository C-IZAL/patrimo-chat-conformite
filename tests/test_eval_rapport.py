"""Verdicts de gates (arbitrage 2), offline.

Piste A : recall ≥ 0.8 ET context_precision ≥ 0.8 ; faithfulness ≥ 0.9.
Piste B : 100 % refus négatifs ET 0 faux refus in-scope ; 1D si séparable, sinon repli 2D.
"""
from __future__ import annotations

from conformite_engine.eval.metriques import PointCalibration
from conformite_engine.eval.rapport import verdict_piste_a, verdict_piste_b


def _pt(id, neg, top1, parents=()):
    return PointCalibration(id=id, est_negatif=neg, score_top1=top1, scores_parents=tuple(parents))


def test_verdict_a_passe_et_echoue():
    ok = verdict_piste_a({"recall": 0.85, "context_precision": 0.82, "faithfulness": 0.93})
    assert ok.ok is True
    ko = verdict_piste_a({"recall": 0.85, "context_precision": 0.82, "faithfulness": 0.85})
    assert ko.ok is False and "faithfulness" in ko.echecs[0]


def test_verdict_a_metrique_manquante_echoue():
    v = verdict_piste_a({"recall": 0.9})  # precision + faithfulness absentes
    assert v.ok is False


def test_verdict_b_1d_separable():
    points = [_pt("n1", True, 0.30), _pt("i1", False, 0.70)]
    v = verdict_piste_b(points)
    assert v.ok is True
    assert v.methode == "1D"
    assert v.faux_refus == ()


def test_verdict_b_repli_2d_quand_1d_chevauche():
    # 1D sacrifierait i1 ; le 2D le récupère via la concordance → gate vert en 2D
    points = [
        _pt("n1", True, 0.55, parents=((0.55, "z"),)),
        _pt("i1", False, 0.50, parents=((0.50, "a"), (0.48, "b"))),
        _pt("i2", False, 0.90, parents=((0.90, "c"), (0.80, "d"))),
    ]
    v = verdict_piste_b(points)
    assert v.methode == "2D"
    assert v.ok is True
    assert v.faux_refus == ()
