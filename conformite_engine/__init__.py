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
    get_rerank_model,
    get_seuil_eleve,
    get_seuil_refus,
    get_voyage_key,
)
from .generator import (
    ClientLLM,
    Generator,
    ReponseConforme,
    StatutReponse,
    get_generator,
)
from .mentions import composer_disclaimer, composer_fraicheur
from .models import Chunk, ParentRef, Source, TypeChunk
from .retrieval import Hit, ResultatRecherche, Retriever
from .verificateur import Anomalie, RapportVerif, VerificateurCitations, cle_reference

__all__ = [
    "Anomalie",
    "Chunk",
    "CleApiManquante",
    "ClientLLM",
    "Generator",
    "Hit",
    "ParentRef",
    "RapportVerif",
    "ReponseConforme",
    "ResultatRecherche",
    "Retriever",
    "Source",
    "StatutReponse",
    "TypeChunk",
    "VerificateurCitations",
    "cle_reference",
    "composer_disclaimer",
    "composer_fraicheur",
    "get_anthropic_key",
    "get_anthropic_model",
    "get_embedding_model",
    "get_embedding_provider",
    "get_generator",
    "get_openai_key",
    "get_piste_base_url",
    "get_piste_client_id",
    "get_piste_client_secret",
    "get_piste_oauth_url",
    "get_rerank_model",
    "get_seuil_eleve",
    "get_seuil_refus",
    "get_voyage_key",
]
