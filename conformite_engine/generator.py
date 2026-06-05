"""Génération ancrée + orchestration anti-hallucination (commit 3).

Assemble les trois couches anti-hallucination autour du LLM :

  1. **avant** — le gate de confiance du retrieval (commit 2) : si la recherche refuse (rien de
     pertinent dans le corpus), on renvoie un refus DÉTERMINISTE sans même appeler le LLM ;
  2. **pendant** — la contrainte au prompt (couche 2, ici) : « réponds UNIQUEMENT à partir du
     contexte fourni, cite chaque affirmation entre crochets avec une référence exacte du contexte,
     n'invente aucun chiffre » ;
  3. **après** — le vérificateur de citations (couche 3, `verificateur.py`) : citations ⊆ contexte et
     chaque chiffre affiché ⊆ texte des articles cités (FISC-1).

Sur anomalie, on régénère **une seule fois** (borné, pas de boucle) avec un prompt qui **nomme**
l'anomalie précise pour une correction ciblée. Si l'anomalie persiste → refus terminal
`refus_invérifiable`, message DISTINCT du refus de gate `refus_hors_corpus` (le premier dit « rien de
pertinent », le second « pertinent mais insourçable ») — distinction utile à l'UX et au debug.

Mentions de conformité (FISC-2) apposées déterministement par `mentions.py` selon les sources
réellement citées dans la réponse finale.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal, Protocol

from .config import get_anthropic_key, get_anthropic_model
from .mentions import composer_disclaimer, composer_fraicheur
from .retrieval import Hit, ResultatRecherche
from .verificateur import Anomalie, VerificateurCitations

_MAX_RETRY = 1  # verrouillé : une seule régénération, jamais de boucle

StatutReponse = Literal[
    "répondu", "refus_hors_corpus", "refus_hors_contexte", "refus_invérifiable"
]

# Déclin de PREMIÈRE CLASSE : quand le contexte récupéré ne permet pas de répondre, le LLM émet ce
# marqueur EXACT (détectable, pas de la prose à deviner) ; le générateur le mappe à
# `refus_hors_contexte`, distinct du refus de gate, et SANS mentions FISC-2 (un déclin ne porte ni
# disclaimer ni fraîcheur).
_MARQUEUR_HORS_CONTEXTE = "HORS_CONTEXTE"


def _est_declin(texte: str) -> bool:
    return texte.strip().upper().startswith(_MARQUEUR_HORS_CONTEXTE)


_MSG_HORS_CORPUS = (
    "Je ne trouve pas, dans le corpus réglementaire couvert (doctrine AMF, CIF/PSI du CMF, DDA, "
    "fiscalité patrimoniale CGI bornée), d'élément permettant de répondre de façon fiable à cette "
    "question. Je préfère ne pas répondre plutôt que d'avancer une information non sourcée."
)
_MSG_HORS_CONTEXTE = (
    "Les articles du corpus que j'ai retrouvés ne traitent pas de cette question. Je préfère ne pas "
    "répondre plutôt que d'avancer une information non sourcée ou extérieure au corpus."
)
_MSG_INVERIFIABLE = (
    "J'ai trouvé des textes potentiellement pertinents, mais je ne parviens pas à sourcer de façon "
    "fiable un point de la réponse (un chiffre ou une citation reste invérifiable). Par prudence, je "
    "préfère ne pas le formuler. Vous pouvez reformuler ou préciser votre question."
)

# GEN-1 v2 (commit 4) : durcissement anti sur-portée. Le run d'éval C4 a montré que les rares
# infidélités substantielles venaient de qualificatifs ABSOLUS ajoutés (« de plein droit »,
# « intégralité ») là où l'article est conditionnel / par tranches. La règle 5 cible ce défaut.
_SYSTEME = (
    "Tu es un assistant de conformité réglementaire pour conseillers en gestion de patrimoine "
    "français. Règles STRICTES :\n"
    "- Réponds UNIQUEMENT à partir des articles fournis dans le contexte. N'utilise aucune "
    "connaissance extérieure.\n"
    "- Cite chaque affirmation en ligne, entre crochets, en reprenant EXACTEMENT une référence "
    "présente dans le contexte, par exemple [CGI, art. 990 I] ou [L. 533-12 CMF]. N'ajoute pas en "
    "prose une précision de sous-référence (numéro de question-réponse, de paragraphe) qui n'est pas "
    "explicitement dans le contexte.\n"
    "- N'invente AUCUN chiffre (montant, taux, seuil, durée) : ne mentionne un chiffre que s'il "
    "figure dans le texte d'un article que tu cites.\n"
    "- Ne DURCIS ni n'ABSOLUTISE jamais une règle au-delà du texte. N'emploie pas de qualificatif "
    "absolu (« sans exception », « de plein droit », « automatiquement », « dans tous les cas », "
    "« sur l'intégralité / la totalité ») s'il ne figure pas dans l'article. Reflète fidèlement les "
    "CONDITIONS (« sous réserve de… », « si les conditions de … sont remplies ») et les mécanismes "
    "par TRANCHES / paliers quand l'article les prévoit (ne présente pas comme global un calcul par "
    "tranches).\n"
    "- Si le contexte ne permet pas de répondre, NE rédige RIEN d'autre que le marqueur EXACT "
    "`HORS_CONTEXTE` (seul, sur une ligne, sans phrase d'explication). En particulier, ne suggère et "
    "ne cite AUCUNE référence ni source extérieure au contexte (pas d'article d'un autre code, pas de "
    "renvoi à un tiers, pas de « consulter… ») : ce serait de la connaissance extérieure, interdite.\n"
    "- Réponds en français, de façon concise et structurée. N'ajoute ni disclaimer ni date : ils "
    "sont ajoutés automatiquement."
)


@dataclass(frozen=True)
class ReponseConforme:
    question: str
    statut: StatutReponse
    texte: str
    niveau_confiance: str  # "élevé" | "moyen" | "faible" pour une réponse ; sinon vide
    citations: tuple[str, ...]
    sources: tuple[str, ...]
    disclaimer: str
    fraicheur: str
    anomalies: tuple[Anomalie, ...]  # anomalies finales (vides si propre) — métriques C4
    retry_effectue: bool
    hits: tuple[Hit, ...]


class ClientLLM(ABC):
    """Interface minimale d'un client de complétion (un tour, sans état)."""

    @abstractmethod
    def completer(self, systeme: str, utilisateur: str) -> str: ...


class AnthropicClient(ClientLLM):
    def __init__(self, modele: str | None = None, max_tokens: int = 1024, max_essais: int = 6) -> None:
        import anthropic

        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=get_anthropic_key())
        self._modele = modele or get_anthropic_model()
        self._max_tokens = max_tokens
        self._max_essais = max_essais

    def completer(self, systeme: str, utilisateur: str) -> str:
        import random
        import time

        # backoff sur rate limit (429) : la fenêtre de quota TPM/RPM est de 60 s, on attend le
        # prochain créneau (+ jitter). Même pattern que VoyageEmbedder. Utile au run d'éval (lot
        # de générations) comme en prod (UI, commit 5).
        for essai in range(self._max_essais):
            try:
                reponse = self._client.messages.create(
                    model=self._modele,
                    max_tokens=self._max_tokens,
                    system=systeme,
                    messages=[{"role": "user", "content": utilisateur}],
                )
                return "".join(bloc.text for bloc in reponse.content if bloc.type == "text")
            except self._anthropic.RateLimitError:
                if essai == self._max_essais - 1:
                    raise
                time.sleep(min(65.0, 20.0 * (essai + 1)) + random.uniform(0, 3))
        raise RuntimeError("Anthropic : échec après backoff (rate limit persistant).")


class _RetrieverLike(Protocol):
    def rechercher(self, question: str, k: int = ...) -> ResultatRecherche: ...


class Generator:
    def __init__(
        self,
        retriever: _RetrieverLike,
        client: ClientLLM,
        verificateur: VerificateurCitations | None = None,
    ) -> None:
        self._retriever = retriever
        self._client = client
        self._verificateur = verificateur or VerificateurCitations()

    def repondre(self, question: str, k: int = 5) -> ReponseConforme:
        res = self._retriever.rechercher(question, k=k)
        if res.refus:
            return self._refus(question, "refus_hors_corpus", _MSG_HORS_CORPUS, res.hits, False)

        contexte = self._bloc_contexte(res.hits)
        texte = self._client.completer(_SYSTEME, self._prompt_initial(question, contexte))
        if _est_declin(texte):  # déclin de première classe (couche 2) → refus distinct, sans mentions
            return self._refus(question, "refus_hors_contexte", _MSG_HORS_CONTEXTE, res.hits, False)
        rapport = self._verificateur.verifier(texte, res.hits)

        retry = False
        if not rapport.ok:
            retry = True
            texte = self._client.completer(
                _SYSTEME, self._prompt_retry(question, contexte, texte, rapport.anomalies)
            )
            if _est_declin(texte):
                return self._refus(question, "refus_hors_contexte", _MSG_HORS_CONTEXTE, res.hits, True)
            rapport = self._verificateur.verifier(texte, res.hits)
            if not rapport.ok:
                return self._refus(
                    question, "refus_invérifiable", _MSG_INVERIFIABLE, res.hits, True,
                    anomalies=rapport.anomalies,
                )

        return ReponseConforme(
            question=question,
            statut="répondu",
            texte=texte,
            niveau_confiance=res.niveau,
            citations=rapport.references_citees,
            sources=tuple(sorted(rapport.sources_citees)),
            disclaimer=composer_disclaimer(rapport.sources_citees),
            fraicheur=composer_fraicheur(rapport.sources_citees),
            anomalies=(),
            retry_effectue=retry,
            hits=res.hits,
        )

    # --- refus (les deux familles) ---
    def _refus(
        self,
        question: str,
        statut: StatutReponse,
        message: str,
        hits: tuple[Hit, ...],
        retry: bool,
        anomalies: tuple[Anomalie, ...] = (),
    ) -> ReponseConforme:
        return ReponseConforme(
            question=question, statut=statut, texte=message, niveau_confiance="refus",
            citations=(), sources=(), disclaimer="", fraicheur="", anomalies=anomalies,
            retry_effectue=retry, hits=hits,
        )

    # --- montage des prompts (couche 2) ---
    @staticmethod
    def _bloc_contexte(hits: tuple[Hit, ...]) -> str:
        blocs = []
        for h in hits:
            corps = h.parent_texte or h.texte
            blocs.append(f"[{h.reference}] ({h.source})\n{corps}")
        return "\n\n---\n\n".join(blocs)

    @staticmethod
    def _prompt_initial(question: str, contexte: str) -> str:
        return (
            f"Question : {question}\n\n"
            "Contexte — articles disponibles (cite EXACTEMENT ces références entre crochets) :\n\n"
            f"{contexte}"
        )

    @staticmethod
    def _prompt_retry(
        question: str, contexte: str, reponse_precedente: str, anomalies: tuple[Anomalie, ...]
    ) -> str:
        liste = "\n".join(f"- {a.detail}" for a in anomalies)
        return (
            f"Question : {question}\n\n"
            "Ta réponse précédente comporte des points NON sourçables qui doivent être corrigés :\n"
            f"{liste}\n\n"
            "Réponse précédente :\n"
            f"{reponse_precedente}\n\n"
            "Corrige UNIQUEMENT ces points : soit en citant l'article exact du contexte qui les "
            "justifie, soit en retirant l'affirmation non sourçable. N'introduis aucun nouveau "
            "chiffre ni aucune référence absente du contexte.\n\n"
            "Contexte — articles disponibles :\n\n"
            f"{contexte}"
        )


def get_generator(retriever: _RetrieverLike) -> Generator:
    """Fabrique le générateur avec le client Anthropic réel (nécessite ANTHROPIC_API_KEY)."""
    return Generator(retriever, AnthropicClient())


# --- smoke génération (réseau : Voyage embed+rerank + Anthropic, sur le store chroma/ existant) ---
def main() -> None:
    from pathlib import Path

    from .ingestion.embedder import get_embedder
    from .ingestion.indexer import Indexer
    from .ingestion.reranker import get_reranker
    from .retrieval import Retriever

    idx = Indexer(get_embedder(), chroma_dir=str(Path(__file__).resolve().parent.parent / "chroma"))
    gen = get_generator(Retriever(idx, get_reranker()))
    questions = (
        "Quelle est la fiscalité d'un rachat sur un contrat d'assurance-vie de plus de huit ans ?",
        "Quelles obligations d'information un conseiller en investissements financiers doit-il respecter ?",
        "Comment résilier un bail commercial avant son terme ?",  # hors-corpus → refus de gate
    )
    for q in questions:
        rep = gen.repondre(q, k=5)
        print("=" * 100)
        print(f"Q: {q}")
        print(f"   statut={rep.statut}  confiance={rep.niveau_confiance}  retry={rep.retry_effectue}")
        print(f"\n{rep.texte}\n")
        if rep.citations:
            print(f"   citations : {', '.join(rep.citations)}")
        if rep.disclaimer:
            print(f"   {rep.disclaimer}")
        if rep.fraicheur:
            print(f"   {rep.fraicheur}")
        if rep.anomalies:
            print(f"   ⚠ anomalies finales : {[a.fragment for a in rep.anomalies]}")
    print("=" * 100)


if __name__ == "__main__":
    main()
