"""Couche d'embedding — interface asymétrique documents / requête (règle EMB-2).

`embed_documents` : pour l'indexation ; reçoit le texte **préfixé** du contexte (hiérarchie +
référence), composé par l'indexer. `embed_query` : pour le retrieval ; reçoit la **question brute** —
jamais préfixée, sinon on déforme la requête.

Voyage-3-large par défaut (input_type `document` / `query` natif). OpenAI text-embedding-3-large en
fallback (pas d'input_type → même appel des deux côtés ; l'asymétrie reste portée par le préfixe à
l'indexation). Règle EMB-1 : même modèle pour indexer et requêter, sinon ré-index complet du corpus.
"""
from __future__ import annotations

import math
import os
import random
import time
from abc import ABC, abstractmethod

from ..config import (
    get_embedding_model,
    get_embedding_provider,
    get_openai_key,
    get_voyage_key,
)

_TAILLE_LOT = 128  # bornes de lot pour les appels d'embedding (max textes par requête Voyage)


class Embedder(ABC):
    @abstractmethod
    def embed_documents(self, textes: list[str]) -> list[list[float]]:
        """Embeddings des documents à indexer (texte déjà préfixé du contexte)."""

    @abstractmethod
    def embed_query(self, texte: str) -> list[float]:
        """Embedding d'une question brute (sans préfixe de contexte)."""


class VoyageEmbedder(Embedder):
    """Embedder Voyage avec sous-lots bornés en tokens + backoff sur rate limit.

    L'ingestion grandeur nature (~milliers de chunks) frôle forcément les quotas RPM/TPM ; le
    sous-lottage par budget de tokens et la reprise sur `RateLimitError` sont donc utiles au-delà du
    smoke. Réglages via env (défauts permissifs en prod, resserrables pour le palier gratuit) :
    - `VOYAGE_MAX_TOKENS_REQUETE` (défaut 120000) : plafond de tokens estimés par requête.
    - `VOYAGE_MIN_INTERVALLE_S` (défaut 0) : intervalle minimal entre requêtes (cadençage RPM).
    """

    def __init__(self, modele: str | None = None) -> None:
        import voyageai

        self._voyageai = voyageai
        self._client = voyageai.Client(api_key=get_voyage_key())
        self._modele = modele or "voyage-3-large"
        self._max_tokens = int(os.environ.get("VOYAGE_MAX_TOKENS_REQUETE", "120000"))
        self._min_intervalle = float(os.environ.get("VOYAGE_MIN_INTERVALLE_S", "0"))
        self._max_essais = 6
        self._dernier_appel = 0.0

    @staticmethod
    def _estimer_tokens(texte: str) -> int:
        # estimation prudente (français ≈ 3,5 car/token) — borne le lot sans appel réseau
        return max(1, math.ceil(len(texte) / 3.5))

    def _lots(self, textes: list[str]) -> list[list[str]]:
        """Découpe en sous-lots ≤ _TAILLE_LOT textes ET ≤ _max_tokens tokens estimés."""
        lots: list[list[str]] = []
        courant: list[str] = []
        tokens = 0
        for t in textes:
            tt = self._estimer_tokens(t)
            if courant and (len(courant) >= _TAILLE_LOT or tokens + tt > self._max_tokens):
                lots.append(courant)
                courant, tokens = [], 0
            courant.append(t)
            tokens += tt
        if courant:
            lots.append(courant)
        return lots

    def _appel(self, textes: list[str], input_type: str) -> list[list[float]]:
        for essai in range(self._max_essais):
            if self._min_intervalle:
                attente = self._min_intervalle - (time.monotonic() - self._dernier_appel)
                if attente > 0:
                    time.sleep(attente)
            try:
                self._dernier_appel = time.monotonic()
                res = self._client.embed(textes, model=self._modele, input_type=input_type)
                return res.embeddings
            except self._voyageai.error.RateLimitError:
                if essai == self._max_essais - 1:
                    raise
                # fenêtre de quota = 60 s : on attend le prochain créneau (+ jitter)
                time.sleep(min(65.0, 22.0 * (essai + 1)) + random.uniform(0, 3))
        raise RuntimeError("Voyage : échec après backoff (rate limit persistant).")

    def embed_documents(self, textes: list[str]) -> list[list[float]]:
        vecteurs: list[list[float]] = []
        for lot in self._lots(textes):
            vecteurs.extend(self._appel(lot, "document"))
        return vecteurs

    def embed_query(self, texte: str) -> list[float]:
        return self._appel([texte], "query")[0]


class OpenAIEmbedder(Embedder):
    def __init__(self, modele: str | None = None) -> None:
        from openai import OpenAI

        self._client = OpenAI(api_key=get_openai_key())
        self._modele = modele or "text-embedding-3-large"

    def embed_documents(self, textes: list[str]) -> list[list[float]]:
        vecteurs: list[list[float]] = []
        for i in range(0, len(textes), _TAILLE_LOT):
            lot = textes[i : i + _TAILLE_LOT]
            res = self._client.embeddings.create(model=self._modele, input=lot)
            vecteurs.extend(d.embedding for d in res.data)
        return vecteurs

    def embed_query(self, texte: str) -> list[float]:
        res = self._client.embeddings.create(model=self._modele, input=[texte])
        return res.data[0].embedding


def get_embedder() -> Embedder:
    """Construit l'embedder selon EMBEDDING_PROVIDER (voyage par défaut, openai en fallback)."""
    provider = get_embedding_provider()
    modele = get_embedding_model()
    if provider == "voyage":
        return VoyageEmbedder(modele)
    if provider == "openai":
        return OpenAIEmbedder(modele)
    raise ValueError(
        f"Provider d'embedding inconnu : {provider!r} (attendu 'voyage' ou 'openai')."
    )
