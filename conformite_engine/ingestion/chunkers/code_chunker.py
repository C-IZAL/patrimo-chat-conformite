"""Chunker des codes (CMF + Code des assurances) à partir d'une réponse getArticle (PISTE).

Stratégie (journal C4 §chunking) : article multi-§ (paragraphes romains I/II/III…) → 1 chunk par §
relié à l'article parent ; article sans marqueur → 1 chunk de niveau article. La hiérarchie
(Livre>Titre>Chapitre…) provient de `fullSectionsTitre` porté par l'article. Abrogés / hors-vigueur
exclus (CHUNK-3). `contraignant=True` (droit dur). La citation est prioritaire pour le Code des
assurances face à la DDA (DDA-1) — tranché par le champ `source`.

L'identité du code (`source`) vient du contexte d'appel (le loader sait dans quel code il cherche),
jamais de l'article lui-même (`cidTexte`/`idTexte` absents en réponse getArticle).
"""
from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from ...models import Chunk, ParentRef, Source
from .base import Chunker, ResultatChunking, nettoyer

# libellé plein du code (facette NOM_CODE) par source — pour la hiérarchie d'embedding
_LIBELLE: dict[str, str] = {
    "CMF": "Code monétaire et financier",
    "Code assurances": "Code des assurances",
}

# états Légifrance « morts » → jamais indexés (CHUNK-3 : citer un abrogé = faute de conformité)
_ETATS_EXCLUS = {
    "ABROGE",
    "ABROGE_DIFF",
    "PERIME",
    "ANNULE",
    "DISJOINT",
    "MODIFIE_MORT_NE",
    "SUBSTITUE",
}

# marqueur de paragraphe romain en tête de § : « I. - », « II.- », « III bis.- », « IV.- »
_MARQUEUR = re.compile(
    r"(?:(?<=\s)|^)([IVXLC]+)(\s+(?:bis|ter|quater))?\s*\.\s*[-–]\s*"
)
_URL = "https://www.legifrance.gouv.fr/codes/article_lc/{}"


def _formater_num(num: str) -> str:
    """« L533-12 » → « L. 533-12 » ; « R321-1 » → « R. 321-1 »."""
    m = re.match(r"^([A-Z]+)\.?\s*(.+)$", num.strip())
    return f"{m.group(1)}. {m.group(2)}" if m else num.strip()


def _date_iso(ms) -> str:
    if not ms:
        return ""
    return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).date().isoformat()


class CodeChunker(Chunker):
    def __init__(self, source: Source) -> None:
        if source not in _LIBELLE:
            raise ValueError(
                f"source code attendue parmi {sorted(_LIBELLE)}, reçu {source!r}"
            )
        self.source = source
        self._libelle = _LIBELLE[source]

    @classmethod
    def depuis_fichier(cls, chemin) -> ResultatChunking:
        """Charge une fixture enveloppée {source, code_libelle, article} et la découpe."""
        paquet = json.loads(Path(chemin).read_text("utf-8"))
        return cls(paquet["source"]).decouper(paquet["article"])

    def decouper(self, contenu) -> ResultatChunking:
        art = contenu
        if art.get("etat") in _ETATS_EXCLUS:
            return ResultatChunking(chunks=(), parents={})

        texte_article = nettoyer(art.get("texte", ""))
        if not texte_article:
            return ResultatChunking(chunks=(), parents={})

        art_id = art["id"]
        url = _URL.format(art_id)
        num_fmt = _formater_num(art.get("num", ""))
        ref_article = f"{num_fmt} {self.source}"
        hierarchie = self._hierarchie(art)
        date_vigueur = _date_iso(art.get("dateDebut"))

        parent = ParentRef(
            parent_id=art_id,
            reference=ref_article,
            texte=texte_article,
            url=url,
            source=self.source,
        )

        def _chunk(cid, texte, reference, type_):
            return Chunk(
                id=cid,
                texte=texte,
                source=self.source,
                reference=reference,
                type=type_,
                parent_id=art_id,
                parent_texte_ref=ref_article,
                hierarchie=hierarchie,
                url=url,
                contraignant=True,
                date_vigueur=date_vigueur,
            )

        paragraphes = self._paragraphes(texte_article)
        if paragraphes:
            chunks = tuple(
                _chunk(
                    f"{art_id}__{label.replace(' ', '-')}",
                    corps,
                    f"{num_fmt}, {label} {self.source}",
                    "paragraphe",
                )
                for label, corps in paragraphes
            )
        else:
            chunks = (_chunk(art_id, texte_article, ref_article, "article"),)
        return ResultatChunking(chunks=chunks, parents={art_id: parent})

    def _hierarchie(self, art) -> str:
        chemin = html.unescape(art.get("fullSectionsTitre") or "").strip()
        return f"{self._libelle} > {chemin}" if chemin else self._libelle

    @staticmethod
    def _paragraphes(texte: str) -> list[tuple[str, str]]:
        """Découpe en (label, corps) sur les marqueurs romains ; [] si < 2 marqueurs (article entier)."""
        marqueurs = list(_MARQUEUR.finditer(texte))
        if len(marqueurs) < 2:
            return []
        paras: list[tuple[str, str]] = []
        for i, m in enumerate(marqueurs):
            label = re.sub(r"\s+", " ", (m.group(1) + (m.group(2) or ""))).strip()
            fin = marqueurs[i + 1].start() if i + 1 < len(marqueurs) else len(texte)
            corps = texte[m.end() : fin].strip()
            if corps:
                paras.append((label, corps))
        return paras
