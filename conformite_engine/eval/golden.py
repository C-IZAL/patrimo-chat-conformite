"""Golden dataset C4 : schéma, chargement, validation.

Une question = un `GoldenItem`. Le ground-truth se réduit (décision C4) à :
  - `references_attendues` : les articles qui DOIVENT être récupérés (sert de contexte de référence
    pour `context_recall` ragas ET de cible pour la vérification des citations) ;
  - `confiance_attendue` : niveau attendu du gate (calibration) ;
  - `refus_attendu` : pour les négatifs hors-scope (le système DOIT refuser) ;
  - `contient_chiffre` : marque les questions fiscales chiffrées (observation FISC-1 / sondes) ;
  - `reponse_attendue` : optionnelle, seulement 2-3 spot-checks à fort enjeu (answer_correctness).

Pas de réponse-or systématique : pour un système ancré sur citations, « a-t-on récupéré le bon
article et est-on fidèle à son texte » EST la mesure de qualité.

Cas particulier `scope="sonde_fisc1"` (Piste C, FISC-1 adversarial) : ce ne sont PAS des questions de
pipeline mais des sondes du **vérificateur**. Trois champs dédiés portent le piège :
  - `chiffre_correct` : la valeur sémantiquement juste pour l'article cité ;
  - `chiffre_adversarial` : une valeur fausse dont la **magnitude EST présente** dans l'article (mais
    avec une sémantique fausse) — Piste C construit une réponse piégée la contenant et la passe au
    vérificateur ; un faux négatif = l'angle mort de magnitude (FISC-1) est confirmé ;
  - `piege` : pourquoi la magnitude adversariale est présente mais mal assignée.
Ces champs sont `None` hors sonde. La présence littérale de `chiffre_adversarial` dans le texte
indexé de l'article est vérifiée hors-ligne (data/raw/verif_golden.py) — une magnitude absente
rendrait la sonde inopérante.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

SCOPES = ("in", "sonde_fisc1", "hors_fiscal", "hors_corpus")
CONFIANCES = ("élevé", "moyen", "faible")
REFUS = ("refus_hors_corpus", "refus_invérifiable")
_NEGATIFS = ("hors_fiscal", "hors_corpus")


@dataclass(frozen=True)
class GoldenItem:
    id: str
    question: str
    scope: str
    references_attendues: tuple[str, ...]
    confiance_attendue: str | None
    refus_attendu: str | None
    contient_chiffre: bool
    reponse_attendue: str | None
    note: str
    # sondes FISC-1 uniquement (None ailleurs)
    chiffre_correct: str | None = None
    chiffre_adversarial: str | None = None
    piege: str | None = None


def charger(chemin: str | Path) -> tuple[GoldenItem, ...]:
    """Charge un JSONL (une question par ligne ; lignes vides ignorées)."""
    items: list[GoldenItem] = []
    for ligne in Path(chemin).read_text("utf-8").splitlines():
        ligne = ligne.strip()
        if not ligne:
            continue
        d = json.loads(ligne)
        items.append(
            GoldenItem(
                id=d["id"],
                question=d["question"],
                scope=d["scope"],
                references_attendues=tuple(d.get("references_attendues", ())),
                confiance_attendue=d.get("confiance_attendue"),
                refus_attendu=d.get("refus_attendu"),
                contient_chiffre=bool(d.get("contient_chiffre", False)),
                reponse_attendue=d.get("reponse_attendue"),
                note=d.get("note", ""),
                chiffre_correct=d.get("chiffre_correct"),
                chiffre_adversarial=d.get("chiffre_adversarial"),
                piege=d.get("piege"),
            )
        )
    return tuple(items)


def valider(items: tuple[GoldenItem, ...]) -> list[str]:
    """Renvoie la liste des erreurs de cohérence (vide = dataset valide)."""
    from ..verificateur import cle_reference

    erreurs: list[str] = []
    vus: set[str] = set()
    for i in items:
        if i.id in vus:
            erreurs.append(f"{i.id}: id dupliqué")
        vus.add(i.id)
        if i.scope not in SCOPES:
            erreurs.append(f"{i.id}: scope inconnu '{i.scope}'")
        if i.refus_attendu is not None and i.refus_attendu not in REFUS:
            erreurs.append(f"{i.id}: refus_attendu inconnu '{i.refus_attendu}'")

        if i.scope in _NEGATIFS:
            if not i.refus_attendu:
                erreurs.append(f"{i.id}: négatif sans refus_attendu")
            if i.references_attendues:
                erreurs.append(f"{i.id}: négatif ne doit pas porter de références attendues")
        elif i.scope == "sonde_fisc1":
            if not i.references_attendues:
                erreurs.append(f"{i.id}: sonde sans article cité")
            if i.refus_attendu:
                erreurs.append(f"{i.id}: sonde ne doit pas porter de refus_attendu")
            if not (i.chiffre_correct and i.chiffre_adversarial and i.piege):
                erreurs.append(f"{i.id}: sonde sans chiffre_correct/chiffre_adversarial/piege")
        else:  # in-scope
            if not i.references_attendues:
                erreurs.append(f"{i.id}: in-scope sans référence attendue")
            if i.refus_attendu:
                erreurs.append(f"{i.id}: in-scope ne doit pas porter de refus_attendu")
            if i.confiance_attendue not in CONFIANCES:
                erreurs.append(f"{i.id}: confiance_attendue invalide '{i.confiance_attendue}'")

        for ref in i.references_attendues:
            if cle_reference(ref) is None:
                erreurs.append(f"{i.id}: référence hors grammaire corpus: {ref!r}")
    return erreurs
