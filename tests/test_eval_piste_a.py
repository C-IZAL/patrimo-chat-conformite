"""Piste A — juge Opus direct (SDK Anthropic), testé hors-ligne avec un juge FACTICE.

Déviation assumée du cadrage : ragas → juge Opus direct (incompatibilité de dépendances ragas 0.4.3
avec l'env épinglé + contrôle/auditabilité des prompts). Métriques :
  - faithfulness : décomposer la réponse en affirmations, vérifier chacune contre le contexte ;
  - context_precision : part des contextes récupérés jugés pertinents ;
  - answer_relevancy : similarité Voyage question↔réponse (pas de juge).
Le run payant (juge Opus) est derrière la commande CLI ; ici tout est factice et déterministe.
"""
from __future__ import annotations

from conformite_engine.eval.piste_a import (
    answer_relevancy,
    context_precision,
    cosinus,
    decomposer,
    faithfulness,
    recall_global,
    verifier_fidelite,
)
from conformite_engine.generator import ClientLLM


class _Juge(ClientLLM):
    """Juge factice : dispatche selon le contenu du prompt (décompo / fidélité / précision)."""

    def __init__(self, decomposition="", fidelite="", precision=""):
        self._d, self._f, self._p = decomposition, fidelite, precision
        self.appels = 0
        self.dernier_user = ""

    def completer(self, systeme: str, utilisateur: str) -> str:
        self.appels += 1
        self.dernier_user = utilisateur
        if "Affirmations :" in utilisateur:
            return self._f
        if "Extraits :" in utilisateur:
            return self._p
        return self._d


class _Embedder:
    def __init__(self, vecteurs):
        self._v = vecteurs

    def embed_query(self, texte):
        return self._v[texte]

    def embed_documents(self, textes):
        return [self._v[t] for t in textes]


def test_decomposer_nettoie_puces_et_numeros():
    juge = _Juge(decomposition="1. L'abattement est de 152 500 €\n- Le taux est de 20 %\n\n")
    aff = decomposer(juge, "peu importe")
    assert aff == ("L'abattement est de 152 500 €", "Le taux est de 20 %")


def test_decomposer_retire_les_citations_avant_le_juge():
    # v2 : les citations [réf] sont retirées du texte AVANT décomposition (couche 3, pas le juge)
    juge = _Juge(decomposition="L'abattement est de 152 500 €")
    decomposer(juge, "L'abattement est de 152 500 € [CGI, art. 990 I].")
    assert "[CGI, art. 990 I]" not in juge.dernier_user
    assert "152 500" in juge.dernier_user


def test_decomposer_ecarte_titres_et_preambules():
    # v2 : préambules et titres markdown ne sont pas des affirmations
    juge = _Juge(decomposition="Voici la décomposition :\n# Champ d'application\nLe taux est de 20 %")
    assert decomposer(juge, "x") == ("Le taux est de 20 %",)


def test_verifier_fidelite_lit_les_verdicts_dans_l_ordre():
    juge = _Juge(fidelite="1: OUI\n2: NON")
    verdicts = verifier_fidelite(juge, ("a", "b"), ("ctx",))
    assert verdicts == (True, False)


def test_verifier_fidelite_conservateur_si_verdict_manquant():
    juge = _Juge(fidelite="OUI")  # un seul verdict pour deux affirmations
    verdicts = verifier_fidelite(juge, ("a", "b"), ("ctx",))
    assert verdicts == (True, False)  # le manquant compte comme NON (prudent)


def test_faithfulness_fraction_etayee():
    juge = _Juge(decomposition="Aff A\nAff B", fidelite="1: OUI\n2: NON")
    assert faithfulness(juge, "réponse", ("contexte",)) == 0.5


def test_faithfulness_sans_affirmation_vaut_un():
    juge = _Juge(decomposition="   \n")  # aucune affirmation extraite
    assert faithfulness(juge, "", ("ctx",)) == 1.0


def test_context_precision_part_pertinente():
    juge = _Juge(precision="1: OUI\n2: NON")
    assert context_precision(juge, "Q ?", ("c1", "c2")) == 0.5


def test_context_precision_sans_contexte_vaut_zero():
    juge = _Juge(precision="")
    assert context_precision(juge, "Q ?", ()) == 0.0


def test_cosinus_et_answer_relevancy():
    assert cosinus([1.0, 0.0], [1.0, 0.0]) == 1.0
    assert cosinus([1.0, 0.0], [0.0, 1.0]) == 0.0
    emb = _Embedder({"Q ?": [1.0, 0.0], "rép": [1.0, 0.0]})
    assert answer_relevancy(emb, "Q ?", "rép") == 1.0


def test_recall_global_moyenne_par_question():
    sorties = [
        {"scope": "in", "cles_attendues": ["cgi:990 i"], "cles_recuperees": ["cgi:990 i"]},
        {"scope": "in", "cles_attendues": ["code:l522-5", "dda:art20"], "cles_recuperees": ["code:l522-5"]},
    ]
    assert recall_global(sorties) == 0.75
