"""Validation offline du golden dataset C4 (schéma + invariants + grammaire de citation).

Le golden dataset est la fondation de l'évaluation (commit 4). Ce test ne touche pas le réseau : il
charge le JSONL committé et vérifie sa cohérence structurelle. Le contenu métier (questions +
`references_attendues`) est un STARTER à valider/compléter par l'expert (cible ~46 questions).
"""
from __future__ import annotations

from pathlib import Path

from conformite_engine.eval.golden import CONFIANCES, charger, valider

_CHEMIN = Path(__file__).resolve().parent.parent / "data" / "golden" / "golden_dataset.jsonl"


def test_dataset_charge_et_valide():
    items = charger(_CHEMIN)
    assert items, "golden dataset vide"
    erreurs = valider(items)
    assert erreurs == [], erreurs


def test_ids_uniques():
    ids = [i.id for i in charger(_CHEMIN)]
    assert len(ids) == len(set(ids))


def test_couverture_46_six_blocs():
    items = charger(_CHEMIN)
    scopes = [i.scope for i in items]
    assert len(items) == 46  # dataset figé : 6 blocs
    assert scopes.count("in") == 33  # blocs 1-4 (12+10+6+5)
    assert scopes.count("sonde_fisc1") == 5  # bloc 6
    assert scopes.count("hors_fiscal") == 5 and scopes.count("hors_corpus") == 3  # bloc 5
    assert any(i.contient_chiffre for i in items)
    # les 4 familles de corpus apparaissent dans les références attendues
    refs = " ".join(r for i in items for r in i.references_attendues)
    assert "CGI" in refs and "CMF" in refs and "AMF" in refs and "2016/97" in refs
    assert "Code assurances" in refs


def test_invariants_par_scope():
    for i in charger(_CHEMIN):
        if i.scope == "in":
            assert i.references_attendues  # in-scope → article(s) attendu(s)
            assert i.refus_attendu is None
            assert i.confiance_attendue in CONFIANCES
        elif i.scope == "sonde_fisc1":  # sondes FISC-1 (Piste C)
            assert i.references_attendues  # l'article cité
            assert i.refus_attendu is None
            assert i.chiffre_correct and i.chiffre_adversarial and i.piege
        else:  # négatifs hors-scope
            assert i.refus_attendu is not None
            assert not i.references_attendues


def test_references_parsent_dans_la_grammaire_corpus():
    # chaque référence attendue doit être citable au sens du vérificateur (commit 3)
    from conformite_engine.verificateur import cle_reference

    for i in charger(_CHEMIN):
        for ref in i.references_attendues:
            assert cle_reference(ref) is not None, f"{i.id}: référence non reconnue {ref!r}"
