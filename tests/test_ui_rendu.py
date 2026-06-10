"""Tests offline des fonctions PURES de rendu (aucun Streamlit, aucun réseau)."""
from __future__ import annotations

from conformite_engine import Hit, ReponseConforme
from ui import rendu


def _hit(reference, source="CMF", texte="extrait du chunk", parent="texte complet de l'article",
         url="https://www.legifrance.gouv.fr/x"):
    return Hit(
        reference=reference, source=source, score=0.9, texte=texte,
        parent_id="p-" + reference, parent_reference=reference, parent_texte=parent,
        url=url, date_vigueur="2026-01-01",
    )


def _rep(statut="répondu", question="Question ?", texte="Réponse [L. 533-12 CMF].",
         niveau="moyen", citations=("L. 533-12 CMF",), sources=("CMF",),
         disclaimer="", fraicheur="", hits=None):
    return ReponseConforme(
        question=question, statut=statut, texte=texte, niveau_confiance=niveau,
        citations=citations, sources=sources, disclaimer=disclaimer, fraicheur=fraicheur,
        anomalies=(), retry_effectue=False,
        hits=hits if hits is not None else (_hit("L. 533-12 CMF"),),
    )


def test_cartes_une_par_article_cite():
    rep = _rep(citations=("L. 533-12 CMF",), hits=(_hit("L. 533-12 CMF", url="https://leg/533"),))
    cartes = rendu.cartes_sources(rep)
    assert len(cartes) == 1
    assert cartes[0].reference == "L. 533-12 CMF"
    assert cartes[0].source == "CMF"
    assert cartes[0].url == "https://leg/533"
    assert cartes[0].extrait  # non vide


def test_cartes_dedoublonnees_au_grain_article():
    # deux citations du même article (avec/sans paragraphe) → une seule carte
    rep = _rep(
        citations=("L. 533-12, II CMF", "L. 533-12 CMF"),
        hits=(_hit("L. 533-12 CMF"),),
    )
    assert len(rendu.cartes_sources(rep)) == 1


def test_cartes_vides_sur_refus():
    rep = _rep(statut="refus_hors_corpus", texte="…", citations=(), sources=(), hits=())
    assert rendu.cartes_sources(rep) == ()


def test_assise_pluriel():
    rep = _rep(citations=("L. 533-12 CMF", "L. 541-1 CMF"), sources=("CMF",),
               hits=(_hit("L. 533-12 CMF"), _hit("L. 541-1 CMF")))
    assert rendu.libelle_assise(rep) == "Réponse appuyée sur 2 articles, 1 source."


def test_assise_singulier():
    rep = _rep(citations=("L. 533-12 CMF",), sources=("CMF",), hits=(_hit("L. 533-12 CMF"),))
    assert rendu.libelle_assise(rep) == "Réponse appuyée sur 1 article, 1 source."


def test_assise_compte_articles_distincts():
    # deux citations du même article comptent pour 1 article
    rep = _rep(citations=("L. 533-12, II CMF", "L. 533-12 CMF"), sources=("CMF",),
               hits=(_hit("L. 533-12 CMF"),))
    assert rendu.libelle_assise(rep) == "Réponse appuyée sur 1 article, 1 source."


def test_est_refus():
    assert rendu.est_refus("refus_hors_corpus")
    assert rendu.est_refus("refus_hors_contexte")
    assert rendu.est_refus("refus_invérifiable")
    assert not rendu.est_refus("répondu")
    assert not rendu.est_refus("erreur_runtime")


def test_montre_lien_officiel_seulement_sur_refus_orientables():
    assert rendu.montre_lien_officiel("refus_hors_corpus")
    assert rendu.montre_lien_officiel("refus_hors_contexte")
    # invérifiable = « reformuler / préciser », pas d'orientation source ; répondu/erreur non plus
    assert not rendu.montre_lien_officiel("refus_invérifiable")
    assert not rendu.montre_lien_officiel("répondu")
    assert not rendu.montre_lien_officiel("erreur_runtime")


def test_bloc_copie_contient_question_reponse_sources_date():
    rep = _rep(
        question="Quelles obligations d'information ?",
        texte="Le conseiller informe [L. 533-12 CMF].",
        citations=("L. 533-12 CMF",),
        disclaimer="Ne constitue pas un conseil juridique.",
        hits=(_hit("L. 533-12 CMF"),),
    )
    md = rendu.bloc_copie_markdown(rep, date_consultation="2026-06-07")
    assert "**Question** : Quelles obligations d'information ?" in md
    assert "Le conseiller informe [L. 533-12 CMF]." in md
    assert "- L. 533-12 CMF" in md
    assert "Ne constitue pas un conseil juridique." in md
    assert "Consulté le 2026-06-07" in md


def test_bloc_copie_sans_sources_sur_refus():
    rep = _rep(statut="refus_hors_corpus", texte="Je ne trouve pas…", citations=(), sources=(), hits=())
    md = rendu.bloc_copie_markdown(rep, date_consultation="2026-06-07")
    assert "**Sources**" not in md
    assert "Je ne trouve pas…" in md


def test_modele_repondu_complet():
    rep = _rep(
        statut="répondu", citations=("L. 533-12 CMF",), sources=("CMF",),
        disclaimer="Ne constitue pas un conseil juridique.", fraicheur="À jour au 2026.",
        hits=(_hit("L. 533-12 CMF"),),
    )
    m = rendu.modele_affichage(rep)
    assert m.genre == "répondu"
    assert len(m.cartes) == 1
    assert m.assise == "Réponse appuyée sur 1 article, 1 source."
    assert m.disclaimer == "Ne constitue pas un conseil juridique."
    assert m.fraicheur == "À jour au 2026."
    assert m.montre_lien_officiel is False


def test_modele_refus_hors_contexte():
    rep = _rep(statut="refus_hors_contexte", texte="Hors sujet.", citations=(), sources=(), hits=())
    m = rendu.modele_affichage(rep)
    assert m.genre == "refus_hors_contexte"
    assert m.cartes == ()
    assert m.assise == ""
    assert m.disclaimer == ""
    assert m.montre_lien_officiel is True


def test_modele_refus_inverifiable_pas_de_lien():
    rep = _rep(statut="refus_invérifiable", texte="Insourçable.", citations=(), sources=(), hits=())
    m = rendu.modele_affichage(rep)
    assert m.genre == "refus_invérifiable"
    assert m.montre_lien_officiel is False


def test_modele_erreur_runtime():
    m = rendu.modele_erreur_runtime("Incident technique.")
    assert m.genre == "erreur_runtime"
    assert m.texte == "Incident technique."
    assert m.cartes == ()
    assert m.assise == ""
    assert m.montre_lien_officiel is False


def test_facade_reexporte_les_symboles_publics():
    import ui
    for nom in (
        "CarteSource", "ModeleAffichage", "cartes_sources", "libelle_assise",
        "est_refus", "montre_lien_officiel", "bloc_copie_markdown",
        "modele_affichage", "modele_erreur_runtime", "nettoyer_texte_source", "textes",
    ):
        assert hasattr(ui, nom), nom


def test_nettoyer_strip_balises_html():
    sale = "Texte <p>avec</p> des <br/> balises résiduelles."
    assert rendu.nettoyer_texte_source(sale) == "Texte avec des balises résiduelles."


def test_nettoyer_desentite_et_espaces_insecables():
    #   = espace insécable,   = espace fine insécable (fréquente avant € en français)
    assert rendu.nettoyer_texte_source("1 500 € &amp; plus") == "1 500 € & plus"


def test_nettoyer_joint_les_retours_ligne_simples():
    assert rendu.nettoyer_texte_source("ligne un\nligne deux") == "ligne un ligne deux"


def test_nettoyer_preserve_les_paragraphes():
    assert rendu.nettoyer_texte_source("Para un.\n\nPara deux.") == "Para un.\n\nPara deux."


def test_nettoyer_collapse_espaces_et_lignes_multiples():
    assert rendu.nettoyer_texte_source("a    b\n\n\n\nc") == "a b\n\nc"


def test_cartes_nettoie_le_texte_integral():
    rep = _rep(citations=("L. 533-12 CMF",),
               hits=(_hit("L. 533-12 CMF", parent="Article.<br/>\n\nAlinéa  un\nsuite."),))
    carte = rendu.cartes_sources(rep)[0]
    assert "<" not in carte.texte_integral
    assert carte.texte_integral == "Article.\n\nAlinéa un suite."
