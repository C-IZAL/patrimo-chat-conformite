"""Périmètre DDA borné — registre fermé de la directive distribution d'assurance (2016/97).

La DDA est une **source d'appoint** : le Code des assurances (transposition) reste prioritaire pour
la citation (DDA-1). On n'indexe donc PAS la directive entière, mais un **périmètre fermé** d'articles
de **conduite des affaires** (Chapitre V, arts 17→25) et d'**IBIP** (Chapitre VI, arts 26→30) — ceux
que transpose le périmètre Code des assurances déjà indexé (L.521-1→522-7, L.516-1/2). Les chapitres
hors-conduite (immatriculation, libre prestation, sanctions, dispositions finales) sont exclus : ils
ne portent pas de règle de conseil opposable au CGP et ne feraient que bruiter le retrieval.

Considérants exclus (porté par `DdaChunker`, esprit CHUNK-3). Source de vérité = le HTML EUR-Lex
**committé** dans `data/mini_corpus/dda/` (directive complète) → ingestion reproductible hors-ligne ;
`fetch_eurlex` reste le filet si la fixture disparaissait. Acquisition d'une nouvelle version =
modification explicite ici (événement de maintenance), pas une dérive silencieuse.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from ..models import Chunk, ParentRef
from .chunkers.dda_chunker import DdaChunker

_RACINE = Path(__file__).resolve().parents[2]
_HTML = _RACINE / "data" / "mini_corpus" / "dda" / "CELEX_32016L0097_FR.html"

# périmètre fermé : conduite des affaires (Chap. V) + IBIP (Chap. VI)
PERIMETRE_DDA: tuple[str, ...] = tuple(str(n) for n in range(17, 31))

_NUM = re.compile(r"art\.\s*(\d+)")


def _num_article(reference: str) -> str:
    """Numéro d'article extrait d'une référence DDA (« …, art. 20, §1 » → « 20 »)."""
    m = _NUM.search(reference)
    return m.group(1) if m else ""


def _contenu() -> bytes:
    """HTML de la directive : fixture committée prioritaire, sinon fetch EUR-Lex (filet)."""
    if _HTML.exists():
        return _HTML.read_bytes()
    from .sources import fetch_eurlex

    return fetch_eurlex()


def chunks_dda(perimetre: tuple[str, ...] = PERIMETRE_DDA) -> tuple[tuple[Chunk, ...], dict[str, ParentRef]]:
    """Chunke la directive puis FILTRE au périmètre fermé. Renvoie (chunks, parents)."""
    res = DdaChunker().decouper(_contenu())
    garde = set(perimetre)
    chunks = tuple(c for c in res.chunks if _num_article(c.reference) in garde)
    parents = {
        pid: p for pid, p in res.parents.items() if _num_article(p.reference) in garde
    }
    return chunks, parents


def indexer_dda() -> int:
    """Embedde (Voyage) + upsert le périmètre DDA dans le store Chroma existant. Total indexé."""
    from .embedder import get_embedder
    from .indexer import Indexer

    chunks, parents = chunks_dda()
    print(f"Total DDA : {len(chunks)} chunks, {len(parents)} parents (arts {PERIMETRE_DDA[0]}→{PERIMETRE_DDA[-1]}).")
    idx = Indexer(get_embedder(), chroma_dir=_RACINE / "chroma")
    idx.indexer(chunks, parents)
    print(f"Store Chroma : {idx.compter()} chunks au total.")
    return idx.compter()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingestion bornée de la DDA (périmètre conduite + IBIP).")
    parser.add_argument("--index", action="store_true", help="embedde + indexe dans Chroma")
    args = parser.parse_args()
    if args.index:
        indexer_dda()
    else:  # dry-run : décompte par article, sans réseau
        chunks, parents = chunks_dda()
        par_art: dict[str, int] = {}
        for c in chunks:
            par_art[_num_article(c.reference)] = par_art.get(_num_article(c.reference), 0) + 1
        print(f"Périmètre DDA fermé : arts {PERIMETRE_DDA[0]}→{PERIMETRE_DDA[-1]} "
              f"→ {len(chunks)} chunks, {len(parents)} parents.")
        for num in PERIMETRE_DDA:
            print(f"  art. {num:3} → {par_art.get(num, 0):2} chunks")


if __name__ == "__main__":
    main()
