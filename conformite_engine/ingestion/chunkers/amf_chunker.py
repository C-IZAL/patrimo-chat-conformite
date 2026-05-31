"""Chunker de la doctrine AMF (PDF) — détection de format, source = plan de classement AMF.

Le chunker détecte le format du document et découpe en unités sémantiques (journal C4) :
  - Q/R (ex. DOC-2006-23, régime CIF) → 1 chunk par paire question-réponse ;
  - positions / recommandations → 1 chunk par énoncé numéroté ;       (à implémenter avec fixture)
  - instructions → comme les codes (paragraphe + parent).             (à implémenter avec fixture)

Point fragile connu : extraction PDF → structure (cf. risque cadrage). Le commit 1 implémente et
valide le chemin **Q/R** sur DOC-2006-23 ; les autres formats lèvent une erreur explicite tant
qu'aucune fixture ne permet de les valider.

`contraignant=False` pour la doctrine AMF : c'est une interprétation (soft law), pas la loi elle-même
(les codes et la DDA portent `contraignant=True`). Le champ informe le cadrage prudentiel de la réponse.
"""
from __future__ import annotations

import io
import re
from collections import Counter

import pdfplumber

from ...models import Chunk, ParentRef
from .base import Chunker, ResultatChunking, nettoyer

_SECTION = re.compile(r"^(\d+)\.\s+(\S.*)$")
_SOUS = re.compile(r"^(\d+(?:\.\d+)+)\.?\s+(\S.*)$")
_PREFIXE_NUM = re.compile(r"^\d+(?:\.\d+)*\.?\s+")

# --- branche position / recommandation (DOC-2013-10, -2013-13, -2010-05) ---
# énoncé normatif = un label sur sa propre ligne ; couvre les 3 conventions rencontrées :
# « Position » (DOC-2013-10), « Position: » / « Recommandation : » (DOC-2013-13), « Position » (DOC-2010-05).
_LABEL_ENONCE = re.compile(r"^(Position|Recommandation)\s*[:.]?\s*$")
# entête de section numérotée (1 / 1.1.2 / 4. Position) — sert au parent + à la hiérarchie
_SECTION_NUM = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(\S.*)$")


def _section_de(ligne: str) -> tuple[str, str] | None:
    """(numéro, titre) si la ligne est une entête de section, sinon None.

    Écarte les notes de bas de page (un numéro suivi d'une phrase finissant par « . ») qui, sinon,
    seraient prises pour des sections (« 38 Il est rappelé que… »).
    """
    m = _SECTION_NUM.match(ligne)
    if not m:
        return None
    num, titre = m.group(1), m.group(2).strip()
    if titre.endswith(".") and len(titre) > 40:
        return None
    return num, titre


def detecter_format(texte_debut: str) -> str:
    """Détermine le format d'un document de doctrine AMF à partir de ses premières lignes."""
    t = texte_debut.lower()
    if "questions-réponses" in t or "questions-reponses" in t or "questions - réponses" in t:
        return "QR"
    if "instruction" in t:
        return "instruction"
    if "position" in t or "recommandation" in t:
        return "position"
    return "inconnu"


class AmfChunker(Chunker):
    source = "Doctrine AMF"

    def __init__(self, *, doc_id: str, url: str, date_vigueur: str) -> None:
        self.doc_id = doc_id
        self.url = url
        self.date_vigueur = date_vigueur

    def decouper(self, contenu: bytes) -> ResultatChunking:
        couverture, lignes = self._extraire(contenu)
        # le format se lit sur la couverture (le titre « Questions-réponses » est retiré du corps)
        fmt = detecter_format(couverture + "\n" + "\n".join(lignes[:20]))
        if fmt == "QR":
            return self._decouper_qr(lignes)
        if fmt == "position":
            return self._decouper_positions(lignes)
        # « instruction » reste différée : aucun doc du périmètre fermé ne l'exige (cf. CLAUDE.md).
        raise NotImplementedError(
            f"Format AMF '{fmt}' non supporté (Q/R et position/recommandation seulement). "
            f"Document : {self.doc_id}."
        )

    # --- extraction PDF nettoyée ---
    @staticmethod
    def _extraire(pdf_bytes: bytes) -> tuple[str, list[str]]:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            pages = [p.extract_text() or "" for p in pdf.pages]
        couverture = pages[0] if pages else ""
        # corps = hors page de garde (0) et hors pages de table des matières (lignes à pointillés)
        corps = [t for i, t in enumerate(pages) if i != 0 and t.count("....") <= 3]
        # en-têtes/pieds de page = lignes qui se répètent sur la plupart des pages
        compteur: Counter[str] = Counter()
        for t in corps:
            pls = [l.strip() for l in t.split("\n") if l.strip()]
            for l in pls[:2] + pls[-2:]:
                compteur[l] += 1
        seuil = max(2, len(corps) // 2)
        repetees = {l for l, n in compteur.items() if n >= seuil}

        lignes: list[str] = []
        for t in corps:
            for brut in t.split("\n"):
                s = brut.strip()
                if not s or "...." in s or s in repetees:
                    continue
                if s.startswith("Document créé le") or re.fullmatch(r"\d+/\d+", s):
                    continue
                lignes.append(s)
        return couverture, lignes

    # --- découpe Q/R en blocs ---
    def _decouper_qr(self, lignes: list[str]) -> ResultatChunking:
        blocs: list[tuple[str, str, list[str]]] = []
        courant: list | None = None
        for s in lignes:
            sous = _SOUS.match(s)
            section = _SECTION.match(s) if not sous else None
            if sous:
                if courant:
                    blocs.append(tuple(courant))
                courant = ["sous", sous.group(1), [s]]
            elif section:
                if courant:
                    blocs.append(tuple(courant))
                courant = ["section", section.group(1), [s]]
            elif courant:
                courant[2].append(s)
        if courant:
            blocs.append(tuple(courant))

        chunks: list[Chunk] = []
        parents: dict[str, ParentRef] = {}
        ids_vus: dict[str, int] = {}
        section_courante: str | None = None
        section_titre = ""
        accum_section: dict[str, list[str]] = {}
        question_courante: dict | None = None

        def fermer_question() -> None:
            nonlocal question_courante
            if not question_courante:
                return
            q = question_courante
            base = f"amf-{self.doc_id.lower()}-q{q['num']}"
            ids_vus[base] = ids_vus.get(base, 0) + 1
            cid = base if ids_vus[base] == 1 else f"{base}-{ids_vus[base]}"
            texte = _PREFIXE_NUM.sub("", nettoyer(q["texte"]), count=1).strip()
            sec = q["section"]
            parent_id = f"amf-{self.doc_id.lower()}-sec{sec}" if sec else ""
            parent_ref = f"AMF {self.doc_id}, section {sec}" if sec else ""
            chunks.append(
                Chunk(
                    id=cid,
                    texte=texte,
                    source="Doctrine AMF",
                    reference=f"AMF {self.doc_id}, Q. {q['num']}",
                    type="QR",
                    parent_id=parent_id,
                    parent_texte_ref=parent_ref,
                    hierarchie=q["hierarchie"],
                    url=self.url,
                    contraignant=False,
                    date_vigueur=self.date_vigueur,
                )
            )
            if sec:
                accum_section.setdefault(sec, []).append(texte)
            question_courante = None

        for kind, num, blines in blocs:
            bt = "\n".join(blines)
            if kind == "section":
                fermer_question()
                section_courante = num
                section_titre = _PREFIXE_NUM.sub("", nettoyer(bt), count=1).strip()
                continue
            if "?" in bt:
                fermer_question()
                question_courante = {
                    "num": num,
                    "texte": bt,
                    "section": section_courante,
                    "hierarchie": f"AMF {self.doc_id} > {section_titre}"
                    if section_titre
                    else f"AMF {self.doc_id}",
                }
            elif question_courante:
                question_courante["texte"] += "\n" + bt
            # sous-titre non-question hors de toute question : ignoré (rare)
        fermer_question()

        # parent store : une entrée par section (titre + Q/R concaténées)
        for sec, textes in accum_section.items():
            parents[f"amf-{self.doc_id.lower()}-sec{sec}"] = ParentRef(
                parent_id=f"amf-{self.doc_id.lower()}-sec{sec}",
                reference=f"AMF {self.doc_id}, section {sec}",
                texte="\n\n".join(textes),
                url=self.url,
                source="Doctrine AMF",
            )

        return ResultatChunking(chunks=tuple(chunks), parents=parents)

    # --- découpe position / recommandation en énoncés ---
    def _decouper_positions(self, lignes: list[str]) -> ResultatChunking:
        """Un chunk par énoncé normatif (Position/Recommandation), numéroté par type.

        L'énoncé est repéré par son label en ligne seule ; son corps court jusqu'au prochain label ou
        à la prochaine section. Le texte explicatif (avant le 1er énoncé d'une section) n'est PAS un
        chunk : il alimente le parent (contexte fourni au LLM). Citation au grain énoncé :
        « AMF DOC-2013-10, Position 3 ». `contraignant=False` (soft law).
        """
        sections: dict[str, list[str]] = {}  # num → lignes (pour le texte parent)
        titres: dict[str, str] = {}
        ordre: list[str] = []
        section_num: str | None = None
        enonces: list[dict] = []
        courant: dict | None = None

        for ligne in (l.strip() for l in lignes):
            if not ligne:
                continue
            label = _LABEL_ENONCE.match(ligne)
            if label:
                if courant is not None:
                    enonces.append(courant)
                courant = {"type": label.group(1).lower(), "section": section_num, "lignes": []}
                if section_num:
                    sections[section_num].append(ligne)
                continue
            sec = _section_de(ligne)
            if sec:
                if courant is not None:
                    enonces.append(courant)
                    courant = None
                section_num, titre = sec
                if section_num not in sections:
                    sections[section_num] = []
                    titres[section_num] = titre
                    ordre.append(section_num)
                sections[section_num].append(ligne)
                continue
            if section_num:
                sections[section_num].append(ligne)
            if courant is not None:
                courant["lignes"].append(ligne)
        if courant is not None:
            enonces.append(courant)

        chunks: list[Chunk] = []
        compteur = {"position": 0, "recommandation": 0}
        for e in enonces:
            corps = nettoyer("\n".join(e["lignes"])).strip()
            if len(corps) < 30:  # label sans corps réel (artefact d'extraction) → ignoré
                continue
            typ = e["type"]
            compteur[typ] += 1
            n = compteur[typ]
            sec = e["section"]
            abr = "pos" if typ == "position" else "reco"
            label_aff = "Position" if typ == "position" else "Recommandation"
            titre_sec = titres.get(sec, "") if sec else ""
            chunks.append(
                Chunk(
                    id=f"amf-{self.doc_id.lower()}-{abr}{n}",
                    texte=corps,
                    source="Doctrine AMF",
                    reference=f"AMF {self.doc_id}, {label_aff} {n}",
                    type=typ,
                    parent_id=f"amf-{self.doc_id.lower()}-sec{sec}" if sec else "",
                    parent_texte_ref=f"AMF {self.doc_id}, section {sec}" if sec else "",
                    hierarchie=f"AMF {self.doc_id} > {titre_sec}" if titre_sec else f"AMF {self.doc_id}",
                    url=self.url,
                    contraignant=False,
                    date_vigueur=self.date_vigueur,
                )
            )

        # parent store : une entrée par section effectivement citée par un énoncé
        utilisees = {c.parent_id for c in chunks if c.parent_id}
        parents: dict[str, ParentRef] = {}
        for sec in ordre:
            pid = f"amf-{self.doc_id.lower()}-sec{sec}"
            if pid not in utilisees:
                continue
            texte = nettoyer("\n".join(sections[sec])).strip()
            parents[pid] = ParentRef(
                parent_id=pid,
                reference=f"AMF {self.doc_id}, section {sec}",
                texte=texte,
                url=self.url,
                source="Doctrine AMF",
            )
        return ResultatChunking(chunks=tuple(chunks), parents=parents)
