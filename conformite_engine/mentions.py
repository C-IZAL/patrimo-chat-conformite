"""Mentions de conformité (FISC-2) : disclaimer conditionnel + indicateur de fraîcheur.

Composées DÉTERMINISTEMENT par le code, JAMAIS rédigées par le LLM : un disclaimer et une date de
fraîcheur sont des artefacts de conformité qui doivent être *garantis*, pas générés. Le générateur
les appose après la génération, en fonction des sources réellement citées dans la réponse finale
(post-vérification).

Disclaimer (décision validée) : le disclaimer fiscal étendu (« ni juridique ni fiscal ») est un
sur-ensemble du disclaimer juridique standard. Dès qu'une source CGI est citée, on bascule en étendu
(une réponse mixte CMF + CGI reçoit donc l'étendu — pas de cas spécial).

Fraîcheur : lue dans `data/corpus_manifest.json` (PAS dans le `date_vigueur` brut par article, qui
n'est qu'une date de début de version et paraîtrait trompeusement périmé). Quand plusieurs sources de
fraîcheurs différentes sont citées, on affiche la plus **prudente** (la plus ancienne) : la réponse
n'est à jour que de sa source la plus ancienne.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

_SOURCE_FISCALE = "CGI"

_DISCLAIMER_STANDARD = (
    "⚠️ Réponse fondée sur les textes cités ci-dessus ; elle ne constitue pas un conseil "
    "juridique et doit être vérifiée au regard de votre situation."
)
_DISCLAIMER_FISCAL = (
    "⚠️ Réponse fondée sur les textes cités ci-dessus ; elle ne constitue pas un conseil "
    "juridique ni fiscal. La fiscalité dépend de votre situation et évolue à chaque loi de finances "
    "— vérifiez auprès d'un professionnel."
)

_MANIFESTE_DEFAUT = Path(__file__).resolve().parent.parent / "data" / "corpus_manifest.json"


def composer_disclaimer(sources_citees: Iterable[str]) -> str:
    """Disclaimer étendu si une source CGI est citée, sinon disclaimer juridique standard."""
    return _DISCLAIMER_FISCAL if _SOURCE_FISCALE in set(sources_citees) else _DISCLAIMER_STANDARD


def charger_manifeste(chemin: str | Path | None = None) -> dict:
    return json.loads(Path(chemin or _MANIFESTE_DEFAUT).read_text("utf-8"))


def composer_fraicheur(sources_citees: Iterable[str], manifeste: dict | None = None) -> str:
    """Indicateur « à jour au … » pour les sources citées ; loi de finances ajoutée si CGI cité.

    Renvoie une chaîne vide si aucune source citée n'est connue du manifeste (pas de promesse de
    fraîcheur non fondée).
    """
    sources = set(sources_citees)
    if manifeste is None:
        manifeste = charger_manifeste()
    entrees = manifeste.get("sources", {})
    connues = {s: entrees[s] for s in sources if s in entrees}
    if not connues:
        return ""

    dates = [e["a_jour_au"] for e in connues.values() if e.get("a_jour_au")]
    if not dates:
        return ""
    date = min(dates)  # ISO → tri lexical = chronologique ; on retient la plus ancienne (prudence)
    texte = f"Sources à jour au {date}."

    if _SOURCE_FISCALE in connues:
        lf = connues[_SOURCE_FISCALE].get("loi_de_finances")
        if lf:
            texte += f" Fiscalité : loi de finances {lf}."
    return texte
