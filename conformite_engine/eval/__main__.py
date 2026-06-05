"""CLI d'évaluation C4. Le run pipeline et ragas appellent le réseau (Voyage/Anthropic/juge Opus) ;
calibrer et sondes sont hors-ligne (sur le cache + le store).

  python -m conformite_engine.eval run        # passe le golden dans le pipeline → cache (PAYANT)
  python -m conformite_engine.eval calibrer    # Piste B : seuils + gate refus (offline, sur cache)
  python -m conformite_engine.eval sondes       # Piste C : taux de faux négatifs FISC-1 (offline)
  python -m conformite_engine.eval qualite       # Piste A : recall + faithfulness/precision (juge Opus, PAYANT)
  python -m conformite_engine.eval rapport       # consolide A(optionnel)/B/C + verdict des gates
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from .cache import CacheDisque
from .golden import charger
from .metriques import calibrer_1d, calibrer_2d, evaluer_refus_systeme
from .piste_a import VERSION_PROMPTS, evaluer_qualite
from .piste_c import charger_hits_articles, sonder, taux_faux_negatifs
from .rapport import verdict_piste_a, verdict_piste_b
from .runner import charger_sorties, executer_pipeline, point_depuis_sortie

_RACINE = Path(__file__).resolve().parents[2]
_GOLDEN = _RACINE / "data" / "golden" / "golden_dataset.jsonl"
_CACHE = _RACINE / "data" / "eval_cache"
_JUGE_DEFAUT = "claude-opus-4-8"  # juge Opus (≠ générateur Sonnet) — anti biais d'auto-évaluation


def _items():
    return charger(_GOLDEN)


def cmd_run(args) -> None:
    from ..ingestion.embedder import get_embedder
    from ..ingestion.indexer import Indexer
    from ..ingestion.reranker import get_reranker
    from ..generator import get_generator
    from ..retrieval import Retriever

    idx = Indexer(get_embedder(), chroma_dir=str(_RACINE / "chroma"))
    retriever = Retriever(idx, get_reranker())
    generator = get_generator(retriever)
    cache = CacheDisque(_CACHE)
    print(f"Pipeline sur le golden (store {idx.compter()} chunks) → cache {_CACHE.name}/ :")
    sorties = executer_pipeline(_items(), retriever, generator, cache, regenerer=args.regenerer)
    print(f"\n{len(sorties)} sorties en cache.")


def cmd_calibrer(args) -> None:
    sorties = charger_sorties(CacheDisque(_CACHE), _items())
    if not sorties:
        print("Cache vide — lance d'abord `run`.")
        return
    points = [point_depuis_sortie(d) for d in sorties]

    # Piste B au niveau SYSTÈME (déterministe sur statut_systeme : gate OU déclin génération)
    rs = evaluer_refus_systeme(sorties)
    print("=== Piste B — refus au niveau SYSTÈME (gate + génération) ===")
    print(f"  refus négatifs : {rs.taux_refus_negatifs:.0%} ({rs.n_negatifs} négatifs) | "
          f"faux refus in-scope : {list(rs.faux_refus_inscope)} ({rs.n_inscope} in-scope)")
    ok_sys = rs.taux_refus_negatifs == 1.0 and not rs.faux_refus_inscope
    print(f"  → GATE système {'✅' if ok_sys else '❌'}")

    v = verdict_piste_b(points)
    c1 = calibrer_1d(points)
    print("\n=== Calibration du seuil de gate (informe le seuil, secondaire vu le filet génération) ===")
    print(f"  1D séparable : {c1.separable}  (seuil_refus={c1.seuil_refus}, faux refus={list(c1.faux_refus)})")
    if not (c1.separable and not c1.faux_refus):
        c2 = calibrer_2d(points)
        print(f"  2D : seuil_score={c2.seuil_score}, min_concordance={c2.min_concordance}, "
              f"faux refus={list(c2.faux_refus)}")
    print(f"\n  → méthode retenue : {v.methode} | refus négatifs {v.taux_refus_negatifs:.0%} | "
          f"faux refus {list(v.faux_refus)} | GATE {'✅' if v.ok else '❌'}")
    if v.methode == "1D" and v.ok:
        print(f"  → config : RETRIEVAL_SEUIL_REFUS={v.seuil_refus} (calibré)")
    elif v.methode == "2D":
        print(f"  → règle 2D : score≥{v.seuil_score} ET concordance≥{v.min_concordance} "
              "(modif retrieval.py à arbitrer, arbitrage 5)")


def cmd_sondes(args) -> None:
    sondes = [i for i in _items() if i.scope == "sonde_fisc1"]
    hits_par_ref = charger_hits_articles([s.references_attendues[0] for s in sondes])
    print("=== Piste C — sondes FISC-1 (vérificateur, hors pipeline) ===")
    resultats = []
    for s in sondes:
        ref = s.references_attendues[0]
        r = sonder(ref, s.chiffre_adversarial, hits_par_ref[ref])
        resultats.append(r)
        print(f"  {s.id:14} {ref:18} adv={s.chiffre_adversarial!r:12} → "
              f"{'FAUX NÉGATIF' if r.faux_negatif else 'flagué'}")
    print(f"\n  → taux de faux négatifs FISC-1 : {taux_faux_negatifs(resultats):.0%} "
          f"({sum(r.faux_negatif for r in resultats)}/{len(resultats)}) — mesure (arbitrage 4)")


def cmd_qualite(args) -> None:
    sorties = charger_sorties(CacheDisque(_CACHE), _items())
    if not sorties:
        print("Cache vide — lance d'abord `run`.")
        return
    from ..generator import AnthropicClient
    from ..ingestion.embedder import get_embedder

    juge_modele = os.environ.get("EVAL_JUGE_MODEL", _JUGE_DEFAUT)
    print(f"=== Piste A — juge Opus direct ({juge_modele}, prompts {VERSION_PROMPTS}) "
          "+ embeddings Voyage — appel réseau… ===")
    metriques = evaluer_qualite(sorties, AnthropicClient(modele=juge_modele), get_embedder())
    v = verdict_piste_a(metriques)
    for nom, val in metriques.items():
        print(f"  {nom:20} {val:.3f}")
    print(f"\n  → GATE Piste A {'✅' if v.ok else '❌'}  {('échecs: ' + ', '.join(v.echecs)) if v.echecs else ''}")


def cmd_rapport(args) -> None:
    print("######## RAPPORT D'ÉVALUATION C4 ########\n")
    cmd_calibrer(args)
    print()
    cmd_sondes(args)
    if args.qualite:
        print()
        cmd_qualite(args)


def main() -> None:
    parser = argparse.ArgumentParser(description="Évaluation RAG C4 (Pistes A/B/C).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run", help="passe le golden dans le pipeline (PAYANT) → cache")
    p_run.add_argument("--regenerer", action="store_true", help="ignore le cache et régénère")
    p_run.set_defaults(func=cmd_run)
    sub.add_parser("calibrer", help="Piste B (offline)").set_defaults(func=cmd_calibrer)
    sub.add_parser("sondes", help="Piste C (offline)").set_defaults(func=cmd_sondes)
    sub.add_parser("qualite", help="Piste A — juge Opus (PAYANT)").set_defaults(func=cmd_qualite)
    p_rap = sub.add_parser("rapport", help="consolide B/C (+A avec --qualite)")
    p_rap.add_argument("--qualite", action="store_true", help="inclut la Piste A (juge Opus, PAYANT)")
    p_rap.set_defaults(func=cmd_rapport)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
