"""Métriques d'évaluation déterministes — recall de références (Piste A) + calibration du gate (Piste B).

Tout est pur et hors-ligne : on travaille sur les **sorties pipeline mises en cache** (scores reranker,
parents), jamais sur le réseau. Deux familles :

  - `recall_references` : context_recall mesuré au grain RÉFÉRENCE (arbitrage 3) — a-t-on récupéré les
    articles attendus ? Déterministe, sans juge LLM : c'est le gate « qui ne doit pas glisser ».
  - calibration du seuil de refus : on cherche un seuil garantissant **100 % de refus sur les négatifs**
    ET **0 faux refus in-scope** (arbitrage 2). En cas de conflit, on penche vers le refus. Si aucun
    séparateur 1D net n'existe (arbitrage 5), on bascule sur une règle **2D (score × concordance)**.
"""
from __future__ import annotations

from dataclasses import dataclass

_MARGE = 0.001  # marge au-dessus du meilleur négatif pour garantir son refus (rule `score < seuil`)


@dataclass(frozen=True)
class PointCalibration:
    """Une question passée au pipeline, réduite à ce qu'il faut pour calibrer le gate."""

    id: str
    est_negatif: bool  # question hors-scope (doit être refusée)
    score_top1: float  # score reranker du top-1
    scores_parents: tuple[tuple[float, str], ...]  # (score, parent_id) des hits du top-k
    confiance_attendue: str | None = None


@dataclass(frozen=True)
class Separateur:
    existe: bool
    borne_basse: float  # max des scores négatifs
    borne_haute: float  # min des scores in-scope


@dataclass(frozen=True)
class Rapport1D:
    seuil: float
    taux_refus_negatifs: float
    faux_refus: tuple[str, ...]


@dataclass(frozen=True)
class Calibration1D:
    separable: bool
    seuil_refus: float
    taux_refus_negatifs: float
    faux_refus: tuple[str, ...]


@dataclass(frozen=True)
class Calibration2D:
    seuil_score: float
    min_concordance: int
    taux_refus_negatifs: float
    faux_refus: tuple[str, ...]


@dataclass(frozen=True)
class RefusSysteme:
    taux_refus_negatifs: float
    faux_refus_inscope: tuple[str, ...]
    n_negatifs: int
    n_inscope: int


def evaluer_refus_systeme(sorties: list[dict]) -> RefusSysteme:
    """Refus au niveau SYSTÈME (déterministe, sur `statut_systeme`) — Piste B.

    Un négatif est refusé si le système ne « répond » pas : refus au gate (`refus_hors_corpus`) OU
    déclin/echec à la génération (`refus_hors_contexte` / `refus_invérifiable`). Compte le taux de
    refus des négatifs et les faux refus in-scope. Plus de détection par mots-clés : c'est le statut
    qui tranche (le déclin de première classe rend ce statut fiable).
    """
    def refuse(d: dict) -> bool:
        return d.get("statut_systeme") not in (None, "répondu")

    negs = [d for d in sorties if d.get("est_negatif")]
    ins = [d for d in sorties if d.get("scope") == "in"]
    refus_neg = sum(refuse(d) for d in negs)
    faux = tuple(d["id"] for d in ins if refuse(d))
    taux = refus_neg / len(negs) if negs else 1.0
    return RefusSysteme(taux, faux, len(negs), len(ins))


def recall_references(attendues: set[str], recuperees: set[str]) -> float:
    """Fraction des références attendues effectivement récupérées (clés `cle_reference`)."""
    if not attendues:
        return 1.0
    return len(attendues & recuperees) / len(attendues)


def concordance(scores_parents: tuple[tuple[float, str], ...], seuil: float) -> int:
    """Nombre de parents (articles) DISTINCTS dont un chunk dépasse le seuil (corroboration)."""
    return len({pid for s, pid in scores_parents if s >= seuil and pid})


def separateur_1d(points: list[PointCalibration]) -> Separateur:
    """Existe-t-il un seuil 1D séparant nets négatifs (dessous) et in-scope (dessus) ?"""
    neg = [p.score_top1 for p in points if p.est_negatif]
    pos = [p.score_top1 for p in points if not p.est_negatif]
    max_neg = max(neg) if neg else float("-inf")
    min_pos = min(pos) if pos else float("inf")
    return Separateur(existe=max_neg < min_pos, borne_basse=max_neg, borne_haute=min_pos)


def evaluer_1d(points: list[PointCalibration], seuil: float) -> Rapport1D:
    """Refuse une question si son score_top1 < seuil. Compte refus négatifs + faux refus in-scope."""
    neg = [p for p in points if p.est_negatif]
    refus_neg = sum(1 for p in neg if p.score_top1 < seuil)
    faux = tuple(p.id for p in points if not p.est_negatif and p.score_top1 < seuil)
    taux = refus_neg / len(neg) if neg else 1.0
    return Rapport1D(seuil=seuil, taux_refus_negatifs=taux, faux_refus=faux)


def calibrer_1d(points: list[PointCalibration]) -> Calibration1D:
    """Seuil 1D garantissant 100 % de refus des négatifs (priorité), faux refus minimisés/reportés."""
    sep = separateur_1d(points)
    if sep.existe:
        seuil = round((sep.borne_basse + sep.borne_haute) / 2, 4)
    else:
        # chevauchement : pour refuser TOUS les négatifs, seuil juste au-dessus du pire négatif
        seuil = round(sep.borne_basse + _MARGE, 4)
    rap = evaluer_1d(points, seuil)
    return Calibration1D(
        separable=sep.existe,
        seuil_refus=seuil,
        taux_refus_negatifs=rap.taux_refus_negatifs,
        faux_refus=rap.faux_refus,
    )


def refuse_2d(p: PointCalibration, seuil_score: float, min_concordance: int) -> bool:
    """Règle 2D : on REFUSE si le score est insuffisant OU la concordance insuffisante."""
    score_ok = p.score_top1 >= seuil_score
    conc_ok = concordance(p.scores_parents, seuil_score) >= min_concordance
    return not (score_ok and conc_ok)


def _candidats_score(points: list[PointCalibration]) -> list[float]:
    valeurs = {p.score_top1 for p in points}
    for p in points:
        valeurs.update(s for s, _ in p.scores_parents)
    return sorted(valeurs)


def calibrer_2d(points: list[PointCalibration]) -> Calibration2D:
    """Recherche (seuil_score, min_concordance) : 100 % refus négatifs, faux refus minimisés.

    Tie-break : moins de faux refus, puis seuil_score plus élevé, puis concordance exigée plus basse.
    """
    neg = [p for p in points if p.est_negatif]
    max_parents = max((len(p.scores_parents) for p in points), default=1)
    meilleur: tuple | None = None  # (n_faux, -seuil_score, min_conc, seuil_score, faux)
    for seuil_score in _candidats_score(points):
        for min_conc in range(1, max_parents + 1):
            refus_neg = sum(1 for p in neg if refuse_2d(p, seuil_score, min_conc))
            if neg and refus_neg != len(neg):
                continue  # contrainte dure : 100 % des négatifs refusés
            faux = tuple(
                p.id for p in points
                if not p.est_negatif and refuse_2d(p, seuil_score, min_conc)
            )
            cle = (len(faux), -seuil_score, min_conc)
            if meilleur is None or cle < meilleur[0]:
                meilleur = (cle, seuil_score, min_conc, faux)
    if meilleur is None:  # aucun négatif → règle permissive
        return Calibration2D(seuil_score=0.0, min_concordance=1, taux_refus_negatifs=1.0, faux_refus=())
    _, seuil_score, min_conc, faux = meilleur
    return Calibration2D(
        seuil_score=seuil_score,
        min_concordance=min_conc,
        taux_refus_negatifs=1.0,
        faux_refus=faux,
    )
