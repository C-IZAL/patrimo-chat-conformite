"""Périmètre AMF borné — registre fermé, en dur, versionné.

Le **bornage est le livrable** : la doctrine AMF n'a pas d'API, on n'« élargit » pas indéfiniment. Ce
module fige la liste close des documents de doctrine retenus, chacun avec sa version épinglée. Toute
évolution = modification explicite ici (= événement de maintenance), pas une dérive silencieuse.

Acquisition : l'URL sert à *acquérir* le PDF (téléchargé une fois dans `data/raw/amf/`, gitignored,
cache = source de vérité locale) ; un PDF représentatif par format est committé en fixture dans
`data/mini_corpus/amf/` pour la TDD offline. La résolution de chemin privilégie la fixture, puis le
cache, puis le téléchargement.

Périmètre arrêté (cf. journal C4) — 4 documents substantiels :
  - DOC-2006-23 — régime CIF — Q/R ;
  - DOC-2013-10 — incitations/rétrocessions (MIF2) — position/recommandation ;
  - DOC-2013-13 — rédaction des documents commerciaux — position/recommandation ;
  - DOC-2010-05 — commercialisation des instruments complexes — position.
Exclus après vérification à la source (le PDF lui-même) :
  - DOC-2013-02 & DOC-2017-08 : « ne sera plus applicable après le 11 octobre 2022 » → hors-vigueur
    (citer une doctrine retirée = faute, esprit CHUNK-3) ;
  - DOC-2022-03 (caractère approprié) & DOC-2018-04 (gouvernance produits) : notices minces renvoyant
    aux orientations ESMA, sans énoncé numéroté substantiel — couverture assurée au niveau code
    (L.533-13, L.533-24/-24-1). Les orientations ESMA = décision de périmètre source FUTURE.

Maintenance (à porter au runbook, cf. data/corpus_manifest.json) :
  - DOC-2013-10 : une version fr6 est applicable au 01/01/2027 → ré-ingérer à cette date (analogue
    loi de finances pour le CGI) ;
  - DOC-2013-13 : l'URL « Version consultée » du site AMF renvoie un 404 ; on épingle la version
    datée la plus récente (sans bannière de retrait). À re-vérifier si l'AMF rétablit le lien.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from .chunkers.amf_chunker import AmfChunker, detecter_format

_RACINE = Path(__file__).resolve().parents[2]
_FIXTURES = _RACINE / "data" / "mini_corpus" / "amf"
_CACHE = _RACINE / "data" / "raw" / "amf"


@dataclass(frozen=True)
class DocAMF:
    doc_id: str
    titre: str
    format: str  # "QR" | "position"
    url: str
    date_vigueur: str


PERIMETRE_AMF: tuple[DocAMF, ...] = (
    DocAMF(
        "DOC-2006-23",
        "Régime applicable aux conseillers en investissements financiers (questions-réponses)",
        "QR",
        "https://www.amf-france.org/sites/institutionnel/files/private/2023-10/doc-2006-23_vf7.pdf",
        "2023-09-28",
    ),
    DocAMF(
        "DOC-2013-10",
        "Incitations et rémunérations reçues dans le cadre de la distribution (rétrocessions, MIF2)",
        "position",
        "https://www.amf-france.org/sites/institutionnel/files/private/2025-04/adoc-2013-10_fr5_modif-cdm-042025-122026.pdf",
        "2025-04-22",
    ),
    DocAMF(
        "DOC-2013-13",
        "Guide pour la rédaction des documents commerciaux (titres de créance structurés)",
        "position",
        "https://www.amf-france.org/sites/institutionnel/files/private/2020-11/20170112-guide-pour-la-redaction-des-documents-commerciaux-dans-le-cadre-de-la-commercialisation-des-titres-de-creance-structures.pdf",
        "2017-01-12",
    ),
    DocAMF(
        "DOC-2010-05",
        "Commercialisation des instruments financiers complexes",
        "position",
        "https://www.amf-france.org/sites/institutionnel/files/private/2025-12/doc-2010-05_decembre-2025_0.pdf",
        "2025-12-08",
    ),
)


def chemin_pdf(doc: DocAMF) -> Path | None:
    """Fixture committée (prioritaire) > cache raw/ > None (à acquérir)."""
    for base in (_FIXTURES, _CACHE):
        p = base / f"{doc.doc_id}.pdf"
        if p.exists():
            return p
    return None


def acquerir(doc: DocAMF, *, force: bool = False) -> Path:
    """Télécharge le PDF dans le cache si absent (l'URL sert à acquérir, le cache fait foi)."""
    existant = chemin_pdf(doc)
    if existant is not None and not force:
        return existant
    import httpx

    _CACHE.mkdir(parents=True, exist_ok=True)
    cible = _CACHE / f"{doc.doc_id}.pdf"
    reponse = httpx.get(doc.url, follow_redirects=True, timeout=60.0)
    reponse.raise_for_status()
    cible.write_bytes(reponse.content)
    return cible


def chunker_doc(doc: DocAMF):
    """Chunke un document du périmètre ; vérifie que le format détecté == format épinglé (garde-fou)."""
    chemin = chemin_pdf(doc) or acquerir(doc)
    octets = chemin.read_bytes()
    couverture, lignes = AmfChunker._extraire(octets)
    detecte = detecter_format(couverture + "\n" + "\n".join(lignes[:20]))
    if detecte != doc.format:
        raise ValueError(
            f"{doc.doc_id} : format détecté '{detecte}' ≠ format épinglé '{doc.format}' "
            "(republication AMF ? vérifier le périmètre)."
        )
    return AmfChunker(doc_id=doc.doc_id, url=doc.url, date_vigueur=doc.date_vigueur).decouper(octets)


def chunks_amf(perimetre: tuple[DocAMF, ...] = PERIMETRE_AMF):
    """Chunke tout le périmètre fermé. Renvoie (chunks, parents)."""
    chunks: list = []
    parents: dict = {}
    for doc in perimetre:
        res = chunker_doc(doc)
        chunks += list(res.chunks)
        parents.update(res.parents)
        print(f"  AMF  {doc.doc_id:12} [{doc.format:8}] → {len(res.chunks):3d} chunks")
    return tuple(chunks), parents


def indexer_amf() -> int:
    """Embedde + indexe le périmètre AMF dans le store Chroma existant. Renvoie le total indexé."""
    from .embedder import get_embedder
    from .indexer import Indexer

    chunks, parents = chunks_amf()
    print(f"Total AMF : {len(chunks)} chunks, {len(parents)} parents.")
    idx = Indexer(get_embedder(), chroma_dir=_RACINE / "chroma")
    idx.indexer(chunks, parents)
    print(f"Store Chroma : {idx.compter()} chunks au total.")
    return idx.compter()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingestion bornée de la doctrine AMF (périmètre fermé).")
    parser.add_argument("--fetch", action="store_true", help="télécharge les PDF manquants dans le cache")
    parser.add_argument("--index", action="store_true", help="embedde + indexe dans Chroma")
    args = parser.parse_args()

    if args.fetch:
        for doc in PERIMETRE_AMF:
            p = acquerir(doc)
            print(f"  {doc.doc_id:12} → {p.relative_to(_RACINE)} ({p.stat().st_size} o)")
    if args.index:
        indexer_amf()
    if not (args.fetch or args.index):  # dry-run : énumération + décompte par doc
        chunks, parents = chunks_amf()
        print(f"Périmètre AMF fermé : {len(PERIMETRE_AMF)} docs → {len(chunks)} chunks, {len(parents)} parents.")


if __name__ == "__main__":
    main()
