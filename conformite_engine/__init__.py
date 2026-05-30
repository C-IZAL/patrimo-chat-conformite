"""Moteur RAG conformité — façade pure.

Ré-exporte les symboles publics du moteur. Le métier réglementaire (structure du corpus) vit dans les
chunkers ; la présentation/branding vit dans `tenants/<slug>.yaml`. Façade complétée au fil des commits.
"""
from .config import (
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
from .models import Chunk, ParentRef, Source, TypeChunk

__all__ = [
    "Chunk",
    "CleApiManquante",
    "ParentRef",
    "Source",
    "TypeChunk",
    "get_anthropic_key",
    "get_anthropic_model",
    "get_embedding_model",
    "get_embedding_provider",
    "get_openai_key",
    "get_piste_base_url",
    "get_piste_client_id",
    "get_piste_client_secret",
    "get_piste_oauth_url",
    "get_voyage_key",
]
