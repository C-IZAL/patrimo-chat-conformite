"""Tests offline du Retriever : reranking + gate de confiance + concordance de sources.

Embedder et reranker factices déterministes (aucun réseau). Le score reranker de chaque document
est encodé dans son texte via un sentinel « <s:0.9> » → contrôle total du classement et du gate.
"""
from __future__ import annotations

import hashlib
import math
import re

from conformite_engine.ingestion.embedder import Embedder
from conformite_engine.ingestion.indexer import Indexer
from conformite_engine.ingestion.reranker import Reranker
from conformite_engine.models import Chunk, ParentRef
from conformite_engine.retrieval import Retriever

_DIM = 32


class FakeEmbedder(Embedder):
    def _v(self, texte: str) -> list[float]:
        v = [0.0] * _DIM
        for mot in texte.lower().split():
            v[int(hashlib.md5(mot.encode()).hexdigest(), 16) % _DIM] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_documents(self, textes):
        return [self._v(t) for t in textes]

    def embed_query(self, texte):
        return self._v(texte)


class FakeReranker(Reranker):
    """Score lu dans le doc via « <s:0.7> » — indépendant de la question, pour un test déterministe."""

    def classer(self, question, documents):
        scores = []
        for d in documents:
            m = re.search(r"<s:([0-9.]+)>", d)
            scores.append(float(m.group(1)) if m else 0.0)
        return scores


def _chunk(cid: str, score: float, ref: str, parent_id: str) -> Chunk:
    return Chunk(
        id=cid, texte=f"texte {ref} <s:{score}>", source="CMF", reference=ref, type="paragraphe",
        parent_id=parent_id, parent_texte_ref=parent_id, hierarchie="CMF > X",
        url="https://x", contraignant=True, date_vigueur="2026-01-01",
    )


def _indexer(tmp_path, chunks):
    parents = {
        c.parent_id: ParentRef(c.parent_id, c.parent_id, f"article {c.parent_id} complet", "https://x", "CMF")
        for c in chunks
    }
    idx = Indexer(FakeEmbedder(), chroma_dir=tmp_path / "chroma")
    idx.indexer(tuple(chunks), parents)
    return idx


def _retriever(idx):
    return Retriever(idx, FakeReranker(), seuil_refus=0.30, seuil_eleve=0.55)


def test_classement_par_reranker_pas_cosinus(tmp_path):
    chunks = [
        _chunk("c1", 0.10, "art. A", "pA"),
        _chunk("c2", 0.90, "art. B", "pB"),  # plus pertinent selon le reranker
        _chunk("c3", 0.60, "art. C", "pC"),
    ]
    res = _retriever(_indexer(tmp_path, chunks)).rechercher("question", k=3)
    assert [h.reference for h in res.hits] == ["art. B", "art. C", "art. A"]  # ordre reranker
    assert res.score_top1 == 0.90
    assert res.refus is False


def test_gate_refus_sous_seuil(tmp_path):
    chunks = [_chunk("c1", 0.20, "art. A", "pA"), _chunk("c2", 0.10, "art. B", "pB")]
    res = _retriever(_indexer(tmp_path, chunks)).rechercher("hors corpus", k=3)
    assert res.refus is True
    assert res.niveau == "refus"


def test_concordance_parents_distincts_pas_chunks(tmp_path):
    # 2 chunks du MÊME parent pA + 1 chunk de pB, tous au-dessus du seuil → 2 sources concordantes
    chunks = [
        _chunk("c1", 0.90, "art. A, §1", "pA"),
        _chunk("c2", 0.80, "art. A, §2", "pA"),
        _chunk("c3", 0.70, "art. B", "pB"),
    ]
    res = _retriever(_indexer(tmp_path, chunks)).rechercher("q", k=3)
    assert res.sources_concordantes == 2  # parents distincts {pA, pB}, pas 3 chunks
    assert res.niveau == "élevé"  # top1 ≥ 0.55 ET ≥ 2 parents concordants


def test_confiance_moyenne_source_unique(tmp_path):
    chunks = [_chunk("c1", 0.90, "art. A, §1", "pA"), _chunk("c2", 0.70, "art. A, §2", "pA")]
    res = _retriever(_indexer(tmp_path, chunks)).rechercher("q", k=3)
    assert res.sources_concordantes == 1  # un seul parent
    assert res.niveau == "moyen"  # top1 fort mais source unique


def test_confiance_faible(tmp_path):
    chunks = [_chunk("c1", 0.40, "art. A", "pA")]  # entre refus (0.30) et élevé (0.55), 1 parent
    res = _retriever(_indexer(tmp_path, chunks)).rechercher("q", k=3)
    assert res.niveau == "faible"
    assert res.refus is False


def test_parent_resolu_pour_generation(tmp_path):
    chunks = [_chunk("c1", 0.90, "art. A, §1", "pA")]
    res = _retriever(_indexer(tmp_path, chunks)).rechercher("q", k=1)
    assert res.hits[0].parent_texte == "article pA complet"  # texte parent prêt pour C3
