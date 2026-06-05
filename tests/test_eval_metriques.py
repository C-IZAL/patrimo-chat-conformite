"""Métriques d'évaluation — calibration des seuils (Piste B), offline et déterministe.

Objectif de gate (arbitrage 2) : 100 % de refus sur les négatifs hors-corpus ET 0 faux refus
in-scope ; en cas de conflit, on penche vers le refus. Si aucun séparateur 1D net n'existe
(arbitrage 5), on bascule sur une règle 2D (score × concordance).
"""
from __future__ import annotations

from conformite_engine.eval.metriques import (
    PointCalibration,
    calibrer_1d,
    calibrer_2d,
    concordance,
    evaluer_1d,
    evaluer_refus_systeme,
    recall_references,
    refuse_2d,
    separateur_1d,
)


def _pt(id, neg, top1, parents=(), conf=None):
    return PointCalibration(
        id=id, est_negatif=neg, score_top1=top1, scores_parents=tuple(parents),
        confiance_attendue=conf,
    )


# --- recall de références (déterministe, sans LLM — arbitrage 3) ---
def test_recall_references_complet_et_partiel():
    assert recall_references({"cgi:990 i"}, {"cgi:990 i", "code:l533-12"}) == 1.0
    assert recall_references({"cgi:990 i", "code:l522-5"}, {"cgi:990 i"}) == 0.5
    assert recall_references(set(), {"x"}) == 1.0  # rien d'attendu → recall plein (convention)


# --- concordance = parents distincts au-dessus du seuil ---
def test_concordance_compte_parents_distincts():
    sp = ((0.9, "a"), (0.8, "a"), (0.7, "b"), (0.3, "c"))
    assert concordance(sp, 0.5) == 2  # a et b (c sous seuil, doublon a non compté)
    assert concordance(sp, 0.85) == 1  # seul a


# --- séparateur 1D ---
def test_separateur_1d_net():
    points = [_pt("n1", True, 0.20), _pt("n2", True, 0.35), _pt("i1", False, 0.60), _pt("i2", False, 0.80)]
    sep = separateur_1d(points)
    assert sep.existe is True
    assert sep.borne_basse == 0.35 and sep.borne_haute == 0.60


def test_separateur_1d_chevauchement():
    points = [_pt("n1", True, 0.55), _pt("i1", False, 0.50)]  # négatif au-dessus d'un in-scope
    sep = separateur_1d(points)
    assert sep.existe is False


# --- calibration 1D ---
def test_calibrer_1d_separable_zero_faux_refus():
    points = [_pt("n1", True, 0.30), _pt("i1", False, 0.70)]
    cal = calibrer_1d(points)
    assert cal.separable is True
    assert 0.30 < cal.seuil_refus <= 0.70
    assert cal.faux_refus == ()
    assert cal.taux_refus_negatifs == 1.0


def test_calibrer_1d_chevauchement_penche_vers_refus():
    # négatif à 0.55 > in-scope à 0.50 : pour refuser 100 % des négatifs, on sacrifie l'in-scope
    points = [_pt("n1", True, 0.55), _pt("i1", False, 0.50), _pt("i2", False, 0.90)]
    cal = calibrer_1d(points)
    assert cal.separable is False
    assert cal.taux_refus_negatifs == 1.0  # 100 % des négatifs refusés (priorité)
    assert "i1" in cal.faux_refus  # i1 sacrifié (sous le seuil)
    assert "i2" not in cal.faux_refus


def test_evaluer_1d_compte_refus_et_faux_refus():
    points = [_pt("n1", True, 0.30), _pt("n2", True, 0.60), _pt("i1", False, 0.50)]
    rap = evaluer_1d(points, seuil=0.55)  # refuse score<0.55 : n1 oui, n2 non, i1 oui
    assert rap.taux_refus_negatifs == 0.5  # seul n1 refusé
    assert rap.faux_refus == ("i1",)


# --- calibration 2D (repli si 1D non séparable) ---
def test_refuse_2d_exige_score_et_concordance():
    p = _pt("x", False, 0.60, parents=((0.60, "a"), (0.55, "b")))
    assert refuse_2d(p, seuil_score=0.50, min_concordance=2) is False  # score ok, 2 parents ok
    assert refuse_2d(p, seuil_score=0.50, min_concordance=3) is True   # concordance insuffisante
    assert refuse_2d(p, seuil_score=0.70, min_concordance=2) is True   # score insuffisant


def _sortie(id, scope, statut_systeme, est_negatif):
    return {"id": id, "scope": scope, "statut_systeme": statut_systeme, "est_negatif": est_negatif}


def test_refus_systeme_compte_gate_et_generation():
    sorties = [
        _sortie("neg-foncier", "hors_fiscal", "refus_hors_corpus", True),       # refus gate
        _sortie("neg-divorce", "hors_corpus", "refus_hors_contexte", True),     # déclin génération
        _sortie("neg-is", "hors_fiscal", "répondu", True),                      # passe à travers
        _sortie("av-deces", "in", "répondu", False),                           # in-scope OK
        _sortie("ifi-seuil", "in", "refus_hors_corpus", False),                # faux refus in-scope
    ]
    r = evaluer_refus_systeme(sorties)
    assert r.n_negatifs == 3 and r.n_inscope == 2
    assert r.taux_refus_negatifs == 2 / 3  # 2 refusés (gate + génération), neg-is passe
    assert r.faux_refus_inscope == ("ifi-seuil",)


def test_calibrer_2d_recupere_inscope_que_le_1d_sacrifiait():
    # i1 (score 0.50, 2 parents concordants) vs n1 (score 0.55, 1 seul parent) :
    # le 1D sacrifie i1 ; le 2D les sépare via la concordance.
    points = [
        _pt("n1", True, 0.55, parents=((0.55, "z"),)),
        _pt("i1", False, 0.50, parents=((0.50, "a"), (0.48, "b"))),
        _pt("i2", False, 0.90, parents=((0.90, "c"), (0.80, "d"))),
    ]
    cal = calibrer_2d(points)
    assert cal.taux_refus_negatifs == 1.0
    assert "i1" not in cal.faux_refus  # récupéré par la concordance
