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
    "CGI": "Code général des impôts",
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

# marqueur de paragraphe romain en tête de § : « I. - », « II.- », « III bis.- », « IV.- ».
# Le « .- » est très distinctif → pas de faux positif avec un renvoi (« au II »).
_MARQUEUR = re.compile(
    r"(?:(?<=\s)|^)([IVXLC]+)(\s+(?:bis|ter|quater))?\s*\.\s*[-–]\s*"
)
# marqueurs structurels de 1er niveau, en TÊTE DE CLAUSE (début, ou après . ; :) et suivis de
# contenu — sinon on attrape les renvois inline (« au 2° », « mentionnées aux a et c »).
_DEGRE = re.compile(r"(?:(?<=[.;:]\s)|^)(\d+)°(?:\s+(?:bis|ter|quater))?\s+(?=[A-ZÉÈÀ0-9«\"])")
_LETTRE = re.compile(r"(?:(?<=[.;:]\s)|^)([a-z])[.)]\s+(?=[A-ZÉÈÀ0-9«\"])")
# au-delà de ce seuil, un article sans § romain est redécoupé sur ses marqueurs structurels de
# 1er niveau (garde-fou « découper à l'alinéa » du journal C4) ; en deçà il reste d'un seul tenant.
_SEUIL_LONG = 2500

# § / alinéa vidé de sa substance (abrogé, périmé, transféré…) → jamais indexé ni cité (CHUNK-3)
_STUB = re.compile(
    r"^\(\s*(?:abrog|périm|perim|disjoint|transfér|transfer|supprim|sans objet)", re.I
)
_URL = "https://www.legifrance.gouv.fr/codes/article_lc/{}"

# label romain (pour le rendu de référence : « § II » côté CGI)
_EST_ROMAIN = re.compile(r"[IVXLC]+(?: (?:bis|ter|quater))?$")
_ROMAINS = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_RANG_SUFFIXE = {"": 0, "bis": 1, "ter": 2, "quater": 3}


def _romain_vers_int(s: str) -> int:
    total = prev = 0
    for ch in reversed(s.upper()):
        v = _ROMAINS.get(ch, 0)
        total += -v if v < prev else v
        prev = max(prev, v)
    return total


def _est_stub(texte: str) -> bool:
    t = texte.strip()
    return not t or bool(_STUB.match(t))


def _sequence(marqueurs: list[tuple[int, int, int, str]], premier: int) -> list[tuple[int, int, str]]:
    """Conserve le plus long préfixe croissant contigu (1,2,3… ou a,b,c…) depuis `premier`.

    `marqueurs` = (start, end, valeur, label) en ordre du document. On accepte un marqueur quand sa
    valeur est la suivante attendue ; les autres (renvois, sous-énumérations qui réamorcent) sont
    ignorés. Élimine les faux niveaux : une 2ᵉ série « 1°,2° » ne prolonge pas la première.
    """
    seq: list[tuple[int, int, str]] = []
    attendu = premier
    for start, end, valeur, label in marqueurs:
        if valeur == attendu:
            seq.append((start, end, label))
            attendu += 1
    return seq


def _sequence_romaine(
    marqueurs: list[tuple[int, int, int, int, str]],
) -> list[tuple[int, int, str]]:
    """Préfixe romain valide : I, II, III… (avec sous-pas bis/ter au même rang). Ignore les marqueurs
    hors séquence — typiquement un sous-point lettré « C.- »/« L.- »/« D.- » capté à tort comme
    romain (C=100, L=50, D=500) au milieu de paragraphes I..X."""
    seq: list[tuple[int, int, str]] = []
    base, rang = 0, -1
    for start, end, valeur, rang_suf, label in marqueurs:
        if valeur == base and rang_suf > rang:  # bis/ter du paragraphe courant
            seq.append((start, end, label))
            rang = rang_suf
        elif valeur == base + 1:  # paragraphe suivant
            seq.append((start, end, label))
            base, rang = valeur, rang_suf
    return seq


def _famille_alineas(texte: str) -> list[tuple[int, int, str]]:
    """Meilleure famille de marqueurs structurels de 1er niveau (degrés ou lettres), ou []."""
    degres = [
        (m.start(), m.end(), int(m.group(1)), f"{m.group(1)}°")
        for m in _DEGRE.finditer(texte)
    ]
    lettres = [
        (m.start(), m.end(), ord(m.group(1)), m.group(1)) for m in _LETTRE.finditer(texte)
    ]
    meilleure = max(
        (_sequence(degres, 1), _sequence(lettres, ord("a"))), key=len, default=[]
    )
    return meilleure if len(meilleure) >= 2 else []


def _formater_num(num: str) -> str:
    """« L533-12 » → « L. 533-12 » ; « R321-1 » → « R. 321-1 »."""
    m = re.match(r"^([A-Z]+)\.?\s*(.+)$", num.strip())
    return f"{m.group(1)}. {m.group(2)}" if m else num.strip()


def _date_iso(ms) -> str:
    if not ms:
        return ""
    return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).date().isoformat()


def _subdiviser(texte: str) -> list[tuple[str | None, str]]:
    """Découpe un article en (label, corps) sur UNE seule couche de subdivision.

    Priorité aux paragraphes romains (« I.- », codes CMF/assurances + CGI type 990 I). À défaut, et
    seulement pour un article long, on découpe sur ses marqueurs structurels de 1er niveau (1°/2° ou
    a/b/c). `label=None` = chapeau (texte en tête, avant le 1er marqueur). [] = article d'un seul
    tenant. Règle principielle, non spécifique au CGI.
    """
    romains = [
        (
            m.start(),
            m.end(),
            _romain_vers_int(m.group(1)),
            _RANG_SUFFIXE.get((m.group(2) or "").strip(), 0),
            re.sub(r"\s+", " ", (m.group(1) + (m.group(2) or ""))).strip(),
        )
        for m in _MARQUEUR.finditer(texte)
    ]
    rom = _sequence_romaine(romains)
    if len(rom) >= 2:
        marqs = rom
    elif len(texte) > _SEUIL_LONG:
        marqs = _famille_alineas(texte)
        if not marqs:
            return []
    else:
        return []
    return _segments(texte, marqs)


def _segments(texte: str, marqs: list[tuple[int, int, str]]) -> list[tuple[str | None, str]]:
    segments: list[tuple[str | None, str]] = []
    chapeau = texte[: marqs[0][0]].strip()
    if chapeau and not _est_stub(chapeau):
        segments.append((None, chapeau))
    for i, (_start, end, label) in enumerate(marqs):
        fin = marqs[i + 1][0] if i + 1 < len(marqs) else len(texte)
        corps = texte[end:fin].strip()
        if corps and not _est_stub(corps):  # saute les alinéas abrogés/périmés (CHUNK-3)
            segments.append((label, corps))
    return segments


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
        if _est_stub(texte_article):
            return ResultatChunking(chunks=(), parents={})

        art_id = art["id"]
        url = _URL.format(art_id)
        num_fmt = _formater_num(art.get("num", ""))
        ref_article = self._ref(num_fmt)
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

        segments = _subdiviser(texte_article)
        if segments:
            chunks = tuple(
                _chunk(art_id, corps, ref_article, "article")
                if label is None  # chapeau (texte en tête avant le 1er marqueur)
                else _chunk(
                    f"{art_id}__{label.replace(' ', '-')}",
                    corps,
                    self._ref(num_fmt, label),
                    "paragraphe",
                )
                for label, corps in segments
            )
        else:
            chunks = (_chunk(art_id, texte_article, ref_article, "article"),)
        return ResultatChunking(chunks=chunks, parents={art_id: parent})

    def _ref(self, num_fmt: str, label: str | None = None) -> str:
        """Référence citable, au format propre à chaque code.

        - CGI (numérotation sans préfixe L/R/D) : « CGI, art. 990 I » ; paragraphe romain
          « CGI, art. 990 I, § II » (le « § » lève l'ambiguïté avec le suffixe romain du numéro
          d'article) ; alinéa structurel « CGI, art. 787 B, a » / « CGI, art. 990 I, 1° ».
        - Codes préfixés (CMF, Code des assurances) : « L. 533-12 CMF » / « L. 533-12, II CMF ».
        """
        if self.source == "CGI":
            base = f"CGI, art. {num_fmt}"
            if not label:
                return base
            sep = ", § " if _EST_ROMAIN.fullmatch(label) else ", "
            return f"{base}{sep}{label}"
        return f"{num_fmt}, {label} {self.source}" if label else f"{num_fmt} {self.source}"

    def _hierarchie(self, art) -> str:
        chemin = html.unescape(art.get("fullSectionsTitre") or "").strip()
        return f"{self._libelle} > {chemin}" if chemin else self._libelle

