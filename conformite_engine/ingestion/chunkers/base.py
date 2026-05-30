"""Interface commune des chunkers + structures partagées.

Principe (journal C4) : unité fine autonome (retrieval) + lien parent (contexte fourni au LLM) +
citation au grain fin. Un chunker custom par source — leurs structures diffèrent — mais tous
produisent des `Chunk` au schéma commun (cf. META-1) et un parent store résolvable par `parent_id`.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...models import Source

# tout blanc horizontal (espace, tab, insécable U+00A0, insécable étroit U+202F) sauf le saut de ligne
_ESPACES = re.compile(r"[^\S\n]+")
_SAUTS = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class ResultatChunking:
    """Sortie d'un chunker : les chunks (à indexer) + le parent store (lookup par `parent_id`)."""

    chunks: tuple
    parents: dict


def nettoyer(texte: str) -> str:
    """Normalise les espaces (insécables compris) sans écraser les sauts de paragraphe."""
    if not texte:
        return ""
    texte = texte.replace("\r", "")
    lignes = [_ESPACES.sub(" ", ligne).strip() for ligne in texte.split("\n")]
    texte = "\n".join(lignes)
    return _SAUTS.sub("\n\n", texte).strip()


class Chunker(ABC):
    """Contrat commun. `source` identifie la provenance, renseignée dans chaque chunk produit."""

    source: Source

    @abstractmethod
    def decouper(self, contenu) -> ResultatChunking:
        """Découpe un document brut en chunks + parents.

        Le type de `contenu` dépend de la source (bytes HTML pour la DDA, bytes PDF pour l'AMF,
        dict JSON pour les codes via PISTE).
        """
        raise NotImplementedError
