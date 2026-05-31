"""Indexation Chroma (persistée) + parent store JSON.

Les chunks enfants sont embeddés (texte préfixé du contexte, EMB-2) puis écrits dans la collection
Chroma `corpus`. Les parents (articles/sections complets) ne sont PAS indexés — ils ne doivent pas
polluer le retrieval — mais persistés dans `parents.json`, résolus par `parent_id` à la génération
(commit 3). Espace de similarité = cosinus.
"""
from __future__ import annotations

import json
from pathlib import Path

import chromadb

from ..models import Chunk, ParentRef
from .embedder import Embedder

_COLLECTION = "corpus"


class Indexer:
    def __init__(
        self,
        embedder: Embedder,
        chroma_dir: str | Path = "chroma",
        collection: str = _COLLECTION,
    ) -> None:
        self._embedder = embedder
        self._dir = Path(chroma_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self._dir))
        self._collection = self._client.get_or_create_collection(
            name=collection, metadata={"hnsw:space": "cosine"}
        )
        self._parents_path = self._dir / "parents.json"

    def indexer(self, chunks: tuple[Chunk, ...], parents: dict[str, ParentRef]) -> int:
        """Embedde (avec préfixe) et upsert les chunks ; fusionne le parent store. Renvoie le nombre indexé."""
        if chunks:
            textes = [c.texte_a_indexer() for c in chunks]  # préfixe contexte → DOCUMENTS uniquement
            embeddings = self._embedder.embed_documents(textes)
            self._collection.upsert(
                ids=[c.id for c in chunks],
                embeddings=embeddings,
                documents=[c.texte for c in chunks],  # texte brut affiché / renvoyé
                metadatas=[c.to_chroma_metadata() for c in chunks],
            )
        self._fusionner_parents(parents)
        return len(chunks)

    def rechercher(self, question: str, n: int = 5) -> list[dict]:
        """Retrieval brut : embedde la QUESTION BRUTE (EMB-2) et renvoie les n plus proches."""
        vecteur = self._embedder.embed_query(question)
        res = self._collection.query(
            query_embeddings=[vecteur],
            n_results=n,
            include=["documents", "metadatas", "distances"],
        )
        hits: list[dict] = []
        for i in range(len(res["ids"][0])):
            meta = res["metadatas"][0][i]
            texte = res["documents"][0][i] or ""
            hits.append(
                {
                    "id": res["ids"][0][i],
                    "reference": meta.get("reference", ""),
                    "source": meta.get("source", ""),
                    "distance": res["distances"][0][i],
                    "texte": texte,  # document complet (sert au reranking)
                    "extrait": texte[:200],  # tronqué pour affichage
                    "parent_id": meta.get("parent_id", ""),
                    "parent_texte_ref": meta.get("parent_texte_ref", ""),
                    "type": meta.get("type", ""),
                    "hierarchie": meta.get("hierarchie", ""),
                    "url": meta.get("url", ""),
                    "date_vigueur": meta.get("date_vigueur", ""),
                }
            )
        return hits

    def get_parent(self, parent_id: str) -> dict | None:
        if not self._parents_path.exists():
            return None
        return json.loads(self._parents_path.read_text("utf-8")).get(parent_id)

    def compter(self) -> int:
        return self._collection.count()

    def _fusionner_parents(self, parents: dict[str, ParentRef]) -> None:
        existant: dict = {}
        if self._parents_path.exists():
            existant = json.loads(self._parents_path.read_text("utf-8"))
        for pid, p in parents.items():
            existant[pid] = {
                "parent_id": p.parent_id,
                "reference": p.reference,
                "texte": p.texte,
                "url": p.url,
                "source": p.source,
            }
        self._parents_path.write_text(
            json.dumps(existant, ensure_ascii=False, indent=2), encoding="utf-8"
        )
