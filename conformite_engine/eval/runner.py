"""Runner d'évaluation : passe le golden dans le pipeline UNE fois et persiste les sorties (cache).

`serialiser_sortie` / `point_depuis_sortie` sont purs (testés hors-ligne). `executer_pipeline` est la
couche réseau (Voyage + Anthropic) déclenchée explicitement (commande dédiée) — jamais dans pytest.

Politique de génération : on génère pour les questions in-scope (Piste A a besoin de la réponse +
contextes). Les négatifs ne sont PAS générés (le gate doit les refuser ; on ne garde que `score_top1`
pour la calibration). Les sondes (`sonde_fisc1`) sont traitées hors pipeline par la Piste C.
"""
from __future__ import annotations

from ..retrieval import ResultatRecherche
from ..verificateur import cle_reference
from .golden import GoldenItem
from .metriques import PointCalibration

_NEGATIFS = ("hors_fiscal", "hors_corpus")


def serialiser_sortie(item: GoldenItem, res: ResultatRecherche, reponse) -> dict:
    """Enregistrement cache d'une question (déterministe)."""
    cles_att = [c for r in item.references_attendues if (c := cle_reference(r))]
    hits = [
        {
            "reference": h.reference,
            "cle": cle_reference(h.reference),
            "source": h.source,
            "score": h.score,
            "parent_id": h.parent_id,
        }
        for h in res.hits
    ]
    cles_rec = sorted({h["cle"] for h in hits if h["cle"]})
    # statut SYSTÈME déterministe : refus au gate, sinon statut de génération (répondu / refus_*)
    if res.refus:
        statut_systeme = "refus_hors_corpus"
    elif reponse is not None:
        statut_systeme = reponse.statut
    else:
        statut_systeme = None  # non généré (sonde) — exclu de la métrique de refus
    rep = None
    if reponse is not None:
        rep = {
            "statut": reponse.statut,
            "texte": reponse.texte,
            "niveau_confiance": reponse.niveau_confiance,
            "citations": list(reponse.citations),
            "sources": list(reponse.sources),
            "retry_effectue": reponse.retry_effectue,
            "anomalies": [
                {"type": a.type, "fragment": a.fragment, "detail": a.detail}
                for a in reponse.anomalies
            ],
            # contextes fournis au LLM (pour ragas faithfulness/precision, Piste A)
            "contextes": [h.parent_texte or h.texte for h in reponse.hits],
        }
    return {
        "id": item.id,
        "question": item.question,
        "scope": item.scope,
        "est_negatif": item.scope in _NEGATIFS,
        "confiance_attendue": item.confiance_attendue,
        "references_attendues": list(item.references_attendues),
        "cles_attendues": cles_att,
        "reponse_attendue": item.reponse_attendue,
        "score_top1": res.score_top1,
        "niveau_retriever": res.niveau,
        "refus_retriever": res.refus,
        "statut_systeme": statut_systeme,
        "cles_recuperees": cles_rec,
        "hits": hits,
        "reponse": rep,
    }


def point_depuis_sortie(d: dict) -> PointCalibration:
    """Reconstruit le point de calibration (Piste B) depuis un enregistrement cache."""
    return PointCalibration(
        id=d["id"],
        est_negatif=d["est_negatif"],
        score_top1=d["score_top1"],
        scores_parents=tuple((h["score"], h["parent_id"]) for h in d["hits"]),
        confiance_attendue=d.get("confiance_attendue"),
    )


# --- couche réseau (run explicite, hors pytest) ------------------------------------------------
def executer_pipeline(items, retriever, generator, cache, k: int = 5, regenerer: bool = False) -> list[dict]:
    """Passe chaque question (hors sonde) dans le pipeline et met en cache. Renvoie les sorties."""
    sorties: list[dict] = []
    for item in items:
        if item.scope == "sonde_fisc1":
            continue  # Piste C, hors pipeline
        if not regenerer and cache.existe(item.id):
            sorties.append(cache.charger(item.id))
            continue
        res = retriever.rechercher(item.question, k=k)
        reponse = None
        # on génère pour les in-scope ET les négatifs qui passent le gate (mesure du refus SYSTÈME :
        # le déclin de génération est la 2ᵉ ligne de défense). Sondes exclues (Piste C).
        if not res.refus:
            reponse = generator.repondre(item.question, k=k)
        d = serialiser_sortie(item, res, reponse)
        cache.enregistrer(item.id, d)
        sorties.append(d)
        print(f"  {item.id:28} top1={res.score_top1:.3f} "
              f"{'(refus gate)' if res.refus else ''}{' +génération' if reponse else ''}")
    return sorties


def charger_sorties(cache, items) -> list[dict]:
    """Relit les sorties en cache pour les questions passées au pipeline (hors sonde)."""
    return [d for item in items if item.scope != "sonde_fisc1" and (d := cache.charger(item.id))]
