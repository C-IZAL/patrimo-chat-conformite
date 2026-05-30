"""Tests du modèle Chunk : invariants, métadonnées Chroma, texte d'indexation préfixé."""
from __future__ import annotations

import dataclasses

import pytest

from conformite_engine import Chunk


def _chunk(**kw) -> Chunk:
    base = dict(
        id="cmf-L533-12-II",
        texte="II. - Les informations communiquées présentent un caractère exact, clair et non trompeur.",
        source="CMF",
        reference="L. 533-12, II CMF",
        type="paragraphe",
        parent_id="cmf-L533-12",
        parent_texte_ref="L. 533-12 CMF",
        hierarchie="Livre V > Titre III > Chapitre III",
        url="https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000037000000",
        contraignant=True,
        date_vigueur="2018-01-03",
    )
    base.update(kw)
    return Chunk(**base)


def test_chunk_est_frozen():
    c = _chunk()
    with pytest.raises(dataclasses.FrozenInstanceError):
        c.texte = "modifié"  # type: ignore[misc]


def test_to_chroma_metadata_primitifs_uniquement():
    meta = _chunk().to_chroma_metadata()
    for cle, val in meta.items():
        assert isinstance(val, (str, int, float, bool)), f"{cle} = {val!r} non primitif"
    # texte (document) et id (identifiant) sont passés séparément à Chroma, pas en métadonnées
    assert "texte" not in meta
    assert "id" not in meta


def test_to_chroma_metadata_champs_critiques():
    meta = _chunk().to_chroma_metadata()
    assert meta["reference"] == "L. 533-12, II CMF"
    assert meta["source"] == "CMF"
    assert meta["parent_id"] == "cmf-L533-12"
    assert meta["parent_texte_ref"] == "L. 533-12 CMF"
    assert meta["contraignant"] is True


def test_chunk_article_sans_parent():
    c = _chunk(type="article", parent_id="", parent_texte_ref="")
    meta = c.to_chroma_metadata()
    assert meta["parent_id"] == ""
    assert meta["parent_texte_ref"] == ""


def test_texte_a_indexer_prefixe_contexte():
    c = _chunk()
    attendu = (
        "Livre V > Titre III > Chapitre III — L. 533-12, II CMF\n"
        "II. - Les informations communiquées présentent un caractère exact, clair et non trompeur."
    )
    assert c.texte_a_indexer() == attendu


def test_texte_a_indexer_contient_le_texte_brut():
    c = _chunk()
    assert c.texte in c.texte_a_indexer()
    assert c.texte_a_indexer() != c.texte  # le préfixe a bien été ajouté
