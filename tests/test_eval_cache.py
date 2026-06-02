"""Cache disque des sorties pipeline (obligatoire, arbitrage 1) — offline, tmp_path."""
from __future__ import annotations

from conformite_engine.eval.cache import CacheDisque


def test_enregistrer_puis_charger(tmp_path):
    cache = CacheDisque(tmp_path)
    assert cache.charger("q1") is None
    cache.enregistrer("q1", {"score_top1": 0.7, "hits": [1, 2]})
    assert cache.existe("q1")
    assert cache.charger("q1") == {"score_top1": 0.7, "hits": [1, 2]}


def test_persistance_entre_instances(tmp_path):
    CacheDisque(tmp_path).enregistrer("q2", {"a": 1})
    assert CacheDisque(tmp_path).charger("q2") == {"a": 1}


def test_id_avec_caracteres_speciaux(tmp_path):
    cache = CacheDisque(tmp_path)
    cache.enregistrer("CGI, art. 990 I/x", {"ok": True})  # slashs et espaces
    assert cache.charger("CGI, art. 990 I/x") == {"ok": True}
