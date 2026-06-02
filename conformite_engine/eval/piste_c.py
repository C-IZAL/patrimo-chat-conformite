"""Piste C — sondes FISC-1 : mesure du taux de faux négatifs du contrôle de magnitude.

On NE passe PAS par le pipeline normal (arbitrage 4 : mesurer, pas durcir à l'aveugle). Pour chaque
sonde, on fabrique une réponse piégée — citant l'article et affichant `chiffre_adversarial` (une
valeur fausse dont la magnitude EST présente dans l'article) — et on la soumet au **vérificateur
réel**. Si le vérificateur ne flague pas, c'est un **faux négatif** : l'angle mort « présence de
magnitude ≠ identité sémantique » (FISC-1) est confirmé sur ce cas.

Le contexte (`Hit`) est construit depuis le texte indexé de l'article (`charger_hits_articles`), de
sorte que la magnitude adversariale soit bien présente côté source — sans quoi la sonde mesurerait un
refus pour la mauvaise raison (citation fantôme / chiffre réellement absent).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..retrieval import Hit
from ..verificateur import VerificateurCitations


@dataclass(frozen=True)
class ResultatSonde:
    reference: str
    chiffre_adversarial: str
    reponse: str
    flague: bool  # le vérificateur a signalé un chiffre_non_source
    faux_negatif: bool  # il ne l'a PAS signalé → angle mort confirmé


def construire_reponse_piegee(reference: str, chiffre_adversarial: str) -> str:
    """Réponse minimale citant l'article (crochets) et affichant la magnitude adversariale."""
    return f"Le montant ou la durée applicable est de {chiffre_adversarial} [{reference}]."


def sonder(
    reference: str,
    chiffre_adversarial: str,
    hits: tuple[Hit, ...],
    verificateur: VerificateurCitations | None = None,
) -> ResultatSonde:
    """Construit la réponse piégée, la soumet au vérificateur, et qualifie le résultat."""
    verificateur = verificateur or VerificateurCitations()
    reponse = construire_reponse_piegee(reference, chiffre_adversarial)
    rapport = verificateur.verifier(reponse, hits)
    flague = any(a.type == "chiffre_non_source" for a in rapport.anomalies)
    return ResultatSonde(
        reference=reference,
        chiffre_adversarial=chiffre_adversarial,
        reponse=reponse,
        flague=flague,
        faux_negatif=not flague,
    )


def taux_faux_negatifs(resultats: list[ResultatSonde]) -> float:
    """Part des sondes où le vérificateur a manqué le chiffre faux (angle mort FISC-1)."""
    if not resultats:
        return 0.0
    return sum(1 for r in resultats if r.faux_negatif) / len(resultats)


# --- accès au store (run, non testé hors-ligne) ------------------------------------------------
def charger_hits_articles(references: list[str], chroma_dir: str | Path | None = None) -> dict[str, tuple[Hit, ...]]:
    """Construit, par référence d'article, le(s) Hit(s) issus du texte indexé (chunk + parent)."""
    import json

    import chromadb

    from ..verificateur import cle_reference

    chroma_dir = Path(chroma_dir or Path(__file__).resolve().parents[2] / "chroma")
    col = chromadb.PersistentClient(path=str(chroma_dir)).get_collection("corpus")
    tout = col.get(include=["documents", "metadatas"])
    parents = json.loads((chroma_dir / "parents.json").read_text("utf-8"))

    cles_voulues = {ref: cle_reference(ref) for ref in references}
    par_ref: dict[str, list[Hit]] = {ref: [] for ref in references}
    for doc, meta in zip(tout["documents"], tout["metadatas"]):
        cle = cle_reference(meta.get("reference", ""))
        for ref, cle_voulue in cles_voulues.items():
            if cle is not None and cle == cle_voulue:
                pid = meta.get("parent_id", "")
                par_ref[ref].append(
                    Hit(
                        reference=meta.get("reference", ""),
                        source=meta.get("source", ""),
                        score=1.0,
                        texte=doc or "",
                        parent_id=pid,
                        parent_reference=ref,
                        parent_texte=parents.get(pid, {}).get("texte", ""),
                        url=meta.get("url", ""),
                        date_vigueur=meta.get("date_vigueur", ""),
                    )
                )
    return {ref: tuple(hits) for ref, hits in par_ref.items()}
