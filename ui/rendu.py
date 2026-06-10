"""Projection PURE de la sortie moteur (`ReponseConforme`) vers un modèle d'affichage (commit 5).

Aucun Streamlit, aucun réseau → testable 100 % offline. `app.py` ne fait que projeter ce modèle dans
des widgets. L'UI ne porte AUCUNE logique métier : refus, vérification et mentions sont déjà décidés
par le moteur et lus depuis `ReponseConforme`. Voir docs/cadrage-commit5-ui.md.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Literal

from conformite_engine import Hit, ReponseConforme, cle_reference

_BALISE_HTML = re.compile(r"<[^>]+>")
_BLANCS_HORS_NL = re.compile(r"[^\S\n]+")   # tout blanc sauf le saut de ligne (espaces, tabs, nbsp, fines)
_PARAGRAPHES = re.compile(r"\n\s*\n+")      # séparateur de paragraphes : 2+ sauts de ligne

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


@dataclass(frozen=True)
class ModeleAffichage:
    genre: GenreAffichage
    texte: str
    cartes: tuple[CarteSource, ...]
    assise: str            # "" si refus / erreur
    disclaimer: str        # "" si refus / erreur
    fraicheur: str         # "" si refus / erreur
    montre_lien_officiel: bool


def _tronquer(texte: str, limite: int = _EXTRAIT_MAX) -> str:
    texte = " ".join((texte or "").split())
    return texte if len(texte) <= limite else texte[:limite].rstrip() + "…"


def nettoyer_texte_source(texte: str) -> str:
    """Rend un texte d'article AUSSI propre que la synthèse, pour l'affichage (fonction PURE).

    Le corpus indexé ne contient PAS de balises HTML (vérifié) — le strip est défensif (protège si une
    future source HTML en réintroduisait, et double l'anti-XSS). Le vrai problème d'affichage vient des
    retours-ligne SIMPLES (soft-wrap PDF/EUR-Lex) que Markdown écrase, et des blancs insécables. On :
      1. dé-échappe les entités HTML (`&amp;`, `&#160;`…) puis retire les balises résiduelles ;
      2. recompose en paragraphes : `\\n` simple intra-paragraphe → espace, `\\n\\n+` = vraie coupure ;
      3. normalise les blancs (espaces multiples, insécables `\\u00a0`/`\\u202f`, tabulations) → espace.
    """
    texte = _BALISE_HTML.sub(" ", html.unescape(texte or ""))
    paragraphes = []
    for bloc in _PARAGRAPHES.split(texte):
        propre = _BLANCS_HORS_NL.sub(" ", bloc.replace("\n", " ")).strip()
        if propre:
            paragraphes.append(propre)
    return "\n\n".join(paragraphes)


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
            extrait=_tronquer(nettoyer_texte_source(h.texte or h.parent_texte)),
            texte_integral=nettoyer_texte_source(h.parent_texte or h.texte),
            url=h.url,
        ))
    return tuple(cartes)


def libelle_assise(rep: ReponseConforme) -> str:
    """Indice d'ASSISE factuel et NEUTRE (D1 — descriptif, sans jugement de valeur).

    Décrit l'appui observable de la réponse : nb d'articles cités distincts + nb de familles de source.
    Aucun mot « confiance », aucun badge de valeur — le signal reranker ne porte pas un jugement fiable
    (voir docs/cadrage-commit5-ui.md §6). Si la variante « 2 niveaux corroboration » est confirmée par
    la revue, c'est l'UNIQUE fonction à modifier.
    """
    n_articles = len({c for c in (cle_reference(r) for r in rep.citations) if c})
    n_sources = len(rep.sources)
    art = "article" if n_articles <= 1 else "articles"
    src = "source" if n_sources <= 1 else "sources"
    return f"Réponse appuyée sur {n_articles} {art}, {n_sources} {src}."


_REFUS = frozenset({"refus_hors_corpus", "refus_hors_contexte", "refus_invérifiable"})
_REFUS_ORIENTABLES = frozenset({"refus_hors_corpus", "refus_hors_contexte"})


def est_refus(statut: str) -> bool:
    return statut in _REFUS


def montre_lien_officiel(genre: str) -> bool:
    """Lien officiel générique seulement quand orienter a du sens : rien de pertinent (hors_corpus) ou
    hors-sujet (hors_contexte). Pas sur `refus_invérifiable` (reformuler/préciser) ni en cas d'erreur."""
    return genre in _REFUS_ORIENTABLES


def bloc_copie_markdown(rep: ReponseConforme, date_consultation: str) -> str:
    """Bloc Markdown prêt à coller dans un dossier (question + réponse + sources + mentions + date).

    `date_consultation` est passé en argument (pas de `datetime.now()` interne) → fonction PURE testable.
    """
    lignes = [f"**Question** : {rep.question}", "", f"**Réponse** : {rep.texte}"]
    if rep.citations:
        lignes += ["", "**Sources** :", *[f"- {ref}" for ref in rep.citations]]
    if rep.disclaimer:
        lignes += ["", f"_{rep.disclaimer}_"]
    if rep.fraicheur:
        lignes.append(f"_{rep.fraicheur}_")
    lignes += ["", f"_Consulté le {date_consultation} — PATRIMO Chat Conformité._"]
    return "\n".join(lignes)


def modele_affichage(rep: ReponseConforme) -> ModeleAffichage:
    """Modèle d'affichage unique consommé par app.py. Aucune décision métier ici : on PROJETTE."""
    if rep.statut == "répondu":
        return ModeleAffichage(
            genre="répondu",
            texte=rep.texte,
            cartes=cartes_sources(rep),
            assise=libelle_assise(rep),
            disclaimer=rep.disclaimer,
            fraicheur=rep.fraicheur,
            montre_lien_officiel=False,
        )
    return ModeleAffichage(
        genre=rep.statut,
        texte=rep.texte,
        cartes=(),
        assise="",
        disclaimer="",
        fraicheur="",
        montre_lien_officiel=montre_lien_officiel(rep.statut),
    )


def modele_erreur_runtime(message: str) -> ModeleAffichage:
    """Modèle pour un incident technique (le moteur a LEVÉ, pas rendu de ReponseConforme).
    Distinct d'un refus : ne jamais afficher « je ne sais pas » sur une erreur."""
    return ModeleAffichage(
        genre="erreur_runtime", texte=message, cartes=(), assise="",
        disclaimer="", fraicheur="", montre_lien_officiel=False,
    )
