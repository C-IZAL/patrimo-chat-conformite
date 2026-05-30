"""Test offline de l'indexer : Chroma + parent store + retrieval, via un embedder factice déterministe.

L'embedder factice produit un vecteur "sac de mots" hashé normalisé : la similarité reflète le
recouvrement lexical, suffisant pour valider le câblage indexation → Chroma → retrieval sans réseau.
"""
from __future__ import annotations

import hashlib
import math

from conformite_engine.ingestion.embedder import Embedder
from conformite_engine.ingestion.indexer import Indexer
from conformite_engine.models import Chunk, ParentRef

_DIM = 64


def _vecteur(texte: str) -> list[float]:
    v = [0.0] * _DIM
    for mot in texte.lower().split():
        h = int(hashlib.md5(mot.encode()).hexdigest(), 16)
        v[h % _DIM] += 1.0
    norme = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norme for x in v]


class FakeEmbedder(Embedder):
    def embed_documents(self, textes):
        return [_vecteur(t) for t in textes]

    def embed_query(self, texte):
        return _vecteur(texte)


def _chunk(cid: str, texte: str, ref: str, parent_id: str = "p1") -> Chunk:
    return Chunk(
        id=cid, texte=texte, source="DDA", reference=ref, type="paragraphe",
        parent_id=parent_id, parent_texte_ref="Directive (UE) 2016/97, art. 20",
        hierarchie="Directive (UE) 2016/97 > Art. 20", url="https://eur-lex.europa.eu/x",
        contraignant=True, date_vigueur="2018-10-01",
    )


def test_index_compte_et_retrieval(tmp_path):
    chunks = (
        _chunk("c1", "Le distributeur précise s'il fournit un conseil avant la conclusion du contrat", "art. 20, §1"),
        _chunk("c2", "Les exigences de compétence et de formation professionnelle continue", "art. 10, §2"),
        _chunk("c3", "Le document d'information sur le produit d'assurance contient les garanties", "art. 20, §8"),
    )
    parents = {"p1": ParentRef("p1", "Directive (UE) 2016/97, art. 20", "texte parent complet", "https://x", "DDA")}
    idx = Indexer(FakeEmbedder(), chroma_dir=tmp_path / "chroma")

    assert idx.indexer(chunks, parents) == 3
    assert idx.compter() == 3

    hits = idx.rechercher("compétence et formation professionnelle continue", n=3)
    assert hits[0]["id"] == "c2"  # le plus proche lexicalement remonte en tête
    assert hits[0]["reference"] == "art. 10, §2"
    assert hits[0]["source"] == "DDA"


def test_parent_store_resolu(tmp_path):
    chunks = (_chunk("c1", "texte", "art. 20, §1"),)
    parents = {"p1": ParentRef("p1", "Directive (UE) 2016/97, art. 20", "texte parent", "https://x", "DDA")}
    idx = Indexer(FakeEmbedder(), chroma_dir=tmp_path / "chroma")
    idx.indexer(chunks, parents)

    p = idx.get_parent("p1")
    assert p is not None
    assert p["reference"] == "Directive (UE) 2016/97, art. 20"
    assert idx.get_parent("inexistant") is None


def test_prefixe_documents_jamais_query(tmp_path):
    """EMB-2 : les documents sont embeddés préfixés, la question est embeddée brute."""
    capture = {"docs": [], "queries": []}

    class SpyEmbedder(Embedder):
        def embed_documents(self, textes):
            capture["docs"] = list(textes)
            return [_vecteur(t) for t in textes]

        def embed_query(self, texte):
            capture["queries"].append(texte)
            return _vecteur(texte)

    c = _chunk("c1", "Le distributeur précise s'il fournit un conseil", "art. 20, §1")
    idx = Indexer(SpyEmbedder(), chroma_dir=tmp_path / "chroma")
    idx.indexer((c,), {})
    idx.rechercher("ma question brute du collaborateur", n=1)

    assert capture["docs"][0] == c.texte_a_indexer()       # document = texte préfixé
    assert capture["docs"][0].startswith(c.hierarchie)
    assert capture["queries"] == ["ma question brute du collaborateur"]  # query = brute
