"""Tests du chunker codes (CMF + Code des assurances) sur fixtures PISTE sandbox réelles.

Fixtures = réponses getArticle réelles (sandbox Légifrance), enveloppées de leur `source` :
- CMF_L533-12       : article multi-§ (I / II / III / III bis / IV) → 1 chunk par §, parent = article
- CMF_L533-11       : article court mono-§ → 1 chunk de niveau article
- Code-assurances_L521-2 : 2ᵉ code (DDA-transposé), multi-§
- CMF_L341-1_abroge : article ABROGÉ → exclu (CHUNK-3)
"""
from __future__ import annotations

import re

import pytest

from conformite_engine.ingestion.chunkers.code_chunker import CodeChunker


@pytest.fixture(scope="module")
def res_l533_12(chemin_mini_corpus):
    return CodeChunker.depuis_fichier(chemin_mini_corpus / "codes" / "CMF_L533-12.json")


def test_article_multi_paragraphes(res_l533_12):
    chunks = res_l533_12.chunks
    assert len(chunks) == 5  # I, II, III, III bis, IV
    refs = {c.reference for c in chunks}
    assert "L. 533-12, I CMF" in refs
    assert "L. 533-12, III bis CMF" in refs
    assert "L. 533-12, IV CMF" in refs
    for c in chunks:
        assert c.type == "paragraphe"
        assert c.source == "CMF"
        assert c.contraignant is True


def test_paragraphes_meme_parent(res_l533_12):
    pids = {c.parent_id for c in res_l533_12.chunks}
    assert len(pids) == 1  # tous les § pointent vers le même article parent
    pid = pids.pop()
    assert pid in res_l533_12.parents
    parent = res_l533_12.parents[pid]
    assert parent.reference == "L. 533-12 CMF"
    assert parent.source == "CMF"
    for c in res_l533_12.chunks:
        assert c.parent_texte_ref == "L. 533-12 CMF"
        assert c.texte[:30] in parent.texte  # le § est bien inclus dans l'article parent


def test_article_court_un_chunk(chemin_mini_corpus):
    res = CodeChunker.depuis_fichier(chemin_mini_corpus / "codes" / "CMF_L533-11.json")
    assert len(res.chunks) == 1  # pas de marqueur § → un seul chunk de niveau article
    c = res.chunks[0]
    assert c.type == "article"
    assert c.reference == "L. 533-11 CMF"
    assert c.parent_id in res.parents


def test_abroge_exclu(chemin_mini_corpus):
    res = CodeChunker.depuis_fichier(chemin_mini_corpus / "codes" / "CMF_L341-1_abroge.json")
    assert res.chunks == ()  # CHUNK-3 : article abrogé jamais indexé


def test_code_assurances_source_et_reference(chemin_mini_corpus):
    res = CodeChunker.depuis_fichier(
        chemin_mini_corpus / "codes" / "Code-assurances_L521-2.json"
    )
    assert len(res.chunks) >= 2
    for c in res.chunks:
        assert c.source == "Code assurances"
        assert c.reference.startswith("L. 521-2")
        assert c.reference.endswith("Code assurances")


def test_metadonnees_et_vigueur(res_l533_12):
    for c in res_l533_12.chunks:
        assert c.hierarchie.startswith("Code monétaire et financier")
        assert "Livre" in c.hierarchie
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", c.date_vigueur)
        assert c.url.endswith(c.parent_id)


def test_cgi_multi_paragraphes(chemin_mini_corpus):
    res = CodeChunker.depuis_fichier(chemin_mini_corpus / "codes" / "CGI_990-I.json")
    assert len(res.chunks) >= 2  # 990 I est multi-§
    refs = {c.reference for c in res.chunks}
    assert "CGI, art. 990 I, § I" in refs  # § préfixé pour lever l'ambiguïté avec le n° d'article
    for c in res.chunks:
        assert c.source == "CGI"
        assert c.type == "paragraphe"
        assert c.reference.startswith("CGI, art. 990 I, § ")
        assert c.parent_texte_ref == "CGI, art. 990 I"
        assert c.hierarchie.startswith("Code général des impôts")
    # le § III de 990 I est « (Abrogé) » → exclu au grain paragraphe (CHUNK-3)
    assert "CGI, art. 990 I, § III" not in refs
    assert all(not c.texte.strip().startswith("(Abrog") for c in res.chunks)
    parent = res.parents[res.chunks[0].parent_id]
    assert parent.reference == "CGI, art. 990 I"
    assert parent.source == "CGI"


def test_cgi_article_long_alineas(chemin_mini_corpus):
    # 787 B (Dutreil, ~16K car., pas de § romain) → découpe sur ses alinéas de 1er niveau a→i,
    # avec un chunk « chapeau » pour la règle d'exonération en tête. Les 1°/2° internes (2e niveau)
    # ne sont PAS un point de découpe (une seule couche).
    res = CodeChunker.depuis_fichier(chemin_mini_corpus / "codes" / "CGI_787-B.json")
    refs = {c.reference for c in res.chunks}
    assert "CGI, art. 787 B" in refs            # chapeau = règle d'exonération
    assert "CGI, art. 787 B, a" in refs
    assert "CGI, art. 787 B, b" in refs
    assert "CGI, art. 787 B, i" in refs
    assert "CGI, art. 787 B, 1°" not in refs    # 1°/2° = 2e niveau → jamais un point de découpe
    assert len(res.chunks) == 10                # chapeau + alinéas a..i
    chapeau = next(c for c in res.chunks if c.reference == "CGI, art. 787 B")
    assert chapeau.type == "article"
    assert "exonérées" in chapeau.texte and "75 %" in chapeau.texte
    for c in res.chunks:
        assert c.source == "CGI"
        assert c.parent_texte_ref == "CGI, art. 787 B"


def test_cgi_court(chemin_mini_corpus):
    res = CodeChunker.depuis_fichier(chemin_mini_corpus / "codes" / "CGI_964.json")
    assert len(res.chunks) == 1
    assert res.chunks[0].reference == "CGI, art. 964"


def test_cgi_faux_marqueurs_romains_c(chemin_mini_corpus):
    # 199 terdecies-0 A porte des sous-points lettrés « C.- » (or C est un chiffre romain=100) :
    # la validation de séquence doit les ignorer, garder les paragraphes I..X et ne produire AUCUN
    # doublon d'identifiant (le découpage est resté sur une seule couche).
    res = CodeChunker.depuis_fichier(chemin_mini_corpus / "codes" / "CGI_199-terdecies-0-A.json")
    ids = [c.id for c in res.chunks]
    assert len(ids) == len(set(ids))  # aucun id dupliqué
    refs = {c.reference for c in res.chunks}
    assert "CGI, art. 199 terdecies-0 A, § C" not in refs  # « C » = sous-point lettré, pas un §
    # paragraphes en vigueur conservés (VII et VIII sont « (Abrogé) » → exclus, CHUNK-3)
    for r in ("I", "II", "III", "IV", "V", "VI", "IX", "X"):
        assert f"CGI, art. 199 terdecies-0 A, § {r}" in refs
    for r in ("VII", "VIII"):
        assert f"CGI, art. 199 terdecies-0 A, § {r}" not in refs
    for c in res.chunks:
        assert c.source == "CGI"


def test_prefixe_indexation_documents(res_l533_12):
    c = res_l533_12.chunks[0]
    indexe = c.texte_a_indexer()
    assert indexe.startswith(c.hierarchie)
    assert c.reference in indexe
    assert c.texte in indexe
    assert indexe != c.texte  # le préfixe de contexte (EMB-2) est bien ajouté
