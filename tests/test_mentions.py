"""Tests offline des mentions de conformité (FISC-2) : disclaimer conditionnel + fraîcheur.

Mentions composées DÉTERMINISTEMENT par le code (jamais rédigées par le LLM) — ce sont des artefacts
de conformité qui doivent être garantis. Le déclencheur fiscal est la présence d'une source CGI parmi
les sources RÉELLEMENT citées dans la réponse finale (post-vérification, cf. verificateur).
"""
from __future__ import annotations

from conformite_engine.mentions import composer_disclaimer, composer_fraicheur


def test_disclaimer_standard_sans_cgi():
    txt = composer_disclaimer({"CMF"})
    assert "conseil juridique" in txt
    assert "fiscal" not in txt.lower()


def test_disclaimer_etendu_avec_cgi():
    txt = composer_disclaimer({"CMF", "CGI"})  # réponse mixte → étendu (sur-ensemble)
    assert "juridique" in txt
    assert "fiscal" in txt.lower()


def test_disclaimer_etendu_cgi_seul():
    txt = composer_disclaimer({"CGI"})
    assert "fiscal" in txt.lower()


def test_fraicheur_cgi_mentionne_loi_de_finances():
    txt = composer_fraicheur({"CGI"})  # lit le manifeste committé
    assert "2026-05-30" in txt  # à jour au …
    assert "loi de finances" in txt.lower()
    assert "2026" in txt


def test_fraicheur_sans_cgi_pas_de_loi_de_finances():
    txt = composer_fraicheur({"CMF"})
    assert "2026-05-30" in txt
    assert "loi de finances" not in txt.lower()


def test_fraicheur_aucune_source_connue():
    assert composer_fraicheur(set()) == ""


def test_fraicheur_retient_la_date_la_plus_ancienne():
    # plusieurs sources citées de fraîcheurs différentes → on affiche la plus PRUDENTE (la plus vieille)
    manifeste = {
        "sources": {
            "CMF": {"libelle": "CMF", "a_jour_au": "2026-05-30"},
            "DDA": {"libelle": "DDA", "a_jour_au": "2024-01-01"},
        }
    }
    txt = composer_fraicheur({"CMF", "DDA"}, manifeste)
    assert "2024-01-01" in txt
    assert "2026-05-30" not in txt
