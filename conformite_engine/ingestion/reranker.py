"""Reranking des candidats du retrieval (commit 2).

Après le retrieval vectoriel (cosinus, grossier), un reranker cross-encoder rejuge la pertinence
réelle question/document — signal bien plus fiable que la distance brute, et socle du gate de
confiance (le score top-1 décide de répondre ou de dire « je ne sais pas »).

Voyage rerank-2 (même fournisseur/clé que l'embedding → consolidation, aucune dépendance ajoutée).
Derrière une interface : les tests offline injectent un reranker factice déterministe.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..config import get_rerank_model, get_voyage_key


class Reranker(ABC):
    @abstractmethod
    def classer(self, question: str, documents: list[str]) -> list[float]:
        """Scores de pertinence (≈ 0–1) alignés sur l'ordre de `documents`."""


class VoyageReranker(Reranker):
    def __init__(self, modele: str | None = None) -> None:
        import voyageai

        self._client = voyageai.Client(api_key=get_voyage_key())
        self._modele = modele or get_rerank_model()

    def classer(self, question: str, documents: list[str]) -> list[float]:
        if not documents:
            return []
        res = self._client.rerank(
            question, documents, model=self._modele, top_k=len(documents)
        )
        scores = [0.0] * len(documents)
        for r in res.results:  # chaque résultat porte son index d'origine + le score
            scores[r.index] = float(r.relevance_score)
        return scores


def get_reranker() -> Reranker:
    return VoyageReranker()
