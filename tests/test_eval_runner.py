"""Runner d'évaluation — sérialisation des sorties pipeline (offline, objets synthétiques).

L'orchestration réseau (retrieval + génération) n'est pas testée hors-ligne ; on teste la mise en
forme cache (déterministe) et la reconstruction du point de calibration depuis le cache.
"""
from __future__ import annotations

from conformite_engine.eval.golden import GoldenItem
from conformite_engine.eval.runner import point_depuis_sortie, serialiser_sortie
from conformite_engine.generator import ReponseConforme
from conformite_engine.retrieval import Hit, ResultatRecherche


def _item(id, scope, refs, conf=None, refus=None):
    return GoldenItem(
        id=id, question="Q ?", scope=scope, references_attendues=tuple(refs),
        confiance_attendue=conf, refus_attendu=refus, contient_chiffre=False,
        reponse_attendue=None, note="",
    )


def _hit(reference, score, parent_id):
    return Hit(
        reference=reference, source="CGI", score=score, texte="t",
        parent_id=parent_id, parent_reference=reference, parent_texte="p",
        url="", date_vigueur="",
    )


def _res(question, refus, niveau, top1, hits):
    return ResultatRecherche(
        question=question, refus=refus, niveau=niveau, score_top1=top1,
        sources_concordantes=0, hits=tuple(hits),
    )


def test_serialiser_inscope_avec_reponse():
    item = _item("av-deces-avant70", "in", ["CGI, art. 990 I"], conf="élevé")
    res = _res("Q ?", False, "élevé", 0.82, [_hit("CGI, art. 990 I, § I", 0.82, "cgi-990i")])
    rep = ReponseConforme(
        question="Q ?", statut="répondu", texte="… [CGI, art. 990 I] …", niveau_confiance="élevé",
        citations=("CGI, art. 990 I",), sources=("CGI",), disclaimer="d", fraicheur="f",
        anomalies=(), retry_effectue=False, hits=res.hits,
    )
    d = serialiser_sortie(item, res, rep)
    assert d["id"] == "av-deces-avant70"
    assert d["est_negatif"] is False
    assert d["score_top1"] == 0.82
    assert d["cles_attendues"] == ["cgi:990 i"]
    assert d["cles_recuperees"] == ["cgi:990 i"]  # le § est replié au grain article
    assert d["reponse"]["statut"] == "répondu"
    assert d["statut_systeme"] == "répondu"
    assert d["hits"][0]["parent_id"] == "cgi-990i"


def test_serialiser_negatif_refuse_au_gate():
    item = _item("neg-is", "hors_fiscal", [], refus="refus_hors_corpus")
    res = _res("Q ?", True, "refus", 0.21, [_hit("CGI, art. 256 A", 0.21, "tva")])
    d = serialiser_sortie(item, res, None)
    assert d["est_negatif"] is True
    assert d["reponse"] is None
    assert d["cles_attendues"] == []
    assert d["statut_systeme"] == "refus_hors_corpus"  # refusé au gate


def test_serialiser_negatif_decline_en_generation():
    # négatif qui passe le gate puis décline à la génération → statut système refus_hors_contexte
    item = _item("neg-divorce", "hors_corpus", [], refus="refus_hors_corpus")
    res = _res("Q ?", False, "faible", 0.55, [_hit("CGI, art. 757 B", 0.55, "p757")])
    rep = ReponseConforme(
        question="Q ?", statut="refus_hors_contexte", texte="…déclin…", niveau_confiance="refus",
        citations=(), sources=(), disclaimer="", fraicheur="", anomalies=(),
        retry_effectue=False, hits=res.hits,
    )
    d = serialiser_sortie(item, res, rep)
    assert d["statut_systeme"] == "refus_hors_contexte"


def test_point_depuis_sortie():
    item = _item("x", "in", ["CGI, art. 990 I"], conf="moyen")
    res = _res("Q ?", False, "moyen", 0.6, [_hit("a", 0.6, "pa"), _hit("b", 0.5, "pb")])
    p = point_depuis_sortie(serialiser_sortie(item, res, None))
    assert p.id == "x" and p.est_negatif is False and p.score_top1 == 0.6
    assert p.confiance_attendue == "moyen"
    assert set(p.scores_parents) == {(0.6, "pa"), (0.5, "pb")}
