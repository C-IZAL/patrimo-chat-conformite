"""Projection PURE de la sortie moteur (`ReponseConforme`) vers un modèle d'affichage (commit 5).

Aucun Streamlit, aucun réseau → testable 100 % offline. `app.py` ne fait que projeter ce modèle dans
des widgets. L'UI ne porte AUCUNE logique métier : refus, vérification et mentions sont déjà décidés
par le moteur et lus depuis `ReponseConforme`. Voir docs/cadrage-commit5-ui.md.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from conformite_engine import Hit, ReponseConforme, cle_reference

GenreAffichage = Literal[
    "répondu", "refus_hors_corpus", "refus_hors_contexte", "refus_invérifiable", "erreur_runtime"
]

_EXTRAIT_MAX = 320  # caractères de l'extrait court (le texte intégral va dans l'expander)


@dataclass(frozen=True)
class CarteSource:
    reference: str
    source: str
    extrait: str          # court, affiché replié
    texte_integral: str   # complet (article parent), affiché dans l'expander
    url: str


def _tronquer(texte: str, limite: int = _EXTRAIT_MAX) -> str:
    texte = " ".join((texte or "").split())
    return texte if len(texte) <= limite else texte[:limite].rstrip() + "…"


def cartes_sources(rep: ReponseConforme) -> tuple[CarteSource, ...]:
    """Une carte par article RÉELLEMENT CITÉ (pas par hit brut), dédoublonnée au grain article.

    Les citations (`rep.citations`) sont ⊆ contexte (garanti par le vérificateur). On résout chaque
    citation vers le hit du même article (clé `cle_reference`) pour l'extrait, le texte intégral et l'URL.
    """
    par_cle: dict[str, Hit] = {}
    for h in rep.hits:
        cle = cle_reference(h.reference)
        if cle and cle not in par_cle:
            par_cle[cle] = h
    cartes: list[CarteSource] = []
    vues: set[str] = set()
    for ref in rep.citations:
        cle = cle_reference(ref)
        if not cle or cle in vues:
            continue
        h = par_cle.get(cle)
        if h is None:
            continue
        vues.add(cle)
        cartes.append(CarteSource(
            reference=ref,
            source=h.source,
            extrait=_tronquer(h.texte or h.parent_texte),
            texte_integral=h.parent_texte or h.texte,
            url=h.url,
        ))
    return tuple(cartes)
