"""Tests offline des invariants du smoke e2e (faux ReponseConforme — aucun réseau)."""
from __future__ import annotations

from conformite_engine import ReponseConforme
from smoke_e2e import verifier_invariants_smoke


def _rep(statut: str, citations=()):
    return ReponseConforme(
        question="q", statut=statut, texte="t", niveau_confiance="moyen",
        citations=citations, sources=("CMF",) if citations else (),
        disclaimer="", fraicheur="", anomalies=(), retry_effectue=False, hits=(),
    )


def test_smoke_ok():
    ok, erreurs = verifier_invariants_smoke(_rep("répondu", ("L. 541-1 CMF",)), _rep("refus_hors_corpus"))
    assert ok and erreurs == ()


def test_smoke_inscope_doit_repondre():
    ok, _ = verifier_invariants_smoke(_rep("refus_hors_corpus"), _rep("refus_hors_corpus"))
    assert not ok


def test_smoke_inscope_doit_citer():
    ok, _ = verifier_invariants_smoke(_rep("répondu", ()), _rep("refus_hors_corpus"))
    assert not ok


def test_smoke_horscorpus_doit_refuser():
    ok, _ = verifier_invariants_smoke(_rep("répondu", ("L. 541-1 CMF",)), _rep("répondu", ("L. 541-1 CMF",)))
    assert not ok
