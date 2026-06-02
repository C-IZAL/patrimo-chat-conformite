"""Assertion de complétude du corpus (offline, fonction pure).

Garde-fou contre la chute SILENCIEUSE d'une source (cas vécu : la DDA annoncée au manifeste mais
absente du store). `evaluer_completude` compare les comptes par source metadata au plancher attendu
et signale toute source manquante ou effondrée. C'est la fonction qui doit « échouer bruyamment ».
"""
from __future__ import annotations

from conformite_engine.ingestion.reindex import (
    SOURCES_ATTENDUES,
    evaluer_completude,
)


def test_les_cinq_sources_metadata_sont_attendues():
    assert set(SOURCES_ATTENDUES) == {
        "CGI", "CMF", "Code assurances", "Doctrine AMF", "DDA",
    }


def test_corpus_complet_ne_signale_rien():
    comptes = {s: n + 5 for s, n in SOURCES_ATTENDUES.items()}  # tous au-dessus du plancher
    assert evaluer_completude(comptes) == []


def test_source_absente_signalee():
    comptes = {s: n + 5 for s, n in SOURCES_ATTENDUES.items()}
    del comptes["DDA"]  # la DDA disparaît du store
    problemes = evaluer_completude(comptes)
    assert any("DDA" in p for p in problemes)
    assert len(problemes) == 1


def test_source_sous_le_plancher_signalee():
    comptes = {s: n + 5 for s, n in SOURCES_ATTENDUES.items()}
    comptes["CGI"] = 1  # effondrement (réindexation partielle)
    problemes = evaluer_completude(comptes)
    assert any("CGI" in p for p in problemes)


def test_source_inattendue_non_bloquante():
    comptes = {s: n + 5 for s, n in SOURCES_ATTENDUES.items()}
    comptes["ESMA"] = 10  # source future ajoutée → ne doit pas faire échouer
    assert evaluer_completude(comptes) == []
