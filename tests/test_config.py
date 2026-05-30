"""Tests de la lecture d'environnement (embedding, PISTE, Anthropic)."""
from __future__ import annotations

import pytest

from conformite_engine import (
    CleApiManquante,
    get_anthropic_key,
    get_anthropic_model,
    get_embedding_model,
    get_embedding_provider,
    get_openai_key,
    get_piste_base_url,
    get_piste_client_id,
    get_piste_client_secret,
    get_piste_oauth_url,
    get_voyage_key,
)


def test_get_voyage_key_lit_env(monkeypatch):
    monkeypatch.setenv("VOYAGE_API_KEY", "pa-xxx")
    assert get_voyage_key() == "pa-xxx"


def test_get_voyage_key_manquante(monkeypatch):
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)
    with pytest.raises(CleApiManquante, match="VOYAGE_API_KEY"):
        get_voyage_key()


def test_get_openai_key_manquante(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(CleApiManquante, match="OPENAI_API_KEY"):
        get_openai_key()


def test_get_piste_client_id_et_secret(monkeypatch):
    monkeypatch.setenv("PISTE_CLIENT_ID", "id-xxx")
    monkeypatch.setenv("PISTE_CLIENT_SECRET", "secret-xxx")
    assert get_piste_client_id() == "id-xxx"
    assert get_piste_client_secret() == "secret-xxx"


def test_get_piste_secret_manquant(monkeypatch):
    monkeypatch.delenv("PISTE_CLIENT_SECRET", raising=False)
    with pytest.raises(CleApiManquante, match="PISTE_CLIENT_SECRET"):
        get_piste_client_secret()


def test_embedding_provider_defaut(monkeypatch):
    monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)
    assert get_embedding_provider() == "voyage"


def test_embedding_provider_normalise(monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", "  OpenAI ")
    assert get_embedding_provider() == "openai"


def test_embedding_model_defaut_voyage(monkeypatch):
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)
    assert get_embedding_model() == "voyage-3-large"


def test_embedding_model_defaut_openai(monkeypatch):
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
    assert get_embedding_model() == "text-embedding-3-large"


def test_embedding_model_explicite(monkeypatch):
    monkeypatch.setenv("EMBEDDING_MODEL", "voyage-law-2")
    assert get_embedding_model() == "voyage-law-2"


def test_piste_urls_defaut(monkeypatch):
    monkeypatch.delenv("PISTE_BASE_URL", raising=False)
    monkeypatch.delenv("PISTE_OAUTH_URL", raising=False)
    assert get_piste_base_url() == "https://api.piste.gouv.fr"
    assert "oauth" in get_piste_oauth_url()


def test_piste_base_url_override(monkeypatch):
    monkeypatch.setenv("PISTE_BASE_URL", "https://sandbox.api.piste.gouv.fr")
    assert get_piste_base_url() == "https://sandbox.api.piste.gouv.fr"


def test_anthropic_model_defaut(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    assert get_anthropic_model() == "claude-sonnet-4-6"


def test_anthropic_key_manquante(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(CleApiManquante, match="ANTHROPIC_API_KEY"):
        get_anthropic_key()
