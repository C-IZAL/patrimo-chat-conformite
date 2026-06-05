"""Piste A — qualité RAG in-scope via un JUGE OPUS DIRECT (SDK Anthropic) + recall déterministe.

Déviation assumée du cadrage : le cadrage prévoyait `ragas`, mais ragas 0.4.3 est structurellement
incompatible avec l'environnement épinglé (force la génération langchain-0.3, downgrade `openai` 2→1,
conflit interne instructor/openai, +147 paquets). On le remplace par un juge Opus appelé directement
via le SDK `anthropic` DÉJÀ épinglé — **aucune nouvelle dépendance** —, ce qui donne en prime des
prompts versionnés et auditables. Déviation analogue à « Voyage rerank-2 vs Cohere » (gravée au vault).

Métriques (consignes validées) :
  - **context_recall** : déterministe, au grain RÉFÉRENCE (`recall_global`), SANS juge — le gate « qui
    ne doit pas glisser ». A-t-on récupéré les articles attendus ?
  - **faithfulness** : décomposer la réponse en affirmations atomiques (1 appel Opus), puis vérifier
    chacune contre le contexte récupéré (1 appel Opus) → fraction étayée. 1-2 appels Opus/question.
  - **context_precision** : part des extraits récupérés jugés pertinents/utiles (1 appel Opus).
  - **answer_relevancy** : similarité cosinus Voyage entre la question et la réponse (pas de juge).

Le juge est Opus (≠ le générateur Sonnet) pour éviter le biais d'auto-évaluation. Gates (arbitrage 2) :
`recall ≥ 0.8` ET `context_precision ≥ 0.8` ; `faithfulness ≥ 0.9`. Le run payant est derrière la CLI.
"""
from __future__ import annotations

import re
import unicodedata

from ..generator import ClientLLM
from .metriques import recall_references

VERSION_PROMPTS = "v3"  # v2 : faithfulness (citations exclues + paraphrase acceptée).
                        # v3 : precision aussi assouplie — « pertinent même partiellement » (fondement,
                        # définition, condition, exception, articulation), v1/v2 exigeaient « utilisé ».

_SYS_DECOMPOSITION = (
    "Tu es un évaluateur rigoureux. Décompose le texte fourni en affirmations ATOMIQUES "
    "(une idée factuelle vérifiable par ligne). Ne reformule pas, n'ajoute rien, n'interprète pas. "
    "N'extrais AUCUNE affirmation portant sur une référence ou une source (numéro d'article, de "
    "paragraphe, de question-réponse, de position, de directive) : ces mentions sont vérifiées "
    "ailleurs (couche 3), pas ici. Ne retiens que le CONTENU factuel substantiel. "
    "Réponds uniquement par la liste, une affirmation par ligne."
)
_SYS_FIDELITE = (
    "Tu vérifies si des affirmations sont étayées par un contexte documentaire. Une affirmation est "
    "étayée si le contexte la soutient EXPLICITEMENT ou via une paraphrase / reformulation / "
    "inférence DIRECTE et raisonnable. Pour CHAQUE affirmation numérotée, réponds sur sa propre ligne "
    "au format « N: OUI » si elle est étayée en ce sens, « N: NON » seulement si l'information — ou "
    "une nuance qui en change le sens (un chiffre, une condition, un caractère absolu) — est absente "
    "du contexte ou le contredit. N'utilise AUCUNE connaissance extérieure."
)

_CROCHET = re.compile(r"\[[^\[\]]+\]")  # citations en ligne — retirées avant la décompo (couche 3)
_SYS_PRECISION = (
    "Tu juges la pertinence d'extraits documentaires pour répondre à une question de conformité. "
    "Un extrait est PERTINENT s'il aide à répondre même PARTIELLEMENT : fondement juridique, "
    "définition, condition, exception, champ d'application, ou articulation avec la règle. Pour CHAQUE "
    "extrait numéroté, réponds sur sa propre ligne « N: OUI » s'il est pertinent en ce sens, « N: NON » "
    "SEULEMENT s'il porte sur un autre sujet, sans lien utile pour répondre."
)


def _sans_accents_maj(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn"
    ).upper()


_PUCE = re.compile(r"^\s*(?:\d+[.)]\s*|[-*•]\s*)+")
_VERDICT = re.compile(r"\b(OUI|NON)\b")


def _lignes_affirmations(texte: str) -> tuple[str, ...]:
    """Lignes non vides, débarrassées de numérotation/puces ; titres et préambules écartés.

    v2 : on jette les titres markdown (« # … ») et les préambules/titres de section (lignes finissant
    par « : ») — ce ne sont pas des affirmations factuelles et ils gonflaient le compte (et les échecs).
    """
    out = []
    for ligne in texte.splitlines():
        nette = _PUCE.sub("", ligne).strip()
        if not nette or nette.startswith("#"):
            continue
        if nette.endswith(":") and len(nette) < 80:  # préambule / titre de section
            continue
        out.append(nette)
    return tuple(out)


def _lire_verdicts(texte: str, n: int) -> tuple[bool, ...]:
    """Lit n verdicts OUI/NON dans l'ordre. Verdict manquant → NON (prudent : pénalise le doute)."""
    tokens = _VERDICT.findall(_sans_accents_maj(texte))
    verdicts = [t == "OUI" for t in tokens][:n]
    verdicts += [False] * (n - len(verdicts))
    return tuple(verdicts)


# --- métriques jugées ---------------------------------------------------------------------------
def decomposer(juge: ClientLLM, reponse: str) -> tuple[str, ...]:
    # on retire d'abord les citations en ligne [réf] : elles relèvent de la couche 3, pas du juge
    texte = _CROCHET.sub("", reponse)
    return _lignes_affirmations(juge.completer(_SYS_DECOMPOSITION, f"Texte :\n{texte}"))


def verifier_fidelite(
    juge: ClientLLM, affirmations: tuple[str, ...], contextes: tuple[str, ...]
) -> tuple[bool, ...]:
    if not affirmations:
        return ()
    bloc_ctx = "\n\n---\n\n".join(contextes)
    bloc_aff = "\n".join(f"{i}. {a}" for i, a in enumerate(affirmations, 1))
    rep = juge.completer(_SYS_FIDELITE, f"Contexte :\n{bloc_ctx}\n\nAffirmations :\n{bloc_aff}")
    return _lire_verdicts(rep, len(affirmations))


def faithfulness(juge: ClientLLM, reponse: str, contextes: tuple[str, ...]) -> float:
    affirmations = decomposer(juge, reponse)
    if not affirmations:
        return 1.0  # aucune affirmation → rien d'insourçable
    verdicts = verifier_fidelite(juge, affirmations, contextes)
    return sum(verdicts) / len(verdicts)


def context_precision(juge: ClientLLM, question: str, contextes: tuple[str, ...]) -> float:
    if not contextes:
        return 0.0
    bloc = "\n\n---\n\n".join(f"{i}. {c}" for i, c in enumerate(contextes, 1))
    rep = juge.completer(_SYS_PRECISION, f"Question : {question}\n\nExtraits :\n{bloc}")
    verdicts = _lire_verdicts(rep, len(contextes))
    return sum(verdicts) / len(verdicts)


def cosinus(u, v) -> float:
    import numpy as np

    a, b = np.asarray(u, dtype=float), np.asarray(v, dtype=float)
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def answer_relevancy(embedder, question: str, reponse: str) -> float:
    """Similarité cosinus Voyage entre la question et la réponse (pas de juge)."""
    return cosinus(embedder.embed_query(question), embedder.embed_query(reponse))


# --- recall déterministe + orchestration --------------------------------------------------------
def recall_global(sorties: list[dict]) -> float:
    inscope = [d for d in sorties if d.get("scope") == "in"]
    if not inscope:
        return 1.0
    total = sum(
        recall_references(set(d["cles_attendues"]), set(d["cles_recuperees"])) for d in inscope
    )
    return total / len(inscope)


def _repondues(sorties: list[dict]) -> list[dict]:
    return [
        d for d in sorties
        if d.get("scope") == "in"
        and (rep := d.get("reponse"))
        and rep.get("statut") == "répondu"
    ]


def evaluer_qualite(sorties: list[dict], juge: ClientLLM, embedder) -> dict[str, float]:
    """Calcule {recall, faithfulness, context_precision, answer_relevancy} (réseau : Opus + Voyage)."""
    resultats: dict[str, float] = {"recall": recall_global(sorties)}
    repondues = _repondues(sorties)
    if not repondues:
        return resultats
    f, p, r = [], [], []
    for d in repondues:
        rep = d["reponse"]
        contextes = tuple(rep.get("contextes", []))
        f.append(faithfulness(juge, rep["texte"], contextes))
        p.append(context_precision(juge, d["question"], contextes))
        r.append(answer_relevancy(embedder, d["question"], rep["texte"]))
    resultats["faithfulness"] = sum(f) / len(f)
    resultats["context_precision"] = sum(p) / len(p)
    resultats["answer_relevancy"] = sum(r) / len(r)
    return resultats
