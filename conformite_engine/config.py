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
    """Score reranker top-1 minimal pour répondre ; en deçà → « je ne sais pas ».

    PLACEHOLDER provisoire (assumé temporaire) — la vraie valeur est calibrée au commit 4 sur le
    golden dataset (viser 100 % de refus hors-corpus sans refus à tort). Valeur 0.50 fixée d'après le
    smoke C2 (Voyage rerank-2) : in-scope observé ≥ 0.63, hors-scope ≤ 0.46 → seuil entre les deux.
    """
    return float(os.environ.get("RETRIEVAL_SEUIL_REFUS", "0.50"))


def get_seuil_eleve() -> float:
    """Score reranker top-1 au-delà duquel la confiance peut être « élevée ». PLACEHOLDER (cf. C4)."""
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
