"""Vérificateur de citations — couche 3 anti-hallucination, déterministe (FISC-1).

Intervient APRÈS la génération, sur le texte produit par le LLM et le contexte (`Hit`) qui lui a été
fourni. Aucun appel réseau, aucun LLM : 100 % programmatique. Deux familles d'anomalies :

  - **citation_fantome** (couche 3a) : une référence citée par la réponse (entre crochets, règle
    GEN-1) qui ne correspond à AUCUN article du contexte → le LLM cite quelque chose qu'on ne lui a
    pas donné. Un crochet qui ne parse PAS comme une référence (placeholder « [Nom de l'entité] »,
    gabarit de document) n'est pas une citation : il est ignoré, pas signalé comme fantôme.
  - **chiffre_non_source** (couche 3b, FISC-1) : un montant / taux / durée affiché dans la réponse,
    absent du texte des articles effectivement cités → chiffre potentiellement halluciné.

Décisions de périmètre (validées) :
  - On vérifie **tous** les chiffres porteurs d'une **unité** (%, €, euros, ans, jours, mois…), toute
    source — un seuil halluciné en CMF est aussi grave qu'en CGI. Les **identifiants** (numéro
    d'article, CELEX, § romain, réf. de doc) sont d'abord **masqués** : ils relèvent de la couche 3a,
    pas du contrôle numérique. Les **dates calendaires** (nombre sans unité) sont hors périmètre au
    MVP (la fraîcheur est portée par le manifeste, FISC-2).
  - Comparaison sur la **valeur normalisée** : espaces (y compris insécables) et séparateurs de
    milliers retirés, virgule décimale ramenée au point — « 152 500 € » ≡ « 152500 », « 30 % » ≡
    « 30% ». On compare la magnitude du nombre, l'unité ne servant qu'à décider ce qui est vérifié.
  - Limite assumée : on vérifie la **présence de la magnitude**, pas l'**identité sémantique** (un
    « 8 » de durée pourrait matcher un « 8 » d'autre nature dans l'article cité) — angle mort à évaluer au C4.

`sources_citees` (les sources réellement citées dans la réponse finale) alimente le choix du
disclaimer et de la fraîcheur côté `mentions.py` (FISC-2).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal, Sequence

from .retrieval import Hit

TypeAnomalie = Literal["citation_fantome", "chiffre_non_source"]


@dataclass(frozen=True)
class Anomalie:
    type: TypeAnomalie
    fragment: str  # le token fautif (la citation inventée ou le chiffre non sourcé)
    detail: str  # message lisible, réinjecté dans le prompt de retry pour une correction ciblée


@dataclass(frozen=True)
class RapportVerif:
    anomalies: tuple[Anomalie, ...]
    references_citees: tuple[str, ...]  # crochets reconnus comme citations valides du contexte
    sources_citees: frozenset[str]  # sources de ces références (pilote disclaimer + fraîcheur)

    @property
    def ok(self) -> bool:
        return not self.anomalies


# --- citations : extraction et clé d'article ---------------------------------------------------

_CROCHET = re.compile(r"\[([^\[\]]+)\]")

# clé canonique d'un article, repliée au GRAIN ARTICLE (le § / l'alinéa est ignoré pour le matching :
# le texte parent complet est de toute façon fourni au LLM). Une famille par source.
_CLE_CGI = re.compile(r"cgi.*?art\.?\s*([0-9][0-9a-z\- ]*?)(?:,|$)")
_CLE_DDA = re.compile(r"2016/97.*?art\.?\s*(\d+)")
_CLE_AMF = re.compile(r"doc[-\s]?(\d{4}-\d+)")
_CLE_CODE = re.compile(r"\b([lrd])\.?\s*(\d+(?:-\d+)*)")


def cle_reference(reference: str) -> str | None:
    """Réduit une référence à une clé canonique d'article, ou None si non reconnue.

    Plie au grain article : « L. 533-12, II CMF » et « L. 533-12 CMF » donnent la même clé.
    """
    t = _sans_accents(reference).lower()
    if (m := _CLE_CGI.search(t)) is not None:
        return "cgi:" + re.sub(r"\s+", " ", m.group(1)).strip()
    if (m := _CLE_DDA.search(t)) is not None:
        return "dda:art" + m.group(1)
    if (m := _CLE_AMF.search(t)) is not None:
        return "amf:doc-" + m.group(1)
    if (m := _CLE_CODE.search(t)) is not None:
        return f"code:{m.group(1)}{m.group(2)}"
    return None


# --- chiffres : masquage des identifiants, extraction des valeurs, normalisation ----------------

# motifs d'identifiants à masquer AVANT l'extraction numérique (relèvent de la couche 3a)
_IDENTIFIANTS = re.compile(
    r"\[[^\[\]]*\]"  # tout crochet de citation
    r"|\b[LRD]\.?\s*\d+(?:-\d+)*"  # numéro d'article de code (L. 533-22-4)
    r"|\bart\.?\s*\d+(?:-\d+)*"  # « art. 20 »
    r"|\bDOC[-\s]?\d{4}-\d+"  # référence de doctrine AMF
    r"|\b\d{4}/\d+"  # CELEX / numéro de directive (2016/97)
    r"|§\s*[IVXLC0-9]+",  # paragraphe romain ou numéroté
    re.I,
)

# nombre (français : espace = séparateur de milliers, virgule = décimale) SUIVI d'une unité de valeur.
# L'unité conditionne l'extraction (durée / montant / taux) ; les dates calendaires nues sont ignorées.
_NOMBRE = r"\d[\d\s ]*\d|\d"
_UNITE = r"%|€|euros?|ans?|années?|jours?|mois|semaines?"
_VALEUR = re.compile(
    rf"(?P<nombre>{_NOMBRE})(?:[.,]\d+)?\s*(?P<unite>{_UNITE})(?![a-zàâäéèêëîïôöùûüç])",
    re.I,
)
# nombres présents dans un texte source (sans exigence d'unité)
_NOMBRE_SOURCE = re.compile(rf"({_NOMBRE})(?:[.,]\d+)?")


def _sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _normaliser_nombre(brut: str) -> str:
    """« 152 500 » → « 152500 » ; « 12,8 » → « 12.8 » (milliers retirés, décimale au point)."""
    s = brut.replace(" ", "").replace(" ", "").replace(",", ".")
    return s


# nombres français EN TOUTES LETTRES (périmètre BORNÉ : durées / âges / seuils écrits en lettres dans
# les textes légaux — « huit ans », « soixante-dix ans »). Pas un parseur NLP : vocabulaire fermé,
# composés irréguliers inclus comme clés, appariés du plus long au plus court (« soixante-dix » avant
# « soixante »). « un / une » EXCLUS (articles → fausseraient « 1 » partout) ; « pour cent » (= %)
# retiré avant le scan pour ne pas lire « cent » comme 100.
_MOTS_NOMBRES: dict[str, str] = {
    "zero": "0", "deux": "2", "trois": "3", "quatre": "4", "cinq": "5", "six": "6", "sept": "7",
    "huit": "8", "neuf": "9", "dix": "10", "onze": "11", "douze": "12", "treize": "13",
    "quatorze": "14", "quinze": "15", "seize": "16", "dix-sept": "17", "dix-huit": "18",
    "dix-neuf": "19", "vingt": "20", "trente": "30", "quarante": "40", "cinquante": "50",
    "soixante": "60", "soixante-cinq": "65", "soixante-dix": "70", "quatre-vingt": "80",
    "quatre-vingts": "80", "quatre-vingt-dix": "90", "cent": "100", "mille": "1000",
}
_RE_MOTS_NOMBRES = re.compile(
    r"\b(" + "|".join(re.escape(m) for m in sorted(_MOTS_NOMBRES, key=len, reverse=True)) + r")\b"
)


def _nombres_en_lettres(texte: str) -> set[str]:
    """Valeurs (en chiffres) des nombres écrits en toutes lettres présents dans le texte source."""
    t = re.sub(r"pour\s+cent", " ", _sans_accents(texte).lower())
    return {_MOTS_NOMBRES[m] for m in _RE_MOTS_NOMBRES.findall(t)}


def _nombres_du_texte(texte: str) -> set[str]:
    nombres: set[str] = set()
    for m in _NOMBRE_SOURCE.finditer(texte):
        nombres.add(_normaliser_nombre(m.group(0)))
    nombres |= _nombres_en_lettres(texte)  # FISC-1 : « huit ans » ≡ « 8 ans », « soixante-dix » ≡ 70
    return nombres


class VerificateurCitations:
    """Vérifie les citations (couche 3a) et les chiffres (couche 3b/FISC-1) d'une réponse générée."""

    def verifier(self, texte_reponse: str, contexte: Sequence[Hit]) -> RapportVerif:
        anomalies: list[Anomalie] = []

        # --- couche 3a : citations entre crochets ⊆ contexte ---
        cles_contexte = {
            c for h in contexte for c in (cle_reference(h.reference),) if c is not None
        }
        refs_par_cle: dict[str, str] = {}
        source_par_cle = {
            cle_reference(h.reference): h.source
            for h in contexte
            if cle_reference(h.reference) is not None
        }
        references_citees: list[str] = []
        sources_citees: set[str] = set()
        for brut in _CROCHET.findall(texte_reponse):
            cle = cle_reference(brut)
            if cle is None:
                # crochet qui ne parse PAS comme une référence (placeholder « [Nom de l'entité] »,
                # gabarit, emphase) → ce n'est pas une citation, on l'ignore (pas un fantôme).
                continue
            if cle not in cles_contexte:
                anomalies.append(
                    Anomalie(
                        type="citation_fantome",
                        fragment=brut.strip(),
                        detail=f"La référence citée « {brut.strip()} » n'est pas dans le contexte fourni.",
                    )
                )
                continue
            refs_par_cle[cle] = brut.strip()
            references_citees.append(brut.strip())
            sources_citees.add(source_par_cle[cle])

        # --- couche 3b / FISC-1 : chiffres ⊆ texte des articles cités ---
        cles_citees = set(refs_par_cle)
        textes_cites = " \n ".join(
            f"{h.texte}\n{h.parent_texte}"
            for h in contexte
            if cle_reference(h.reference) in cles_citees
        )
        nombres_source = _nombres_du_texte(textes_cites)
        texte_sans_ids = _IDENTIFIANTS.sub(" ", texte_reponse)
        for m in _VALEUR.finditer(texte_sans_ids):
            dec = re.search(r"[.,]\d+", m.group(0))
            valeur = _normaliser_nombre(m.group("nombre") + (dec.group(0) if dec else ""))
            if valeur not in nombres_source:
                anomalies.append(
                    Anomalie(
                        type="chiffre_non_source",
                        fragment=m.group(0).strip(),
                        detail=(
                            f"La valeur « {m.group(0).strip()} » n'apparaît dans aucun article cité."
                        ),
                    )
                )

        return RapportVerif(
            anomalies=tuple(anomalies),
            references_citees=tuple(references_citees),
            sources_citees=frozenset(sources_citees),
        )
