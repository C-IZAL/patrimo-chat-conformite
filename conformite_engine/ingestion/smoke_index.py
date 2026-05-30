"""CLI smoke : chunk + embed + index le mini-corpus, puis retrieval brut sur les 5 questions de
démarrage. Hors du `pytest -q` offline (nécessite réseau + VOYAGE_API_KEY pour l'embedding).

    python -m conformite_engine.ingestion.smoke_index
    python -m conformite_engine.ingestion.smoke_index --question "ma question" --n 5

C'est ici qu'on observe la qualité de Voyage-3-large sur le français réglementaire pour acter la
décision embedding (Voyage retenu ; OpenAI codé non benchmarké faute de clé).
"""
from __future__ import annotations

import argparse
from pathlib import Path

from .chunkers.amf_chunker import AmfChunker
from .chunkers.dda_chunker import DdaChunker
from .embedder import get_embedder
from .indexer import Indexer

_RACINE = Path(__file__).resolve().parents[2]
_MINI = _RACINE / "data" / "mini_corpus"

# registre des documents AMF du mini-corpus (doc_id + url + date de vigueur)
_AMF_DOCS = [
    {
        "fichier": "DOC-2006-23.pdf",
        "doc_id": "DOC-2006-23",
        "url": "https://www.amf-france.org/sites/institutionnel/files/private/2023-10/doc-2006-23_vf7.pdf",
        "date": "2023-09-28",
    },
]

QUESTIONS_DEMARRAGE = [
    "Quelles informations communiquer au client avant la souscription d'un instrument financier ?",
    "Comment formaliser l'évaluation d'adéquation avant un conseil en investissement ?",
    "Un CIF peut-il percevoir des rétrocessions de commissions, et sous quelles conditions ?",
    "Quel devoir de conseil s'applique à la distribution d'un contrat d'assurance-vie ?",
    "Quelles sont mes obligations en matière de prévention des conflits d'intérêts ?",
]


def construire_mini_corpus():
    """Chunk les fixtures présentes dans data/mini_corpus/. Renvoie (chunks, parents)."""
    chunks = []
    parents: dict = {}

    for html_path in sorted((_MINI / "dda").glob("*.html")):
        res = DdaChunker().decouper(html_path.read_bytes())
        chunks += list(res.chunks)
        parents.update(res.parents)
        print(f"  DDA    {html_path.name:34} → {len(res.chunks):4d} chunks")

    for doc in _AMF_DOCS:
        p = _MINI / "amf" / doc["fichier"]
        if not p.exists():
            continue
        res = AmfChunker(
            doc_id=doc["doc_id"], url=doc["url"], date_vigueur=doc["date"]
        ).decouper(p.read_bytes())
        chunks += list(res.chunks)
        parents.update(res.parents)
        print(f"  AMF    {doc['fichier']:34} → {len(res.chunks):4d} chunks")

    codes = sorted((_MINI / "codes").glob("*.json"))
    if codes:
        from .chunkers.code_chunker import CodeChunker  # livré une fois PISTE branché

        for jp in codes:
            res = CodeChunker.depuis_fichier(jp)
            chunks += list(res.chunks)
            parents.update(res.parents)
            print(f"  CODES  {jp.name:34} → {len(res.chunks):4d} chunks")
    else:
        print("  CODES  (aucune fixture — en attente des identifiants PISTE)")

    return tuple(chunks), parents


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke RAG : index mini-corpus + retrieval brut.")
    parser.add_argument("--question", action="append", help="question ad hoc (répétable)")
    parser.add_argument("--n", type=int, default=5, help="nombre de résultats par question")
    args = parser.parse_args()

    print("Construction du mini-corpus…")
    chunks, parents = construire_mini_corpus()
    print(f"Total : {len(chunks)} chunks, {len(parents)} parents.\n")

    print("Embedding + indexation Chroma (Voyage)…")
    idx = Indexer(get_embedder(), chroma_dir=_RACINE / "chroma")
    idx.indexer(chunks, parents)
    print(f"Indexé : {idx.compter()} chunks dans Chroma.\n")

    for q in args.question or QUESTIONS_DEMARRAGE:
        print("=" * 100)
        print("Q:", q)
        for h in idx.rechercher(q, n=args.n):
            print(
                f"  [{h['distance']:.3f}] {h['source']:14} {h['reference']:36} "
                f"{h['extrait'][:80]!r}"
            )
    print("=" * 100)


if __name__ == "__main__":
    main()
