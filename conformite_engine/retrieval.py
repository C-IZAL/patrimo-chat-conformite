"""Retrieval déterministe + reranking + gate de confiance (commit 2).

Pipeline, sans aucun LLM (la génération ancrée est le commit 3) :

    question → embed_query (brut, EMB-2) → Chroma over-fetch (~20) → rerank (Voyage rerank-2)
             → top-k → score de confiance → gate « je ne sais pas »

Le **score de confiance** est le score reranker du top-1 (proxy bien plus fiable que le cosinus brut).
Le **niveau** (élevé / moyen / faible) combine ce score ET le nombre de **sources concordantes**.

⚠️ Définition de « sources concordantes » (consigne de revue) : nombre de **parents (articles)
DISTINCTS** parmi les hits du top-k dont le score dépasse le seuil de refus. C'est une mesure de
**corroboration par des provisions indépendantes** (plusieurs articles différents convergent), PAS
la redondance de plusieurs chunks d'un même article (qui ne renforce pas la fiabilité).

Seuils : placeholders provisoires (`config.get_seuil_*`), **calibrés pour de vrai au commit 4** sur le
golden dataset (objectif : 100 % de refus hors-corpus sans refus à tort). Le gate doit notamment
refuser les questions fiscales hors-scope (revenus fonciers, IS, international — cf. FISC-2) : une
question hors-corpus obtient un score reranker top-1 bas → refus.
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import get_seuil_eleve, get_seuil_refus
from .ingestion.indexer import Indexer
from .ingestion.reranker import Reranker

_SUR_ECHANTILLON = 20  # candidats récupérés en cosinus avant reranking


@dataclass(frozen=True)
class Hit:
    """Un chunk retenu, avec son article parent résolu (texte complet fourni au LLM en C3)."""

    reference: str
    source: str
    score: float
    texte: str
    parent_id: str
    parent_reference: str
    parent_texte: str
    url: str
    date_vigueur: str


@dataclass(frozen=True)
class ResultatRecherche:
    question: str
    refus: bool
    niveau: str  # "refus" | "faible" | "moyen" | "élevé"
    score_top1: float
    sources_concordantes: int
    hits: tuple[Hit, ...]


class Retriever:
    def __init__(
        self,
        indexer: Indexer,
        reranker: Reranker,
        seuil_refus: float | None = None,
        seuil_eleve: float | None = None,
        sur_echantillon: int = _SUR_ECHANTILLON,
    ) -> None:
        self._indexer = indexer
        self._reranker = reranker
        self._seuil_refus = get_seuil_refus() if seuil_refus is None else seuil_refus
        self._seuil_eleve = get_seuil_eleve() if seuil_eleve is None else seuil_eleve
        self._sur_echantillon = sur_echantillon

    def rechercher(self, question: str, k: int = 5) -> ResultatRecherche:
        candidats = self._indexer.rechercher(question, n=self._sur_echantillon)
        if not candidats:
            return ResultatRecherche(question, True, "refus", 0.0, 0, ())

        scores = self._reranker.classer(question, [c["texte"] for c in candidats])
        for c, s in zip(candidats, scores):
            c["score"] = s
        candidats.sort(key=lambda c: c["score"], reverse=True)
        top = candidats[:k]

        score_top1 = top[0]["score"]
        refus = score_top1 < self._seuil_refus
        # sources concordantes = parents (articles) DISTINCTS au-dessus du seuil dans le top-k
        concordantes = len(
            {c["parent_id"] for c in top if c["score"] >= self._seuil_refus and c["parent_id"]}
        )
        niveau = self._niveau(score_top1, concordantes, refus)
        hits = tuple(self._vers_hit(c) for c in top)
        return ResultatRecherche(question, refus, niveau, score_top1, concordantes, hits)

    def _niveau(self, top1: float, concordantes: int, refus: bool) -> str:
        if refus:
            return "refus"
        if top1 >= self._seuil_eleve:
            return "élevé" if concordantes >= 2 else "moyen"
        return "moyen" if concordantes >= 2 else "faible"

    def _vers_hit(self, c: dict) -> Hit:
        parent = self._indexer.get_parent(c["parent_id"]) or {}
        return Hit(
            reference=c["reference"],
            source=c["source"],
            score=c["score"],
            texte=c["texte"],
            parent_id=c["parent_id"],
            parent_reference=parent.get("reference", ""),
            parent_texte=parent.get("texte", ""),
            url=c["url"],
            date_vigueur=c["date_vigueur"],
        )


# --- smoke retrieval (réseau : Voyage embed + rerank sur le store chroma/ existant) ---
_QUESTIONS_SCOPE = (
    "Quelle est la fiscalité d'un rachat sur un contrat d'assurance-vie de plus de huit ans ?",
    "À quelles conditions s'applique l'exonération Dutreil sur la transmission de titres de société ?",
    "Quels actifs entrent dans l'assiette de l'impôt sur la fortune immobilière ?",
    "Quelles obligations d'information un conseiller en investissements financiers doit-il respecter ?",
    "Un prestataire de services d'investissement peut-il percevoir des rétrocessions de commissions ?",
)
_QUESTIONS_HORS_SCOPE = (
    "Comment sont imposés les revenus fonciers d'un bien locatif nu ?",  # proche IFI → collision
    "Comment résilier un bail commercial avant son terme ?",  # franchement hors-corpus
)


def main() -> None:
    from pathlib import Path

    from .ingestion.embedder import get_embedder
    from .ingestion.reranker import get_reranker

    idx = Indexer(get_embedder(), chroma_dir=str(Path(__file__).resolve().parent.parent / "chroma"))
    retriever = Retriever(idx, get_reranker())
    print(f"Store : {idx.compter()} chunks | seuils provisoires refus={retriever._seuil_refus} "
          f"élevé={retriever._seuil_eleve}\n")
    for q in (*_QUESTIONS_SCOPE, *_QUESTIONS_HORS_SCOPE):
        res = retriever.rechercher(q, k=4)
        verdict = "⛔ REFUS" if res.refus else f"✅ {res.niveau}"
        print("=" * 100)
        print(f"Q: {q}")
        print(f"   top1={res.score_top1:.3f}  concordantes={res.sources_concordantes}  → {verdict}")
        for h in res.hits:
            print(f"     [{h.score:.3f}] {h.source:16} {h.reference}")
    print("=" * 100)


if __name__ == "__main__":
    main()
