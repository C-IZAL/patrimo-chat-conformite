"""Registre DDA borné — chunking au périmètre conduite + IBIP (offline, fixture committée).

La DDA est une source d'appoint (DDA-1) : on n'indexe PAS la directive entière mais un périmètre
fermé d'articles de conduite des affaires (Chap. V) + IBIP (Chap. VI), arts 17→30. Ces tests
garantissent le bornage et la résolubilité des citations (clé du vérificateur), hors-ligne.
"""
from __future__ import annotations

from conformite_engine.ingestion.dda_registry import (
    PERIMETRE_DDA,
    _num_article,
    chunks_dda,
)
from conformite_engine.verificateur import cle_reference


def test_perimetre_borne_conduite_ibip():
    # périmètre explicite, fermé : conduite des affaires (17-25) + IBIP (26-30)
    assert PERIMETRE_DDA == tuple(str(n) for n in range(17, 31))


def test_chunks_uniquement_dans_le_perimetre():
    chunks, _ = chunks_dda()
    assert chunks, "aucun chunk DDA produit"
    nums = {_num_article(c.reference) for c in chunks}
    assert nums <= set(PERIMETRE_DDA)  # rien hors périmètre
    # des articles hors périmètre existent dans la directive mais NE sont PAS ingérés
    assert "1" not in nums and "3" not in nums and "46" not in nums


def test_article_20_present_et_complet():
    chunks, _ = chunks_dda()
    a20 = [c for c in chunks if _num_article(c.reference) == "20"]
    assert len(a20) == 9  # art. 20 = 9 paragraphes (conseil / besoins / déclaration d'adéquation)


def test_references_resolvent_dans_la_grammaire():
    chunks, _ = chunks_dda()
    for c in chunks:
        assert c.source == "DDA"
        assert c.reference.startswith("Directive (UE) 2016/97, art. ")
        assert cle_reference(c.reference) == f"dda:art{_num_article(c.reference)}"


def test_parents_resolvables():
    chunks, parents = chunks_dda()
    for c in chunks:
        if c.parent_id:
            assert c.parent_id in parents
    # seuls les parents du périmètre sont conservés
    for pid, p in parents.items():
        assert _num_article(p.reference) in set(PERIMETRE_DDA)
