"""Tests offline du vérificateur de citations (couche 3 anti-hallucination, FISC-1).

Le vérificateur est purement déterministe (aucun réseau, aucun LLM) : il prend le texte d'une réponse
générée + le contexte (les `Hit` fournis au LLM) et détecte deux familles d'anomalies :
  - citation fantôme : une référence citée (entre crochets) absente du contexte ;
  - chiffre non sourcé : un montant / taux / durée affiché, absent du texte des articles cités.

Convention de citation (règle GEN-1) : le LLM cite en ligne entre crochets `[référence exacte]`.
"""
from __future__ import annotations

from conformite_engine.retrieval import Hit
from conformite_engine.verificateur import (
    VerificateurCitations,
    _nombres_du_texte,
    cle_reference,
)


def _hit(reference: str, source: str, texte: str, parent_texte: str | None = None) -> Hit:
    return Hit(
        reference=reference,
        source=source,
        score=0.9,
        texte=texte,
        parent_id="p-" + reference,
        parent_reference=reference,
        parent_texte=parent_texte if parent_texte is not None else texte,
        url="https://x",
        date_vigueur="2026-01-01",
    )


def _verif():
    return VerificateurCitations()


def test_nombres_du_texte_reconnait_les_lettres():
    nums = _nombres_du_texte("à huit ans pour les contrats ; après l'âge de soixante-dix ans ; quinze jours")
    assert {"8", "70", "15"} <= nums
    # « un/une » exclus (articles) et « pour cent » (= %) non lu comme 100
    sans = _nombres_du_texte("un contrat soumis à vingt pour cent")
    assert "1" not in sans and "100" not in sans and "20" in sans


def test_chiffre_en_lettres_dans_la_source_n_est_pas_fantome():
    # le texte légal écrit « huit ans » / « soixante-dix ans » ; la réponse dit « 8 ans » / « 70 ans »
    hits = [
        _hit("CGI, art. 125-0 A", "CGI", "Le taux de 7,5 % s'applique à huit ans pour les contrats."),
        _hit("CGI, art. 757 B", "CGI", "à raison des primes versées après l'âge de soixante-dix ans."),
    ]
    rapport = _verif().verifier(
        "Le seuil est de 8 ans [CGI, art. 125-0 A] ; le régime vise les primes après 70 ans [CGI, art. 757 B].",
        hits,
    )
    assert rapport.ok  # huit→8, soixante-dix→70 reconnus : aucun chiffre_non_source


def test_reponse_propre_sans_anomalie():
    hits = [
        _hit("L. 533-12, II CMF", "CMF", "Le conseiller agit de manière honnête et loyale."),
    ]
    texte = (
        "Le conseiller doit agir de manière honnête et loyale [L. 533-12, II CMF]."
    )
    rap = _verif().verifier(texte, hits)
    assert rap.ok
    assert rap.anomalies == ()
    assert rap.sources_citees == frozenset({"CMF"})


def test_citation_fantome():
    hits = [_hit("L. 533-12, II CMF", "CMF", "texte honnête et loyal")]
    texte = "Une obligation existe [L. 999-99 CMF]."  # article jamais fourni
    rap = _verif().verifier(texte, hits)
    assert any(a.type == "citation_fantome" for a in rap.anomalies)
    assert any("999-99" in a.fragment for a in rap.anomalies)


def test_crochet_non_citation_ignore():
    # un crochet qui ne parse PAS comme une référence (placeholder/gabarit) n'est pas un fantôme
    hits = [_hit("L. 533-12 CMF", "CMF", "Le conseiller agit de manière honnête et loyale.")]
    texte = "Le document doit porter la mention [Nom de l'entité] et l'avertissement [L. 533-12 CMF]."
    rap = _verif().verifier(texte, hits)
    assert rap.anomalies == ()  # le placeholder est ignoré, la vraie citation reste valide
    assert rap.sources_citees == frozenset({"CMF"})


def test_chiffre_non_source():
    hits = [_hit("CGI, art. 990 I", "CGI", "Les sommes dues sont soumises à un prélèvement.")]
    texte = "L'abattement est de 152 500 € [CGI, art. 990 I]."  # 152 500 absent du texte cité
    rap = _verif().verifier(texte, hits)
    assert any(a.type == "chiffre_non_source" for a in rap.anomalies)
    assert any("152" in a.fragment for a in rap.anomalies)


def test_chiffre_present_normalisation():
    # source écrit « 152 500 euros », réponse « 152 500 € » → même valeur, aucune anomalie
    hits = [
        _hit("CGI, art. 990 I", "CGI", "Il est appliqué un abattement de 152 500 euros par bénéficiaire.")
    ]
    texte = "Chaque bénéficiaire profite d'un abattement de 152 500 € [CGI, art. 990 I]."
    rap = _verif().verifier(texte, hits)
    assert rap.ok, rap.anomalies


def test_pourcentage_normalise():
    hits = [_hit("CGI, art. 200 A", "CGI", "Le taux du prélèvement forfaitaire est fixé à 12,8 %.")]
    texte = "Le taux applicable est de 12,8% [CGI, art. 200 A]."  # sans espace
    rap = _verif().verifier(texte, hits)
    assert rap.ok, rap.anomalies


def test_identifiant_article_pas_traite_comme_chiffre():
    # « L. 533-22-4 » mentionné en prose ne doit PAS être vu comme un chiffre à sourcer (masquage)
    hits = [_hit("L. 533-22-4 CMF", "CMF", "Le prestataire informe le client de manière appropriée.")]
    texte = "L'article L. 533-22-4 impose une information appropriée [L. 533-22-4 CMF]."
    rap = _verif().verifier(texte, hits)
    assert rap.ok, rap.anomalies


def test_duree_verifiee_date_calendaire_ignoree():
    # « 8 ans » est une durée → vérifiée (présente) ; « 2026 » est une date calendaire → hors périmètre
    hits = [
        _hit("CGI, art. 125-0 A", "CGI", "Au-delà de huit ans, soit 8 ans de détention, le régime s'applique.")
    ]
    texte = "Après 8 ans de détention, en 2026, le régime favorable s'applique [CGI, art. 125-0 A]."
    rap = _verif().verifier(texte, hits)
    assert rap.ok, rap.anomalies  # 8 trouvé ; 2026 (sans unité) non vérifié


def test_duree_hallucinee_detectee():
    hits = [_hit("CGI, art. 125-0 A", "CGI", "Au-delà de huit ans, soit 8 ans de détention.")]
    texte = "Le délai est de 15 ans [CGI, art. 125-0 A]."  # 15 absent
    rap = _verif().verifier(texte, hits)
    assert any(a.type == "chiffre_non_source" for a in rap.anomalies)


def test_sources_citees_mixte_pour_disclaimer():
    hits = [
        _hit("L. 533-12 CMF", "CMF", "honnête et loyal"),
        _hit("CGI, art. 990 I", "CGI", "prélèvement"),
    ]
    texte = "Obligation de loyauté [L. 533-12 CMF] et régime fiscal [CGI, art. 990 I]."
    rap = _verif().verifier(texte, hits)
    assert rap.sources_citees == frozenset({"CMF", "CGI"})


def test_cle_reference_plie_au_grain_article():
    # « L. 533-12, II CMF » et « L. 533-12 CMF » partagent la même clé (grain article)
    assert cle_reference("L. 533-12, II CMF") == cle_reference("L. 533-12 CMF")
    # familles distinctes → clés distinctes et non nulles
    cles = {
        cle_reference("L. 533-12 CMF"),
        cle_reference("CGI, art. 990 I"),
        cle_reference("Directive (UE) 2016/97, art. 20"),
        cle_reference("AMF DOC-2006-23, Q. 3"),
    }
    assert None not in cles
    assert len(cles) == 4
