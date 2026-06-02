"""Point d'entrée d'indexation UNIFIÉ + garde-fou de complétude du corpus.

Raison d'être : empêcher qu'une source tombe en SILENCE du store (cas vécu — la DDA annoncée au
manifeste mais jamais indexée). Deux apports :

  1. `reindexer_tout` : (ré)indexe les sources demandées dans le store Chroma courant, de façon
     idempotente (upsert par id). `--all` enchaîne codes (CMF/Code assurances/CGI), doctrine AMF et
     DDA d'un seul appel → store reproductible.
  2. `verifier_corpus_complet` : compte les chunks **par `source` metadata** et les compare à un
     plancher attendu. Toute source manquante ou effondrée est signalée ; la CLI sort en code ≠ 0 →
     échec BRUYANT (utilisable en pré-commit / CI).

Les 5 valeurs de `source` recouvrent les 4 familles de corpus du produit (la « famille DDA » =
directive `DDA` + sa transposition `Code assurances`). On vérifie au grain metadata car c'est CE qui
peut chuter indépendamment.

Planchers = sous les comptes observés (catch d'un effondrement, pas d'une croissance légitime du
périmètre). Comptes observés au 2026-06-02 : CGI 110 · CMF 135 · Code assurances 39 · Doctrine AMF 83
· DDA 61.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import chromadb

_RACINE = Path(__file__).resolve().parents[2]
_CHROMA = _RACINE / "chroma"
_COLLECTION = "corpus"

# source metadata -> plancher de chunks (échec si en-dessous ou absente)
SOURCES_ATTENDUES: dict[str, int] = {
    "CGI": 90,
    "CMF": 110,
    "Code assurances": 30,
    "Doctrine AMF": 60,
    "DDA": 40,
}


def evaluer_completude(
    comptes: dict[str, int], attendu: dict[str, int] = SOURCES_ATTENDUES
) -> list[str]:
    """Compare les comptes par source au plancher attendu. Renvoie les problèmes (vide = OK).

    Pure et hors-ligne. Une source attendue absente ou sous son plancher = problème ; une source
    inattendue (p. ex. ESMA future) n'est PAS bloquante.
    """
    problemes: list[str] = []
    for source, plancher in attendu.items():
        n = comptes.get(source, 0)
        if n == 0:
            problemes.append(f"source ABSENTE du store : {source!r} (plancher {plancher})")
        elif n < plancher:
            problemes.append(f"source sous le plancher : {source!r} = {n} < {plancher}")
    return problemes


def compter_par_source(chroma_dir: str | Path | None = None) -> dict[str, int]:
    """Compte les chunks indexés par valeur de `source` metadata dans le store Chroma."""
    client = chromadb.PersistentClient(path=str(chroma_dir or _CHROMA))
    col = client.get_collection(_COLLECTION)
    metas = col.get(include=["metadatas"])["metadatas"]
    comptes: dict[str, int] = {}
    for m in metas:
        s = m.get("source", "")
        comptes[s] = comptes.get(s, 0) + 1
    return comptes


def verifier_corpus_complet(
    chroma_dir: str | Path | None = None,
) -> tuple[bool, dict[str, int], list[str]]:
    """(ok, comptes_par_source, problèmes). `ok` = toutes les sources attendues présentes ≥ plancher."""
    comptes = compter_par_source(chroma_dir)
    problemes = evaluer_completude(comptes)
    return (not problemes, comptes, problemes)


def reindexer_tout(
    sources: tuple[str, ...] = ("codes", "amf", "dda"),
    chroma_dir: str | Path | None = None,
) -> None:
    """(Ré)indexe les sources demandées dans le store courant (idempotent par upsert)."""
    chroma_dir = chroma_dir or _CHROMA
    if "codes" in sources:
        from .loader import indexer_perimetre
        from .sources import ClientPiste

        client = ClientPiste()
        try:
            _, n = indexer_perimetre(client, chroma_dir=str(chroma_dir))
            print(f"[codes]  {n} chunks (CMF / Code assurances / CGI)")
        finally:
            client.fermer()
    if "amf" in sources:
        from .amf_registry import indexer_amf

        indexer_amf()
    if "dda" in sources:
        from .dda_registry import indexer_dda

        indexer_dda()


def _rapport(comptes: dict[str, int], problemes: list[str]) -> None:
    print("\n=== Complétude du corpus (par source metadata) ===")
    for source, plancher in SOURCES_ATTENDUES.items():
        n = comptes.get(source, 0)
        etat = "✅" if n >= plancher else "❌"
        print(f"  {etat} {source:18} {n:4}  (plancher {plancher})")
    extra = set(comptes) - set(SOURCES_ATTENDUES)
    for s in sorted(extra):
        print(f"  ·  {s or '(vide)':18} {comptes[s]:4}  (hors liste attendue)")
    if problemes:
        print("\n⚠ PROBLÈMES :")
        for p in problemes:
            print("   -", p)
    else:
        print("\n✅ Les 5 sources sont présentes au-dessus de leur plancher.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Indexation unifiée + assertion de complétude du corpus."
    )
    parser.add_argument("--all", action="store_true", help="(ré)indexe les 4 familles puis vérifie")
    parser.add_argument("--codes", action="store_true", help="(ré)indexe CMF/Code assurances/CGI")
    parser.add_argument("--amf", action="store_true", help="(ré)indexe la doctrine AMF")
    parser.add_argument("--dda", action="store_true", help="(ré)indexe la DDA")
    args = parser.parse_args()

    demandes = []
    if args.all:
        demandes = ["codes", "amf", "dda"]
    else:
        if args.codes:
            demandes.append("codes")
        if args.amf:
            demandes.append("amf")
        if args.dda:
            demandes.append("dda")
    if demandes:
        reindexer_tout(tuple(demandes))

    ok, comptes, problemes = verifier_corpus_complet()
    _rapport(comptes, problemes)
    if not ok:
        sys.exit(1)  # échec bruyant


if __name__ == "__main__":
    main()
