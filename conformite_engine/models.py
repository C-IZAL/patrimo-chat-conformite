"""Modèles de données du moteur RAG (dataclasses immuables).

Le `Chunk` est l'unité de recherche ET de citation. Son schéma de métadonnées est commun aux 3
sources (codes, doctrine AMF, DDA) — cf. journal C4 §Spec de chunking. Principe : unité fine autonome
(retrieval) + lien parent (contexte fourni au LLM) + citation au grain fin.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Source = Literal["CMF", "Code assurances", "CGI", "Doctrine AMF", "DDA"]
TypeChunk = Literal[
    "paragraphe", "article", "QR", "position", "recommandation", "instruction"
]


@dataclass(frozen=True)
class ParentRef:
    """Article / section parent d'un ou plusieurs chunks.

    Le texte parent complet est fourni au LLM à la génération (contexte intact), tandis que le chunk
    enfant matché donne la citation précise. Persisté dans le parent store (`chroma/parents.json`),
    pas indexé dans Chroma (ne doit pas polluer le retrieval).
    """

    parent_id: str
    reference: str
    texte: str
    url: str
    source: Source


@dataclass(frozen=True)
class Chunk:
    """Unité fine autonome reliée à son parent, avec citation au grain fin.

    Champs critiques (cf. META-1) : `reference` (carte source F2 + vérificateur de citations couche 3),
    `parent_id` / `parent_texte_ref` (parent-child), `source` (tranche la redondance DDA / Code des
    assurances). Pour un chunk de niveau article sans parent, `parent_id` et `parent_texte_ref` sont
    des chaînes vides.
    """

    id: str
    texte: str
    source: Source
    reference: str
    type: TypeChunk
    parent_id: str
    parent_texte_ref: str
    hierarchie: str
    url: str
    contraignant: bool
    date_vigueur: str

    def to_chroma_metadata(self) -> dict[str, str | bool]:
        """Métadonnées Chroma — types primitifs uniquement.

        `texte` (document Chroma) et `id` (identifiant Chroma) sont passés séparément, pas ici.
        """
        return {
            "source": self.source,
            "reference": self.reference,
            "type": self.type,
            "parent_id": self.parent_id,
            "parent_texte_ref": self.parent_texte_ref,
            "hierarchie": self.hierarchie,
            "url": self.url,
            "contraignant": self.contraignant,
            "date_vigueur": self.date_vigueur,
        }

    def texte_a_indexer(self) -> str:
        """Texte préfixé du contexte, pour l'EMBEDDING À L'INDEXATION UNIQUEMENT (règle EMB-2).

        Le préfixe (hiérarchie + référence) ancre les paragraphes isolés dans leur contexte.
        NE JAMAIS appliquer à la question au retrieval — préfixer la requête la déformerait.
        """
        return f"{self.hierarchie} — {self.reference}\n{self.texte}"
