"""Chunker de la directive distribution d'assurance (DDA — directive (UE) 2016/97), source EUR-Lex.

Unité = article + paragraphe (§) parent-child, même logique que les codes. Les **considérants sont
EXCLUS** au MVP (non contraignants → risque de citation comme règle, règle CHUNK-3) : on ne
sélectionne que les subdivisions d'article (`id="art_*"`), jamais les récitals (`rct_*`).

Redondance directive / transposition : la DDA est une source d'appoint ; le Code des assurances reste
prioritaire pour la citation (DDA-1). Le champ `source="DDA"` permet de trancher au retrieval.
"""
from __future__ import annotations

import re

from lxml import html

from ...models import Chunk, ParentRef
from .base import Chunker, ResultatChunking, nettoyer

_CELEX = "32016L0097"
_URL = f"https://eur-lex.europa.eu/legal-content/FR/TXT/HTML/?uri=CELEX:{_CELEX}"
_DATE_VIGUEUR = "2018-10-01"  # date d'application de la DDA
_ID_PARAGRAPHE = re.compile(r"^\d{3}\.\d{3}$")
_PREFIXE_NUM = re.compile(r"^\s*\d+\.\s*")


class DdaChunker(Chunker):
    source = "DDA"

    def decouper(self, contenu: bytes) -> ResultatChunking:
        doc = html.fromstring(contenu)
        articles = doc.xpath(
            '//div[contains(@class, "eli-subdivision") and starts-with(@id, "art_")]'
        )
        chunks: list[Chunk] = []
        parents: dict[str, ParentRef] = {}

        for art in articles:
            num = self._numero(art)
            if num is None:
                continue
            titre = self._titre(art)
            hierarchie = f"Directive (UE) 2016/97 > Art. {num}"
            if titre:
                hierarchie += f" — {titre}"
            url = f"{_URL}#art_{num}"
            parent_id = f"dda-art{num}"
            parent_ref = f"Directive (UE) 2016/97, art. {num}"

            paragraphes = [
                d for d in art.xpath('.//div[@id]')
                if _ID_PARAGRAPHE.fullmatch(d.get("id") or "")
            ]

            if paragraphes:
                for d in paragraphes:
                    num_para = str(int((d.get("id") or "0.0").split(".")[1]))
                    texte = _PREFIXE_NUM.sub("", nettoyer(d.text_content()), count=1).strip()
                    if not texte:
                        continue
                    chunks.append(
                        Chunk(
                            id=f"dda-art{num}-{num_para}",
                            texte=texte,
                            source="DDA",
                            reference=f"Directive (UE) 2016/97, art. {num}, §{num_para}",
                            type="paragraphe",
                            parent_id=parent_id,
                            parent_texte_ref=parent_ref,
                            hierarchie=hierarchie,
                            url=url,
                            contraignant=True,
                            date_vigueur=_DATE_VIGUEUR,
                        )
                    )
                parents[parent_id] = ParentRef(
                    parent_id=parent_id,
                    reference=parent_ref,
                    texte=nettoyer(art.text_content()),
                    url=url,
                    source="DDA",
                )
            else:
                texte = self._texte_article_court(art, titre)
                if not texte:
                    continue
                chunks.append(
                    Chunk(
                        id=parent_id,
                        texte=texte,
                        source="DDA",
                        reference=parent_ref,
                        type="article",
                        parent_id="",
                        parent_texte_ref="",
                        hierarchie=hierarchie,
                        url=url,
                        contraignant=True,
                        date_vigueur=_DATE_VIGUEUR,
                    )
                )

        return ResultatChunking(chunks=tuple(chunks), parents=parents)

    @staticmethod
    def _numero(art) -> str | None:
        titre = art.xpath('.//*[contains(@class, "oj-ti-art")]')
        if not titre:
            return None
        s = nettoyer(titre[0].text_content()).replace("Article", "").strip().lower()
        if s.startswith("premier"):
            return "1"
        m = re.match(r"(\d+)", s)
        return m.group(1) if m else None

    @staticmethod
    def _titre(art) -> str:
        t = art.xpath('.//*[contains(@class, "eli-title")]')
        return nettoyer(t[0].text_content()) if t else ""

    @staticmethod
    def _texte_article_court(art, titre: str) -> str:
        lignes = [l for l in nettoyer(art.text_content()).split("\n") if l.strip()]
        garde = []
        for i, ligne in enumerate(lignes):
            if i == 0 and ligne.lower().startswith("article"):
                continue
            if titre and ligne.strip() == titre.strip():
                continue
            garde.append(ligne)
        return "\n".join(garde).strip()
