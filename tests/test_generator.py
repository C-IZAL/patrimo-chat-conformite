"""Tests offline du générateur : gate → génération ancrée → vérification → retry borné → refus.

Aucun réseau : un `Retriever` factice renvoie un `ResultatRecherche` scripté, un `ClientLLM` factice
renvoie des réponses scriptées (y compris des cas piégés : chiffre halluciné). On vérifie le flot de
contrôle complet, les deux types de refus DISTINCTS, le retry unique et borné, et les mentions FISC-2.
"""
from __future__ import annotations

from conformite_engine.generator import ClientLLM, Generator, ReponseConforme
from conformite_engine.retrieval import Hit, ResultatRecherche


def _hit(reference: str, source: str, texte: str) -> Hit:
    return Hit(
        reference=reference, source=source, score=0.8, texte=texte, parent_id="p",
        parent_reference=reference, parent_texte=texte, url="https://x", date_vigueur="2026-01-01",
    )


class FakeRetriever:
    def __init__(self, resultat: ResultatRecherche) -> None:
        self._resultat = resultat

    def rechercher(self, question: str, k: int = 5) -> ResultatRecherche:
        return self._resultat


class FakeClient(ClientLLM):
    def __init__(self, *reponses: str) -> None:
        self._reponses = list(reponses)
        self.prompts: list[tuple[str, str]] = []

    def completer(self, systeme: str, utilisateur: str) -> str:
        self.prompts.append((systeme, utilisateur))
        return self._reponses.pop(0)

    @property
    def appels(self) -> int:
        return len(self.prompts)


def _resultat(hits, *, refus=False, niveau="moyen"):
    return ResultatRecherche(
        question="q", refus=refus, niveau="refus" if refus else niveau,
        score_top1=0.0 if refus else 0.8, sources_concordantes=len(hits), hits=tuple(hits),
    )


def test_refus_hors_corpus_sans_appel_llm():
    client = FakeClient()  # ne doit jamais être appelé
    gen = Generator(FakeRetriever(_resultat([], refus=True)), client)
    rep = gen.repondre("comment résilier un bail commercial ?")
    assert rep.statut == "refus_hors_corpus"
    assert client.appels == 0
    assert rep.disclaimer == ""


def test_reponse_propre_cgi_disclaimer_et_fraicheur():
    hits = [_hit("CGI, art. 990 I", "CGI", "Il est appliqué un abattement de 152 500 euros par bénéficiaire.")]
    client = FakeClient("L'abattement est de 152 500 € par bénéficiaire [CGI, art. 990 I].")
    gen = Generator(FakeRetriever(_resultat(hits)), client)
    rep = gen.repondre("fiscalité assurance-vie ?")
    assert rep.statut == "répondu"
    assert client.appels == 1
    assert rep.retry_effectue is False
    assert rep.anomalies == ()
    assert "CGI, art. 990 I" in rep.citations
    assert "fiscal" in rep.disclaimer.lower()  # disclaimer étendu (CGI cité)
    assert "loi de finances" in rep.fraicheur.lower()


def test_retry_corrige_le_chiffre_hallucine():
    hits = [_hit("CGI, art. 990 I", "CGI", "abattement de 152 500 euros par bénéficiaire")]
    client = FakeClient(
        "L'abattement est de 999 999 € [CGI, art. 990 I].",  # chiffre halluciné
        "L'abattement est de 152 500 € [CGI, art. 990 I].",  # corrigé au retry
    )
    gen = Generator(FakeRetriever(_resultat(hits)), client)
    rep = gen.repondre("fiscalité assurance-vie ?")
    assert rep.statut == "répondu"
    assert client.appels == 2  # une génération + un retry
    assert rep.retry_effectue is True
    assert rep.anomalies == ()  # propre après correction
    # le prompt de retry nomme l'anomalie précise (le chiffre fautif)
    assert "999 999" in client.prompts[1][1]


def test_refus_inverifiable_apres_retry_borne():
    hits = [_hit("CGI, art. 990 I", "CGI", "abattement de 152 500 euros")]
    client = FakeClient(
        "L'abattement est de 999 999 € [CGI, art. 990 I].",
        "L'abattement est de 888 888 € [CGI, art. 990 I].",  # toujours faux après retry
    )
    gen = Generator(FakeRetriever(_resultat(hits)), client)
    rep = gen.repondre("fiscalité assurance-vie ?")
    assert rep.statut == "refus_invérifiable"
    assert client.appels == 2  # borné : une seule régénération, pas de boucle
    assert rep.retry_effectue is True
    assert len(rep.anomalies) >= 1  # anomalies finales loggées (métriques C4)


def test_deux_refus_sont_des_messages_distincts():
    hits = [_hit("CGI, art. 990 I", "CGI", "abattement de 152 500 euros")]
    hors = Generator(FakeRetriever(_resultat([], refus=True)), FakeClient()).repondre("x")
    inv = Generator(
        FakeRetriever(_resultat(hits)),
        FakeClient("999 999 € [CGI, art. 990 I]", "888 888 € [CGI, art. 990 I]"),
    ).repondre("y")
    assert hors.texte != inv.texte  # UX + debug : refus C2 ≠ refus C3


def test_declin_structure_refus_hors_contexte_sans_mentions():
    # contexte hors-sujet : le LLM émet le marqueur de déclin → refus distinct, AUCUNE mention
    hits = [_hit("CGI, art. 757 B", "CGI", "Régime des primes versées après 70 ans.")]
    client = FakeClient("HORS_CONTEXTE")
    gen = Generator(FakeRetriever(_resultat(hits)), client)
    rep = gen.repondre("quelle est la procédure de divorce ?")
    assert rep.statut == "refus_hors_contexte"
    assert client.appels == 1  # une génération, pas de retry
    assert rep.citations == ()
    assert rep.disclaimer == "" and rep.fraicheur == ""  # un déclin ne porte ni disclaimer ni fraîcheur
    assert rep.texte and "HORS_CONTEXTE" not in rep.texte  # message composé par le code, pas le marqueur


def test_refus_hors_contexte_distinct_du_hors_corpus():
    hits = [_hit("CGI, art. 757 B", "CGI", "x")]
    ctx = Generator(FakeRetriever(_resultat(hits)), FakeClient("HORS_CONTEXTE")).repondre("a")
    corpus = Generator(FakeRetriever(_resultat([], refus=True)), FakeClient()).repondre("b")
    assert ctx.statut == "refus_hors_contexte" and corpus.statut == "refus_hors_corpus"
    assert ctx.texte != corpus.texte  # messages distincts (UX + debug)


def test_disclaimer_standard_si_pas_cgi():
    hits = [_hit("L. 533-12 CMF", "CMF", "Le conseiller agit de manière honnête et loyale.")]
    client = FakeClient("Le conseiller agit de manière honnête et loyale [L. 533-12 CMF].")
    gen = Generator(FakeRetriever(_resultat(hits)), client)
    rep = gen.repondre("obligations du conseiller ?")
    assert rep.statut == "répondu"
    assert "fiscal" not in rep.disclaimer.lower()
    assert "loi de finances" not in rep.fraicheur.lower()
    assert "2026-05-30" in rep.fraicheur
