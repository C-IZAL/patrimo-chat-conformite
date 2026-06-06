"""Lecture des paramètres d'environnement (embedding, PISTE, Anthropic).

Secrets via os.environ exclusivement (jamais st.secrets) — pattern stack-dev-cycle1 (règle SEC-1).
"""
from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

_MODELE_ANTHROPIC_DEFAUT = "claude-sonnet-4-6"
_PROVIDER_EMBEDDING_DEFAUT = "voyage"
_MODELES_EMBEDDING_DEFAUT = {
    "voyage": "voyage-3-large",
    "openai": "text-embedding-3-large",
}
_PISTE_BASE_URL_DEFAUT = "https://api.piste.gouv.fr"
_PISTE_OAUTH_URL_DEFAUT = "https://oauth.piste.gouv.fr/api/oauth/token"


class CleApiManquante(RuntimeError):
    """Levée quand une clé d'API / un secret requis est absent de l'environnement."""


def _exiger_env(nom: str) -> str:
    valeur = os.environ.get(nom)
    if not valeur:
        raise CleApiManquante(
            f"Variable d'environnement {nom} absente. "
            "Définissez-la dans le fichier .env ou dans l'environnement."
        )
    return valeur


# --- Anthropic (génération, commit 3) ---
def get_anthropic_key() -> str:
    return _exiger_env("ANTHROPIC_API_KEY")


def get_anthropic_model() -> str:
    return os.environ.get("ANTHROPIC_MODEL", _MODELE_ANTHROPIC_DEFAUT)


# --- Embedding (Voyage par défaut, OpenAI en fallback) ---
def get_embedding_provider() -> str:
    return os.environ.get("EMBEDDING_PROVIDER", _PROVIDER_EMBEDDING_DEFAUT).strip().lower()


def get_embedding_model() -> str:
    explicite = os.environ.get("EMBEDDING_MODEL")
    if explicite:
        return explicite
    return _MODELES_EMBEDDING_DEFAUT.get(
        get_embedding_provider(), _MODELES_EMBEDDING_DEFAUT["voyage"]
    )


def get_voyage_key() -> str:
    return _exiger_env("VOYAGE_API_KEY")


def get_openai_key() -> str:
    return _exiger_env("OPENAI_API_KEY")


# --- Retrieval / reranking (commit 2) ---
def get_rerank_model() -> str:
    return os.environ.get("VOYAGE_RERANK_MODEL", "rerank-2")


def get_seuil_refus() -> float:
    """Score reranker top-1 minimal pour répondre ; en deçà → « je ne sais pas » (refus de gate).

    CALIBRÉ au commit 4 sur le golden dataset = **0.30**. Raison : le score reranker ne sépare PAS
    proprement in-scope et hors-corpus (négatifs jusqu'à 0.566, in-scope dès 0.328). Monter le gate
    pour refuser tous les négatifs sacrifierait ~5 questions in-scope. On choisit donc un gate BAS qui
    PRÉSERVE le recall, et on s'appuie sur la 2ᵉ couche (déclin de génération `refus_hors_contexte`)
    pour refuser les négatifs : mesuré 100 % de refus négatifs au niveau SYSTÈME, 0 faux refus in-scope.
    Caveat de MARGE : 0.30 est juste sous le plus bas score in-scope observé (0.328, av-deces-apres70) —
    marge mince ; un futur article in-scope au score < 0.30 serait refusé à tort au gate. À re-calibrer
    si le périmètre/le reranker change. `seuil_eleve` (confiance élevé/moyen) reste NON calibré (C5).
    """
    return float(os.environ.get("RETRIEVAL_SEUIL_REFUS", "0.30"))


def get_seuil_eleve() -> float:
    """Score top-1 au-delà duquel la confiance peut être « élevée ».

    NON calibré : la calibration de l'indicateur de confiance (élevé/moyen/faible) sur
    `confiance_attendue` du golden est une tâche du commit 5 (UI). Reste à 0.70 d'ici là.
    """
    return float(os.environ.get("RETRIEVAL_SEUIL_ELEVE", "0.70"))


# --- PISTE / API Légifrance (OAuth) ---
def get_piste_client_id() -> str:
    return _exiger_env("PISTE_CLIENT_ID")


def get_piste_client_secret() -> str:
    return _exiger_env("PISTE_CLIENT_SECRET")


def get_piste_base_url() -> str:
    return os.environ.get("PISTE_BASE_URL", _PISTE_BASE_URL_DEFAUT)


def get_piste_oauth_url() -> str:
    return os.environ.get("PISTE_OAUTH_URL", _PISTE_OAUTH_URL_DEFAUT)
