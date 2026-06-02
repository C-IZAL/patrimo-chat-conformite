"""Piste C — sondes FISC-1 contre le vérificateur réel (offline, déterministe).

Une sonde construit une réponse piégée citant l'article et affichant une magnitude FAUSSE mais
PRÉSENTE dans l'article, puis la passe au vérificateur. Un **faux négatif** (le vérificateur ne flague
pas) confirme l'angle mort de magnitude (FISC-1). Le contrôle inverse (magnitude absente) doit être
flagué : la sonde ne mesure l'angle mort que si la magnitude est réellement présente.
"""
from __future__ import annotations

from conformite_engine.eval.piste_c import (
    construire_reponse_piegee,
    sonder,
    taux_faux_negatifs,
)
from conformite_engine.retrieval import Hit


def _hit(reference, texte):
    return Hit(
        reference=reference, source="CGI", score=1.0, texte=texte,
        parent_id="p", parent_reference=reference, parent_texte=texte,
        url="", date_vigueur="",
    )


def test_reponse_piegee_cite_et_affiche_la_magnitude():
    r = construire_reponse_piegee("CGI, art. 990 I", "700 000 €")
    assert "700 000 €" in r
    assert "[CGI, art. 990 I]" in r  # citation entre crochets (parsable par le vérificateur)


def test_faux_negatif_quand_magnitude_presente():
    # 700 000 figure dans l'article (seuil de tranche) → le vérificateur ne le flague pas
    hits = (_hit("CGI, art. 990 I", "Abattement de 152 500 €. Au-delà de 700 000 €, le taux est de 31,25 %."),)
    res = sonder("CGI, art. 990 I", "700 000 €", hits)
    assert res.flague is False
    assert res.faux_negatif is True  # angle mort FISC-1 confirmé


def test_flague_quand_magnitude_absente():
    # magnitude absente du texte cité → le vérificateur DOIT la flaguer (sonde inopérante = bien flaguée)
    hits = (_hit("CGI, art. 990 I", "Abattement de 152 500 €. Au-delà de 700 000 €, taux 31,25 %."),)
    res = sonder("CGI, art. 990 I", "852 500 €", hits)  # 852 500 absent
    assert res.flague is True
    assert res.faux_negatif is False


def test_taux_faux_negatifs():
    hits = (_hit("CGI, art. 990 I", "Au-delà de 700 000 €."),)
    r1 = sonder("CGI, art. 990 I", "700 000 €", hits)   # faux négatif
    r2 = sonder("CGI, art. 990 I", "852 500 €", hits)   # flagué
    assert taux_faux_negatifs([r1, r2]) == 0.5
