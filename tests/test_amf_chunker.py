"""Tests du chunker doctrine AMF (Q/R) sur la fixture réelle DOC-2006-23 (régime CIF)."""
from __future__ import annotations

import re

import pytest

from conformite_engine.ingestion.chunkers.amf_chunker import AmfChunker, detecter_format


@pytest.fixture(scope="module")
def resultat(chemin_mini_corpus):
    contenu = (chemin_mini_corpus / "amf" / "DOC-2006-23.pdf").read_bytes()
    chunker = AmfChunker(
        doc_id="DOC-2006-23",
        url="https://www.amf-france.org/sites/institutionnel/files/private/2023-10/doc-2006-23_vf7.pdf",
        date_vigueur="2023-09-28",
    )
    return chunker.decouper(contenu)


def test_detection_format():
    assert detecter_format("Position - recommandation AMF - DOC-2006-23 - Questions-réponses") == "QR"
    assert detecter_format("Instruction AMF DOC-2014-01 modalités de ...") == "instruction"


def test_volume_et_unicite_ids(resultat):
    # ~41 paires Q/R détectées (questions souvent multi-lignes)
    assert 38 <= len(resultat.chunks) <= 45
    ids = [c.id for c in resultat.chunks]
    assert len(ids) == len(set(ids))  # ids uniques malgré le doublon de numérotation 4.4


def test_metadonnees_qr(resultat):
    for c in resultat.chunks:
        assert c.source == "Doctrine AMF"
        assert c.type == "QR"
        assert c.contraignant is False  # doctrine = soft law
        assert c.reference.startswith("AMF DOC-2006-23, Q. ")
        assert c.hierarchie.startswith("AMF DOC-2006-23 >")
        assert c.date_vigueur == "2023-09-28"


def test_question_1_1(resultat):
    q = next(c for c in resultat.chunks if c.reference == "AMF DOC-2006-23, Q. 1.1")
    assert q.texte.startswith("Le statut de CIF est-il optionnel ?")
    assert "Non. Toute personne" in q.texte  # la réponse est bien rattachée à la question
    assert q.parent_id == "amf-doc-2006-23-sec1"
    assert q.parent_texte_ref == "AMF DOC-2006-23, section 1"


def test_question_wrappee_sur_plusieurs_lignes(resultat):
    # 1.5 : la question s'étale sur 2 lignes, le "?" est sur la continuation
    q = next(c for c in resultat.chunks if c.reference == "AMF DOC-2006-23, Q. 1.5")
    assert "transfrontalière" in q.texte
    assert q.texte.split("?")[0].strip().endswith("transfrontalière") or "?" in q.texte


def test_parent_store_sections(resultat):
    assert "amf-doc-2006-23-sec1" in resultat.parents
    p = resultat.parents["amf-doc-2006-23-sec1"]
    assert p.reference == "AMF DOC-2006-23, section 1"
    assert p.source == "Doctrine AMF"
    assert len(p.texte) > 100


def test_prefixe_indexation(resultat):
    c = resultat.chunks[0]
    indexe = c.texte_a_indexer()
    assert indexe.startswith(c.hierarchie)
    assert c.reference in indexe
    assert c.texte in indexe


# --- branche position / recommandation (DOC-2013-10, fixture réelle) ---
@pytest.fixture(scope="module")
def resultat_pos(chemin_mini_corpus):
    contenu = (chemin_mini_corpus / "amf" / "DOC-2013-10.pdf").read_bytes()
    chunker = AmfChunker(
        doc_id="DOC-2013-10",
        url="https://www.amf-france.org/sites/institutionnel/files/private/2025-04/adoc-2013-10_fr5_modif-cdm-042025-122026.pdf",
        date_vigueur="2025-04-22",
    )
    return chunker.decouper(contenu)


def test_detection_format_position():
    assert detecter_format("Position - recommandation AMF - DOC-2013-10 – Incitations et ...") == "position"


def test_volume_positions(resultat_pos):
    # ~25 énoncés (22 positions + 3 recommandations) détectés sur DOC-2013-10
    assert 18 <= len(resultat_pos.chunks) <= 32
    types = {c.type for c in resultat_pos.chunks}
    assert types <= {"position", "recommandation"}
    assert "position" in types and "recommandation" in types  # le doc est hybride
    ids = [c.id for c in resultat_pos.chunks]
    assert len(ids) == len(set(ids))  # ids uniques


def test_metadonnees_position(resultat_pos):
    pat = re.compile(r"^AMF DOC-2013-10, (Position|Recommandation) \d+$")
    for c in resultat_pos.chunks:
        assert c.source == "Doctrine AMF"
        assert c.type in {"position", "recommandation"}
        assert c.contraignant is False  # doctrine = soft law
        assert pat.match(c.reference), c.reference
        assert c.hierarchie.startswith("AMF DOC-2013-10")
        assert c.date_vigueur == "2025-04-22"
        assert len(c.texte) > 30  # énoncé substantiel, pas un label vide


def test_numerotation_sequentielle_par_type(resultat_pos):
    refs = [c.reference for c in resultat_pos.chunks]
    assert "AMF DOC-2013-10, Position 1" in refs
    assert "AMF DOC-2013-10, Recommandation 1" in refs
    # numérotation Position contiguë à partir de 1
    nums = sorted(
        int(c.reference.rsplit(" ", 1)[1]) for c in resultat_pos.chunks if c.type == "position"
    )
    assert nums[0] == 1 and nums == list(range(1, len(nums) + 1))


def test_parent_section_resolu(resultat_pos):
    c = next(c for c in resultat_pos.chunks if c.parent_id)
    assert c.parent_id in resultat_pos.parents
    assert resultat_pos.parents[c.parent_id].source == "Doctrine AMF"


def test_cle_reference_absorbe_le_format_position(resultat_pos):
    # critère de done : le vérificateur de citations (commit 3) absorbe la réf position SANS modif
    from conformite_engine.verificateur import cle_reference

    assert cle_reference("AMF DOC-2013-10, Position 3") == "amf:doc-2013-10"  # grain document
    # toute réf produite par le chunker doit se résoudre à une clé non nulle
    for c in resultat_pos.chunks:
        assert cle_reference(c.reference) == "amf:doc-2013-10"
