"""Tests offline du registre AMF borné — le périmètre fermé est le livrable, on le verrouille ici.

Les assertions de structure ne touchent pas le réseau. Le câblage `chunker_doc` n'est exercé que sur
les documents dont le PDF est committé en fixture (DOC-2006-23 = Q/R, DOC-2013-10 = position).
"""
from __future__ import annotations

import pytest

from conformite_engine.ingestion.amf_registry import (
    PERIMETRE_AMF,
    chemin_pdf,
    chunker_doc,
)

_ATTENDUS = {"DOC-2006-23", "DOC-2013-10", "DOC-2013-13", "DOC-2010-05"}
_EXCLUS = {"DOC-2013-02", "DOC-2017-08", "DOC-2022-03", "DOC-2018-04"}


def test_perimetre_ferme_4_docs():
    ids = [d.doc_id for d in PERIMETRE_AMF]
    assert set(ids) == _ATTENDUS
    assert len(ids) == len(set(ids)) == 4  # fermé, sans doublon


def test_formats_et_versions_epingles():
    for d in PERIMETRE_AMF:
        assert d.format in {"QR", "position"}  # "instruction" reste différée
        assert d.url.startswith("https://www.amf-france.org/")  # version épinglée par l'URL
        assert d.date_vigueur and d.titre


def test_docs_retires_ou_minces_exclus():
    # hors-vigueur (11/10/2022) ou notices minces ESMA → jamais dans le périmètre
    ids = {d.doc_id for d in PERIMETRE_AMF}
    assert ids.isdisjoint(_EXCLUS)


@pytest.mark.parametrize("doc_id,type_attendu", [("DOC-2006-23", "QR"), ("DOC-2013-10", "position")])
def test_chunker_doc_sur_fixture(doc_id, type_attendu):
    doc = next(d for d in PERIMETRE_AMF if d.doc_id == doc_id)
    if chemin_pdf(doc) is None:
        pytest.skip(f"{doc_id} non committé en fixture")
    res = chunker_doc(doc)  # inclut le garde-fou format détecté == format épinglé
    assert res.chunks
    if type_attendu == "QR":
        assert all(c.type == "QR" for c in res.chunks)
    else:
        assert {c.type for c in res.chunks} <= {"position", "recommandation"}
