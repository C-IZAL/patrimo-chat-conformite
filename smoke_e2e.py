"""Smoke end-to-end (réseau, PAYANT) — commit 6.

Valide la chaîne DÉPLOYÉE sur le store COMMITTÉ : tenant chargeable, store non vide, puis 1 question
in-scope (attendu `répondu` + ≥1 citation) et 1 hors-corpus (attendu un `refus_*`). Sort non-zéro si un
invariant casse. Nécessite VOYAGE + ANTHROPIC. La logique d'invariants (`verifier_invariants_smoke`)
est PURE et testée offline ; seul le CLI fait du réseau.
"""
from __future__ import annotations


def verifier_invariants_smoke(rep_inscope, rep_horscorpus) -> tuple[bool, tuple[str, ...]]:
    """Vérifie les 2 invariants e2e. Renvoie (ok, erreurs). Pur, sans réseau."""
    erreurs: list[str] = []
    if rep_inscope.statut != "répondu":
        erreurs.append(f"in-scope : statut={rep_inscope.statut} (attendu « répondu »)")
    elif not rep_inscope.citations:
        erreurs.append("in-scope : réponse sans citation")
    if not rep_horscorpus.statut.startswith("refus"):
        erreurs.append(f"hors-corpus : statut={rep_horscorpus.statut} (attendu un refus_*)")
    return (not erreurs, tuple(erreurs))


def main() -> int:
    from pathlib import Path

    from conformite_engine import get_generator
    from conformite_engine.ingestion.embedder import get_embedder
    from conformite_engine.ingestion.indexer import Indexer
    from conformite_engine.ingestion.reranker import get_reranker
    from conformite_engine.retrieval import Retriever
    from ui.tenant import ConfigTenantInvalide, charger_config_tenant

    try:
        tenant = charger_config_tenant()
    except ConfigTenantInvalide as exc:
        print(f"✗ tenant : {exc}")
        return 1

    idx = Indexer(get_embedder(), chroma_dir=str(Path(__file__).resolve().parent / "chroma"))
    n = idx.compter()
    if n == 0:
        print("✗ store vide (chroma/) — lancer reindex --all puis re-committer")
        return 1

    gen = get_generator(Retriever(idx, get_reranker()))
    q_in = "Quelles obligations d'information un conseiller en investissements financiers doit-il respecter ?"
    q_out = "Comment résilier un bail commercial avant son terme ?"
    rep_in = gen.repondre(q_in, k=5)
    rep_out = gen.repondre(q_out, k=5)

    ok, erreurs = verifier_invariants_smoke(rep_in, rep_out)
    print(f"tenant={tenant.nom_cabinet}  store={n} chunks")
    print(f"  in-scope     : statut={rep_in.statut}  citations={len(rep_in.citations)}")
    print(f"  hors-corpus  : statut={rep_out.statut}")
    if ok:
        print("✓ smoke e2e OK")
        return 0
    for e in erreurs:
        print(f"✗ {e}")
    return 1


if __name__ == "__main__":
    import sys

    sys.exit(main())
