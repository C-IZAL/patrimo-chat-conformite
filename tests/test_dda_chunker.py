"""Tests du chunker DDA sur la fixture EUR-Lex réelle (CELEX 32016L0097)."""
from __future__ import annotations

import pytest

from conformite_engine.ingestion.chunkers.dda_chunker import DdaChunker


@pytest.fixture(scope="module")
def resultat(chemin_mini_corpus):
    contenu = (chemin_mini_corpus / "dda" / "CELEX_32016L0097_FR.html").read_bytes()
    return DdaChunker().decouper(contenu)


def test_considerants_exclus_et_volume(resultat):
    # toutes les références pointent vers un article (jamais un considérant)
    for c in resultat.chunks:
        assert ", art. " in c.reference
    # 46 articles, plusieurs paragraphes chacun → corpus DDA conséquent
    assert len(resultat.chunks) > 50


def test_metadonnees_communes(resultat):
    for c in resultat.chunks:
        assert c.source == "DDA"
        assert c.contraignant is True
        assert c.reference.startswith("Directive (UE) 2016/97")
        assert c.type in ("paragraphe", "article")
        assert c.hierarchie.startswith("Directive (UE) 2016/97")
        assert c.url.endswith(f"#art_{c.reference.split('art. ')[1].split(',')[0].split(' ')[0]}") \
            or "#art_" in c.url


def test_article_20_paragraphes(resultat):
    a20 = [c for c in resultat.chunks if c.reference.startswith("Directive (UE) 2016/97, art. 20,")]
    assert len(a20) == 9  # art. 20 DDA = 9 paragraphes numérotés
    p1 = next(c for c in a20 if c.reference.endswith("§1"))
    assert "avant la conclusion" in p1.texte.lower()
    assert p1.parent_id == "dda-art20"
    assert p1.parent_texte_ref == "Directive (UE) 2016/97, art. 20"
    assert p1.type == "paragraphe"


def test_parent_store_resolvable(resultat):
    p1 = next(c for c in resultat.chunks if c.reference == "Directive (UE) 2016/97, art. 20, §1")
    assert p1.parent_id in resultat.parents
    parent = resultat.parents[p1.parent_id]
    assert parent.source == "DDA"
    assert len(parent.texte) > 200
    assert p1.texte[:40] in parent.texte  # le paragraphe est bien inclus dans l'article parent


def test_prefixe_indexation_documents(resultat):
    c = resultat.chunks[0]
    indexe = c.texte_a_indexer()
    assert indexe.startswith(c.hierarchie)
    assert c.reference in indexe
    assert c.texte in indexe
    assert indexe != c.texte  # le préfixe de contexte a bien été ajouté
