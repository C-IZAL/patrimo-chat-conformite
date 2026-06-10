# Plan d'implémentation — Commit 5 : UI Streamlit chatbot

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construire la première interface du produit RAG — un chatbot Streamlit qui consomme la sortie du moteur (`ReponseConforme`) et la rend selon le design system V4, sans aucune logique métier dans l'UI.

**Architecture:** `app.py` mince (Streamlit) → pipeline moteur chargé une fois (`@st.cache_resource`) → `generator.repondre()` → `ReponseConforme`. Toute la projection sortie-moteur→affichage vit dans un package **pur** `ui/` (zéro Streamlit, zéro réseau, testé 100 % offline). Continuité stricte du découplage C1-C3.

**Tech Stack:** Python 3.12, Streamlit, `conformite_engine` (déjà livré), pytest (offline).

**Spec de référence :** `docs/cadrage-commit5-ui.md` (lire §5 états, §6 indicateur d'assise, §7 garde-fous, §9 décisions).

**Décisions verrouillées pour ce plan :** D1 = **indice d'assise descriptif neutre** (« appuyée sur N articles, M sources », pas de jugement ; `seuil_eleve` déprécié pour l'UI) · D2 = transcript stateless · D3 = branding inline (tenant YAML = C6) · D4 = lien officiel **générique** en chrome UI hors réponse LLM · D5 = cartes = articles **cités** · D6 = k=5 · D7 = `app.py` mince + `ui/` pur. **Note :** D1 reste *à confirmer cowork* ; si la variante « 2 niveaux corroboration » est retenue, seule la Task 5 (`libelle_assise`) change.

**Convention de commit (workflow session) :** présenter `git status` + `git diff` à Corentin AVANT chaque `git commit` ; `rm -f .git/index.lock` juste avant ; terminer chaque message par `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`. `.streamlit/`, `app.py`, `ui/` sont committés ; jamais `.env`, `chroma/`, `data/raw/`, `data/eval_cache/`.

---

## Structure des fichiers

| Fichier | Rôle |
|---|---|
| `requirements.txt` (modif) | ajout de `streamlit` (pin complet via `pip freeze`) |
| `.streamlit/config.toml` (création) | thème — tokens PATRIMO V3 « Bleu & acier » |
| `ui/__init__.py` (création) | façade pure : ré-exporte les symboles de rendu + `__all__` |
| `ui/textes.py` (création) | toutes les chaînes d'interface (branding inline, suggestions, messages d'état) |
| `ui/rendu.py` (création) | fonctions PURES : `ReponseConforme` → `ModeleAffichage` + `CarteSource` + bloc copie |
| `app.py` (création) | UI Streamlit mince (init cache, fail-fast, transcript, projection du modèle) |
| `tests/test_ui_textes.py` (création) | invariants des chaînes (pas d'emoji, 5 suggestions, lien générique) |
| `tests/test_ui_rendu.py` (création) | tests offline des fonctions pures de rendu |
| `tests/test_streamlit_config.py` (création) | garde-fou : les 4 tokens V3 présents dans `config.toml` |
| `CLAUDE.md` (modif) | layout, commandes, roadmap C5 ✅, note indice d'assise / `seuil_eleve` déprécié |

`app.py` n'a **pas** de test automatisé (continuité C1-C3, pattern `ui-validation-before-commit`) : revue visuelle locale `streamlit run app.py` avant commit. Toute la logique testable est dans `ui/`.

---

## Task 1 : Dépendance Streamlit (pin complet)

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1: Installer Streamlit dans le venv**

Run: `.venv/bin/pip install streamlit`
Expected: installation OK (tire pandas, pillow, pyarrow, altair… c'est attendu).

- [ ] **Step 2: Vérifier l'import**

Run: `.venv/bin/python -c "import streamlit as st; print(st.__version__)"`
Expected: un numéro de version s'affiche (ex. `1.5x.x`), pas d'erreur.

- [ ] **Step 3: Re-figer le pin complet**

Run: `.venv/bin/pip freeze > requirements.txt`
Expected: `requirements.txt` contient maintenant `streamlit==…` + ses dépendances transitives.

- [ ] **Step 4: La suite offline reste verte (rien cassé par les nouvelles deps)**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS (146 tests verts comme avant).

- [ ] **Step 5: Commit**

```bash
rm -f .git/index.lock
git add requirements.txt
git commit -m "build(ui): ajouter Streamlit (pin complet) pour le commit 5

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2 : Thème `.streamlit/config.toml` (palette V3)

**Files:**
- Create: `.streamlit/config.toml`
- Test: `tests/test_streamlit_config.py`

- [ ] **Step 1: Écrire le test qui échoue**

```python
# tests/test_streamlit_config.py
"""Garde-fou : le thème de l'UI reste sur les tokens PATRIMO V3 « Bleu & acier »."""
from __future__ import annotations

import tomllib
from pathlib import Path

_CONFIG = Path(__file__).resolve().parent.parent / ".streamlit" / "config.toml"

_TOKENS_V3 = {
    "primaryColor": "#023E7D",
    "backgroundColor": "#F4F6F9",
    "secondaryBackgroundColor": "#E7ECF2",
    "textColor": "#001233",
}


def test_config_toml_porte_les_tokens_v3():
    theme = tomllib.loads(_CONFIG.read_text(encoding="utf-8"))["theme"]
    for cle, valeur in _TOKENS_V3.items():
        assert theme[cle] == valeur, (cle, theme.get(cle))
```

- [ ] **Step 2: Lancer le test, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_streamlit_config.py -q`
Expected: FAIL (`FileNotFoundError` : `.streamlit/config.toml` absent).

- [ ] **Step 3: Créer le fichier de thème**

```toml
# .streamlit/config.toml
[theme]
primaryColor = "#023E7D"
backgroundColor = "#F4F6F9"
secondaryBackgroundColor = "#E7ECF2"
textColor = "#001233"
```

- [ ] **Step 4: Lancer le test, vérifier le vert**

Run: `.venv/bin/python -m pytest tests/test_streamlit_config.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
rm -f .git/index.lock
git add .streamlit/config.toml tests/test_streamlit_config.py
git commit -m "feat(ui): thème Streamlit aux tokens PATRIMO V3

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3 : `ui/textes.py` — chaînes d'interface

**Files:**
- Create: `ui/textes.py`
- Create: `ui/__init__.py` (provisoire, complété en Task 9)
- Test: `tests/test_ui_textes.py`

- [ ] **Step 1: Écrire le test qui échoue**

```python
# tests/test_ui_textes.py
"""Invariants des chaînes d'interface (design system V4 : pas d'emoji, lien officiel générique)."""
from __future__ import annotations

import re

from ui import textes

# Plages d'emoji courantes (emoticônes, symboles, pictogrammes, drapeaux, divers).
_EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\U00002190-\U000021FF\U00002B00-\U00002BFF]"
)


def _toutes_les_chaines():
    for nom in dir(textes):
        if nom.startswith("_"):
            continue
        val = getattr(textes, nom)
        if isinstance(val, str):
            yield nom, val
        elif isinstance(val, tuple):
            for i, item in enumerate(val):
                if isinstance(item, str):
                    yield f"{nom}[{i}]", item


def test_aucun_emoji_dans_les_chaines_ui():
    fautifs = [nom for nom, val in _toutes_les_chaines() if _EMOJI.search(val)]
    assert not fautifs, f"emoji interdit (invariant V4) dans : {fautifs}"


def test_cinq_suggestions_non_vides():
    assert len(textes.SUGGESTIONS) == 5
    assert all(q.strip().endswith("?") for q in textes.SUGGESTIONS)


def test_lien_officiel_generique():
    assert textes.LIEN_OFFICIEL_URL.startswith("https://")
    assert "legifrance" in textes.LIEN_OFFICIEL_URL.lower()


def test_disclaimer_produit_prudentiel():
    assert "ne constitue pas un conseil juridique" in textes.DISCLAIMER_PRODUIT
```

- [ ] **Step 2: Lancer le test, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_ui_textes.py -q`
Expected: FAIL (`ModuleNotFoundError: No module named 'ui'`).

- [ ] **Step 3: Créer `ui/textes.py` et un `ui/__init__.py` minimal**

```python
# ui/textes.py
"""Chaînes d'interface du chatbot (commit 5).

Toutes les chaînes AFFICHÉES vivent ici, séparées de la logique de rendu pure (`ui/rendu.py`) et de
`app.py`. Branding PATRIMO inline au commit 5 ; il passera dans `tenants/<slug>.yaml` au commit 6.
Invariants V4 : pas d'emoji, ton sobre.
"""
from __future__ import annotations

TITRE = "PATRIMO Chat Conformité"
BASELINE = "Assistant réglementaire CGP — réponses sourcées, ou « je ne sais pas »."
INDICE_STATELESS = (
    "Chaque question est traitée indépendamment : l'assistant ne mémorise pas les échanges précédents."
)

# 5 questions de démarrage (suggestion-first) — in-scope éprouvées (cf. retrieval._QUESTIONS_SCOPE).
SUGGESTIONS = (
    "Quelle est la fiscalité d'un rachat sur un contrat d'assurance-vie de plus de huit ans ?",
    "À quelles conditions s'applique l'exonération Dutreil sur la transmission de titres de société ?",
    "Quels actifs entrent dans l'assiette de l'impôt sur la fortune immobilière ?",
    "Quelles obligations d'information un conseiller en investissements financiers doit-il respecter ?",
    "Un prestataire de services d'investissement peut-il percevoir des rétrocessions de commissions ?",
)

PLACEHOLDER_SAISIE = "Posez votre question réglementaire…"
TITRE_SOURCES = "Sources"

# Disclaimer PRODUIT gravé (toujours présent en pied de page), distinct du disclaimer MÉTIER composé
# par mentions.py et porté dans ReponseConforme.disclaimer.
DISCLAIMER_PRODUIT = (
    "Cet assistant est un outil d'aide à la recherche. Il ne constitue pas un conseil juridique. "
    "Vérifiez auprès des textes officiels avant toute décision réglementaire."
)

# Orientation + lien officiel GÉNÉRIQUE proposés en chrome UI sur les refus orientables (D4 — hors
# réponse LLM ; ne prétend PAS pointer l'article exact).
ORIENTATION_REFUS = "Vous pouvez reformuler votre question, ou consulter une source officielle."
LIEN_OFFICIEL_LIBELLE = "Consulter Légifrance ou le site de l'AMF"
LIEN_OFFICIEL_URL = "https://www.legifrance.gouv.fr"
LIEN_SOURCE_LIBELLE = "Voir le texte officiel"

# État erreur runtime — incident technique, JAMAIS présenté comme un « je ne sais pas ».
MSG_ERREUR_RUNTIME = (
    "Un incident technique empêche de répondre pour le moment (service indisponible). "
    "Votre question n'a pas pu être traitée. Merci de réessayer dans quelques instants."
)

# Fail-fast init.
MSG_CLE_MANQUANTE = "Configuration incomplète : {detail}"
MSG_STORE_VIDE = (
    "Le corpus indexé est introuvable ou vide (dossier chroma/). Lancez l'indexation "
    "(python -m conformite_engine.ingestion.reindex --all) avant de démarrer l'interface."
)
```

```python
# ui/__init__.py  (minimal — complété en Task 9)
from . import textes

__all__ = ["textes"]
```

- [ ] **Step 4: Lancer le test, vérifier le vert**

Run: `.venv/bin/python -m pytest tests/test_ui_textes.py -q`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
rm -f .git/index.lock
git add ui/textes.py ui/__init__.py tests/test_ui_textes.py
git commit -m "feat(ui): chaînes d'interface (branding inline, suggestions, états)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4 : `ui/rendu.py` — `CarteSource` + `cartes_sources`

**Files:**
- Create: `ui/rendu.py`
- Test: `tests/test_ui_rendu.py`

- [ ] **Step 1: Écrire le test qui échoue**

```python
# tests/test_ui_rendu.py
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
```

- [ ] **Step 2: Lancer le test, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_ui_rendu.py -q`
Expected: FAIL (`AttributeError: module 'ui' has no attribute 'rendu'` ou `ModuleNotFoundError`).

- [ ] **Step 3: Créer `ui/rendu.py` (dataclasses + `cartes_sources`)**

```python
# ui/rendu.py
"""Projection PURE de la sortie moteur (`ReponseConforme`) vers un modèle d'affichage (commit 5).

Aucun Streamlit, aucun réseau → testable 100 % offline. `app.py` ne fait que projeter ce modèle dans
des widgets. L'UI ne porte AUCUNE logique métier : refus, vérification et mentions sont déjà décidés
par le moteur et lus depuis `ReponseConforme`. Voir docs/cadrage-commit5-ui.md.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from conformite_engine import Hit, ReponseConforme, cle_reference

GenreAffichage = Literal[
    "répondu", "refus_hors_corpus", "refus_hors_contexte", "refus_invérifiable", "erreur_runtime"
]

_EXTRAIT_MAX = 320  # caractères de l'extrait court (le texte intégral va dans l'expander)


@dataclass(frozen=True)
class CarteSource:
    reference: str
    source: str
    extrait: str          # court, affiché replié
    texte_integral: str   # complet (article parent), affiché dans l'expander
    url: str


def _tronquer(texte: str, limite: int = _EXTRAIT_MAX) -> str:
    texte = " ".join((texte or "").split())
    return texte if len(texte) <= limite else texte[:limite].rstrip() + "…"


def cartes_sources(rep: ReponseConforme) -> tuple[CarteSource, ...]:
    """Une carte par article RÉELLEMENT CITÉ (pas par hit brut), dédoublonnée au grain article.

    Les citations (`rep.citations`) sont ⊆ contexte (garanti par le vérificateur). On résout chaque
    citation vers le hit du même article (clé `cle_reference`) pour l'extrait, le texte intégral et l'URL.
    """
    par_cle: dict[str, Hit] = {}
    for h in rep.hits:
        cle = cle_reference(h.reference)
        if cle and cle not in par_cle:
            par_cle[cle] = h
    cartes: list[CarteSource] = []
    vues: set[str] = set()
    for ref in rep.citations:
        cle = cle_reference(ref)
        if not cle or cle in vues:
            continue
        h = par_cle.get(cle)
        if h is None:
            continue
        vues.add(cle)
        cartes.append(CarteSource(
            reference=ref,
            source=h.source,
            extrait=_tronquer(h.texte or h.parent_texte),
            texte_integral=h.parent_texte or h.texte,
            url=h.url,
        ))
    return tuple(cartes)
```

- [ ] **Step 4: Lancer le test, vérifier le vert**

Run: `.venv/bin/python -m pytest tests/test_ui_rendu.py -q`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
rm -f .git/index.lock
git add ui/rendu.py tests/test_ui_rendu.py
git commit -m "feat(ui): cartes sources (articles cités, dédoublonnées au grain article)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5 : `libelle_assise` — indice d'assise descriptif neutre (D1)

**Files:**
- Modify: `ui/rendu.py`
- Test: `tests/test_ui_rendu.py`

- [ ] **Step 1: Ajouter les tests qui échouent**

```python
# tests/test_ui_rendu.py  (ajouter)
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
```

- [ ] **Step 2: Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_ui_rendu.py -k assise -q`
Expected: FAIL (`AttributeError: module 'ui.rendu' has no attribute 'libelle_assise'`).

- [ ] **Step 3: Implémenter `libelle_assise`**

```python
# ui/rendu.py  (ajouter après cartes_sources)
def libelle_assise(rep: ReponseConforme) -> str:
    """Indice d'ASSISE factuel et NEUTRE (D1 — descriptif, sans jugement de valeur).

    Décrit l'appui observable de la réponse : nb d'articles cités distincts + nb de familles de source.
    Aucun mot « confiance », aucun badge de valeur — le signal reranker ne porte pas un jugement fiable
    (voir docs/cadrage-commit5-ui.md §6). Si la variante « 2 niveaux corroboration » est confirmée par
    la revue, c'est l'UNIQUE fonction à modifier.
    """
    n_articles = len({c for c in (cle_reference(r) for r in rep.citations) if c})
    n_sources = len(rep.sources)
    art = "article" if n_articles <= 1 else "articles"
    src = "source" if n_sources <= 1 else "sources"
    return f"Réponse appuyée sur {n_articles} {art}, {n_sources} {src}."
```

- [ ] **Step 4: Lancer, vérifier le vert**

Run: `.venv/bin/python -m pytest tests/test_ui_rendu.py -k assise -q`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
rm -f .git/index.lock
git add ui/rendu.py tests/test_ui_rendu.py
git commit -m "feat(ui): indice d'assise descriptif neutre (D1, seuil_eleve non utilisé)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 6 : `est_refus` + `montre_lien_officiel`

**Files:**
- Modify: `ui/rendu.py`
- Test: `tests/test_ui_rendu.py`

- [ ] **Step 1: Ajouter les tests qui échouent**

```python
# tests/test_ui_rendu.py  (ajouter)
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
```

- [ ] **Step 2: Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_ui_rendu.py -k "refus or lien" -q`
Expected: FAIL (attributs absents).

- [ ] **Step 3: Implémenter**

```python
# ui/rendu.py  (ajouter)
_REFUS = frozenset({"refus_hors_corpus", "refus_hors_contexte", "refus_invérifiable"})
_REFUS_ORIENTABLES = frozenset({"refus_hors_corpus", "refus_hors_contexte"})


def est_refus(statut: str) -> bool:
    return statut in _REFUS


def montre_lien_officiel(genre: str) -> bool:
    """Lien officiel générique seulement quand orienter a du sens : rien de pertinent (hors_corpus) ou
    hors-sujet (hors_contexte). Pas sur `refus_invérifiable` (reformuler/préciser) ni en cas d'erreur."""
    return genre in _REFUS_ORIENTABLES
```

- [ ] **Step 4: Lancer, vérifier le vert**

Run: `.venv/bin/python -m pytest tests/test_ui_rendu.py -k "refus or lien" -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
rm -f .git/index.lock
git add ui/rendu.py tests/test_ui_rendu.py
git commit -m "feat(ui): discrimination des états de refus + orientation officielle ciblée

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 7 : `bloc_copie_markdown`

**Files:**
- Modify: `ui/rendu.py`
- Test: `tests/test_ui_rendu.py`

- [ ] **Step 1: Ajouter les tests qui échouent**

```python
# tests/test_ui_rendu.py  (ajouter)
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
```

- [ ] **Step 2: Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_ui_rendu.py -k copie -q`
Expected: FAIL (`bloc_copie_markdown` absent).

- [ ] **Step 3: Implémenter**

```python
# ui/rendu.py  (ajouter)
def bloc_copie_markdown(rep: ReponseConforme, date_consultation: str) -> str:
    """Bloc Markdown prêt à coller dans un dossier (question + réponse + sources + mentions + date).

    `date_consultation` est passé en argument (pas de `datetime.now()` interne) → fonction PURE testable.
    """
    lignes = [f"**Question** : {rep.question}", "", f"**Réponse** : {rep.texte}"]
    if rep.citations:
        lignes += ["", "**Sources** :", *[f"- {ref}" for ref in rep.citations]]
    if rep.disclaimer:
        lignes += ["", f"_{rep.disclaimer}_"]
    if rep.fraicheur:
        lignes.append(f"_{rep.fraicheur}_")
    lignes += ["", f"_Consulté le {date_consultation} — PATRIMO Chat Conformité._"]
    return "\n".join(lignes)
```

- [ ] **Step 4: Lancer, vérifier le vert**

Run: `.venv/bin/python -m pytest tests/test_ui_rendu.py -k copie -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
rm -f .git/index.lock
git add ui/rendu.py tests/test_ui_rendu.py
git commit -m "feat(ui): bloc de copie Markdown (question + réponse + sources + date)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 8 : `ModeleAffichage` + `modele_affichage` + `modele_erreur_runtime`

**Files:**
- Modify: `ui/rendu.py`
- Test: `tests/test_ui_rendu.py`

- [ ] **Step 1: Ajouter les tests qui échouent**

```python
# tests/test_ui_rendu.py  (ajouter)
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
```

- [ ] **Step 2: Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_ui_rendu.py -k modele -q`
Expected: FAIL (`ModeleAffichage` / `modele_affichage` absents).

- [ ] **Step 3: Implémenter**

```python
# ui/rendu.py  (ajouter — placer la dataclass près de CarteSource si préféré)
@dataclass(frozen=True)
class ModeleAffichage:
    genre: GenreAffichage
    texte: str
    cartes: tuple[CarteSource, ...]
    assise: str            # "" si refus / erreur
    disclaimer: str        # "" si refus / erreur
    fraicheur: str         # "" si refus / erreur
    montre_lien_officiel: bool


def modele_affichage(rep: ReponseConforme) -> ModeleAffichage:
    """Modèle d'affichage unique consommé par app.py. Aucune décision métier ici : on PROJETTE."""
    if rep.statut == "répondu":
        return ModeleAffichage(
            genre="répondu",
            texte=rep.texte,
            cartes=cartes_sources(rep),
            assise=libelle_assise(rep),
            disclaimer=rep.disclaimer,
            fraicheur=rep.fraicheur,
            montre_lien_officiel=False,
        )
    return ModeleAffichage(
        genre=rep.statut,
        texte=rep.texte,
        cartes=(),
        assise="",
        disclaimer="",
        fraicheur="",
        montre_lien_officiel=montre_lien_officiel(rep.statut),
    )


def modele_erreur_runtime(message: str) -> ModeleAffichage:
    """Modèle pour un incident technique (le moteur a LEVÉ, pas rendu de ReponseConforme).
    Distinct d'un refus : ne jamais afficher « je ne sais pas » sur une erreur."""
    return ModeleAffichage(
        genre="erreur_runtime", texte=message, cartes=(), assise="",
        disclaimer="", fraicheur="", montre_lien_officiel=False,
    )
```

- [ ] **Step 4: Lancer, vérifier le vert (tout le module)**

Run: `.venv/bin/python -m pytest tests/test_ui_rendu.py -q`
Expected: PASS (l'ensemble des tests de rendu).

- [ ] **Step 5: Commit**

```bash
rm -f .git/index.lock
git add ui/rendu.py tests/test_ui_rendu.py
git commit -m "feat(ui): modèle d'affichage unifié (4 statuts moteur + erreur runtime)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 9 : Façade `ui/__init__.py`

**Files:**
- Modify: `ui/__init__.py`
- Test: `tests/test_ui_rendu.py`

- [ ] **Step 1: Ajouter le test qui échoue**

```python
# tests/test_ui_rendu.py  (ajouter en tête des imports si besoin)
def test_facade_reexporte_les_symboles_publics():
    import ui
    for nom in (
        "CarteSource", "ModeleAffichage", "cartes_sources", "libelle_assise",
        "est_refus", "montre_lien_officiel", "bloc_copie_markdown",
        "modele_affichage", "modele_erreur_runtime", "textes",
    ):
        assert hasattr(ui, nom), nom
```

- [ ] **Step 2: Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_ui_rendu.py -k facade -q`
Expected: FAIL (façade minimale n'expose que `textes`).

- [ ] **Step 3: Compléter la façade**

```python
# ui/__init__.py
"""Couche de présentation du chatbot (commit 5) — façade pure.

Ré-exporte les fonctions/données de rendu PURES (testables offline). `app.py` importe d'ici. La couche
UI dépend du moteur (`conformite_engine`) ; le moteur, lui, ignore l'UI (reste agnostique de la présentation).
"""
from . import textes
from .rendu import (
    CarteSource,
    ModeleAffichage,
    bloc_copie_markdown,
    cartes_sources,
    est_refus,
    libelle_assise,
    modele_affichage,
    modele_erreur_runtime,
    montre_lien_officiel,
)

__all__ = [
    "CarteSource",
    "ModeleAffichage",
    "bloc_copie_markdown",
    "cartes_sources",
    "est_refus",
    "libelle_assise",
    "modele_affichage",
    "modele_erreur_runtime",
    "montre_lien_officiel",
    "textes",
]
```

- [ ] **Step 4: Lancer toute la suite, vérifier le vert**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS (146 + nouveaux tests UI, 100 % offline).

- [ ] **Step 5: Commit**

```bash
rm -f .git/index.lock
git add ui/__init__.py tests/test_ui_rendu.py
git commit -m "feat(ui): façade pure du package ui

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 10 : `app.py` — UI Streamlit mince (validation visuelle, pas de test auto)

**Files:**
- Create: `app.py`

> Pas de test automatisé (pattern C1-C3 `ui-validation-before-commit`). Toute la logique testable est
> déjà dans `ui/`. `app.py` ne fait que : init cachée, fail-fast, transcript, projection du `ModeleAffichage`.
> **STOP avant commit** : lancer `streamlit run app.py` et faire valider visuellement par Corentin.

- [ ] **Step 1: Écrire `app.py`**

```python
# app.py
"""Interface Streamlit — PATRIMO Chat Conformité (commit 5).

UI MINCE : elle consomme `ReponseConforme` du moteur et projette le `ModeleAffichage` (package `ui`).
ZÉRO logique métier ici (refus, vérification, mentions, confiance sont décidés par le moteur).

Garde-fous : secrets via os.environ (SEC-1, jamais st.secrets) · pas d'unsafe_allow_html sur la sortie
LLM (anti-XSS ; réservé au CSS statique) · aucun stockage des questions (transcript en session volatile,
RGPD) · disclaimer produit gravé en pied · pas d'emoji, pas d'animation (invariants V4).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import streamlit as st

from conformite_engine import CleApiManquante, get_anthropic_key, get_voyage_key, get_generator
from conformite_engine.ingestion.embedder import get_embedder
from conformite_engine.ingestion.indexer import Indexer
from conformite_engine.ingestion.reranker import get_reranker
from conformite_engine.retrieval import Retriever
import ui
from ui import textes

_CHROMA = str(Path(__file__).resolve().parent / "chroma")

st.set_page_config(page_title=textes.TITRE, layout="centered")

# CSS STATIQUE uniquement (contrôlé par nous) — bulles V4, alignement, monospace des références.
st.markdown(
    """
    <style>
      .main .block-container { max-width: 820px; padding-top: 2.5rem; padding-bottom: 5rem; }
      [data-testid="stChatMessage"] { margin-bottom: 1.6rem; }
      /* bulle utilisateur alignée à droite, fond Surface */
      .stChatMessage:has([data-testid="stChatMessageAvatarUser"]) {
        background: #E7ECF2; border-radius: 12px 12px 2px 12px; flex-direction: row-reverse;
      }
      /* bulle assistant : fond Brume, bord fin Bleu Patrimo */
      .stChatMessage:has([data-testid="stChatMessageAvatarAssistant"]) {
        background: #F4F6F9; border: 1px solid #023E7D; border-radius: 12px 12px 12px 2px;
      }
      code, kbd { font-size: 0.92em; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner=False)
def _charger_generateur():
    """Pipeline moteur chargé UNE seule fois (embedder Voyage + Chroma + reranker + générateur)."""
    indexer = Indexer(get_embedder(), chroma_dir=_CHROMA)
    generateur = get_generator(Retriever(indexer, get_reranker()))
    return generateur, indexer.compter()


# ── Fail-fast : clés + corpus, AVANT toute saisie ──────────────────────────────
try:
    get_voyage_key()
    get_anthropic_key()
except CleApiManquante as exc:
    st.error(textes.MSG_CLE_MANQUANTE.format(detail=exc))
    st.stop()

try:
    generateur, nb_chunks = _charger_generateur()
except Exception as exc:  # store illisible / dépendance manquante → message clair, pas de stacktrace
    st.error(f"{textes.MSG_STORE_VIDE}\n\n({exc})")
    st.stop()
if nb_chunks == 0:
    st.error(textes.MSG_STORE_VIDE)
    st.stop()


# ── En-tête ────────────────────────────────────────────────────────────────────
st.title(textes.TITRE)
st.caption(textes.BASELINE)
st.caption(textes.INDICE_STATELESS)
st.divider()

if "echanges" not in st.session_state:
    st.session_state.echanges = []  # liste de dicts {question, modele, copie}


# ── Rendu d'un échange (projection du ModeleAffichage) ──────────────────────────
def _rendre_assistant(modele: ui.ModeleAffichage, copie: str) -> None:
    with st.chat_message("assistant"):
        if modele.genre == "erreur_runtime":
            st.warning(modele.texte)
            return
        if modele.genre != "répondu":  # un des trois refus
            st.info(modele.texte)
            if modele.montre_lien_officiel:
                st.caption(textes.ORIENTATION_REFUS)
                st.link_button(textes.LIEN_OFFICIEL_LIBELLE, textes.LIEN_OFFICIEL_URL)
            return
        # répondu : synthèse → sources → assise → mentions → copie
        st.markdown(modele.texte)  # sortie LLM : st.markdown SANS unsafe_allow_html (anti-XSS)
        if modele.cartes:
            st.markdown(f"**{textes.TITRE_SOURCES}**")
            for c in modele.cartes:
                with st.expander(f"{c.reference} · {c.source}"):
                    st.markdown(c.texte_integral or c.extrait)
                    if c.url:
                        st.link_button(textes.LIEN_SOURCE_LIBELLE, c.url)
        st.caption(modele.assise)
        if modele.disclaimer:
            st.caption(modele.disclaimer)
        if modele.fraicheur:
            st.caption(modele.fraicheur)
        st.code(copie, language="markdown")  # st.code → bouton « copier » natif


def _rendre_echange(echange: dict) -> None:
    with st.chat_message("user"):
        st.markdown(echange["question"])
    _rendre_assistant(echange["modele"], echange["copie"])


# ── Suggestions (état vide) ─────────────────────────────────────────────────────
question_en_attente: str | None = None
if not st.session_state.echanges:
    st.markdown("**Pour démarrer**")
    for i, suggestion in enumerate(textes.SUGGESTIONS):
        if st.button(suggestion, key=f"sugg-{i}", use_container_width=True):
            question_en_attente = suggestion

# ── Transcript ──────────────────────────────────────────────────────────────────
for echange in st.session_state.echanges:
    _rendre_echange(echange)

# ── Saisie ──────────────────────────────────────────────────────────────────────
saisie = st.chat_input(textes.PLACEHOLDER_SAISIE)
if saisie:
    question_en_attente = saisie


# ── Traitement d'une nouvelle question ──────────────────────────────────────────
if question_en_attente:
    with st.chat_message("user"):
        st.markdown(question_en_attente)
    with st.chat_message("assistant"), st.spinner("Recherche dans le corpus réglementaire…"):
        try:
            rep = generateur.repondre(question_en_attente, k=5)
            modele = ui.modele_affichage(rep)
            copie = ui.bloc_copie_markdown(rep, date_consultation=date.today().isoformat())
        except Exception:  # incident technique : état dédié, jamais un « je ne sais pas »
            modele = ui.modele_erreur_runtime(textes.MSG_ERREUR_RUNTIME)
            copie = ""
    st.session_state.echanges.append(
        {"question": question_en_attente, "modele": modele, "copie": copie}
    )
    st.rerun()


# ── Pied de page : disclaimer PRODUIT gravé (toujours présent) ──────────────────
st.divider()
st.caption(textes.DISCLAIMER_PRODUIT)
```

- [ ] **Step 2: Vérifier que l'app démarre (smoke d'import + lint d'exécution)**

Run: `.venv/bin/python -c "import ast; ast.parse(open('app.py').read()); print('app.py OK')"`
Expected: `app.py OK` (pas d'erreur de syntaxe). (L'exécution réelle se fait à l'étape 3.)

- [ ] **Step 3: Validation visuelle locale (STOP — revue Corentin avant commit)**

Run: `.venv/bin/streamlit run app.py`
Vérifier dans le navigateur (`http://localhost:8501`) :
- en-tête + micro-indice stateless + 5 suggestions cliquables ;
- une question in-scope (ex. suggestion CIF) → bulle assistant : synthèse, cartes sources expandables avec lien, ligne d'assise « appuyée sur N articles, M sources », disclaimer/fraîcheur si fiscal, bouton copier (`st.code`) ;
- une question hors-corpus (ex. « Comment résilier un bail commercial ? ») → bulle grisée « je ne sais pas » + lien officiel générique ;
- bulles user à droite / assistant à gauche, pas d'emoji, pas d'animation ;
- disclaimer produit en pied.
**Attendre le feu vert de Corentin.**

- [ ] **Step 4: La suite offline reste verte**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit (après validation visuelle)**

```bash
rm -f .git/index.lock
git add app.py
git commit -m "feat(ui): chatbot Streamlit (transcript, sources, assise, refus distincts, erreur runtime)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 11 : Documentation — `CLAUDE.md`

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Layout — ajouter l'UI**

Sous le bloc ` ``` ` du layout, ajouter après la ligne `conftest.py … rootdir pytest` :

```
app.py                             # UI Streamlit mince (commit 5) — consomme ReponseConforme, zéro métier
ui/                                # couche présentation PURE (testable offline) — dépend du moteur, jamais l'inverse
  textes.py                        # chaînes d'interface (branding inline C5 → tenant YAML C6)
  rendu.py                         # ReponseConforme → ModeleAffichage + CarteSource + bloc copie (pur)
.streamlit/config.toml             # thème — tokens PATRIMO V3 « Bleu & acier »
```

- [ ] **Step 2: Commandes — ajouter le lancement UI**

Dans la section `## Commandes`, après le bloc smoke génération, ajouter :

```bash
# UI Streamlit (commit 5) — nécessite VOYAGE + ANTHROPIC + un store chroma/ indexé
streamlit run app.py                                      # http://localhost:8501
```

- [ ] **Step 3: Roadmap — passer le commit 5 à fait**

Remplacer la ligne `5. UI Streamlit chatbot (design system V4 conversationnel).` par :

```
5. **UI Streamlit chatbot** ✅ `app.py` mince + package `ui/` PUR (rendu testable offline) + thème V3.
   Transcript **stateless** (le moteur est sans état), 5 suggestions, cartes des articles **cités**
   (expandables), bouton copier (`st.code`), disclaimer produit gravé. Les 4 statuts moteur rendus
   distinctement + un état **erreur runtime** (incident technique ≠ « je ne sais pas »). **Indicateur
   de confiance reconçu** : descriptif NEUTRE « appuyée sur N articles, M sources » — le score reranker
   ne sépare pas les 3 niveaux annotés (39 % d'accord, plages chevauchantes, médianes inversées ; cf.
   docs/cadrage-commit5-ui.md §6) → `RETRIEVAL_SEUIL_ELEVE` **déprécié** (non utilisé par l'UI).
```

- [ ] **Step 4: RET-1 — noter la dépréciation de seuil_eleve**

Dans la règle **RET-1**, remplacer la fin `seuil_eleve (0.70) non calibré → confiance fine = tâche C5.` par :

```
`seuil_eleve` (0.70) **déprécié au C5** : la confiance fine à 3 niveaux n'est pas tenable (le signal ne
sépare pas) → l'UI affiche un indice d'ASSISE descriptif neutre fondé sur le décompte d'articles/sources
cités, pas un badge de valeur.
```

- [ ] **Step 5: Commit**

```bash
rm -f .git/index.lock
git add CLAUDE.md
git commit -m "docs(ui): CLAUDE.md — layout UI, commande streamlit, roadmap C5, seuil_eleve déprécié

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 12 : Vérification finale

**Files:** aucun (contrôle).

- [ ] **Step 1: Suite complète offline verte**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS, 100 % offline (aucun appel réseau, aucune clé requise).

- [ ] **Step 2: Confirmer qu'aucun artefact ignoré n'est suivi**

Run: `git status --porcelain`
Expected: arbre propre ; ni `.env`, ni `chroma/`, ni `data/eval_cache/`, ni `__pycache__/` listés.

- [ ] **Step 3: Récapituler les commits du C5**

Run: `git log --oneline -8`
Expected: les commits build(ui)/feat(ui)/docs(ui) du commit 5 dans l'ordre.

- [ ] **Step 4: Note de décision ouverte**

Rappeler à Corentin : D1 (indice d'assise) est *à confirmer avec cowork*. Si la variante « 2 niveaux
corroboration » est retenue, seule `ui/rendu.py::libelle_assise` + ses 3 tests changent (Task 5).

---

## Auto-revue (writing-plans)

**1. Couverture de la spec :**
- §1 périmètre (suggestions, transcript stateless, copie, fail-fast) → Tasks 3 (suggestions/textes), 10 (transcript, fail-fast, copie via `st.code`). ✅
- §2 archi UI↔moteur (init cachée, zéro métier, module pur) → Tasks 4-9 (`ui/` pur) + 10 (`@st.cache_resource`). ✅
- §3 composants V4 (bulles, cartes, assise, disclaimer/fraîcheur, suggestions) → Tasks 2 (thème), 4 (cartes), 5 (assise), 10 (bulles/CSS, mentions lues). ✅
- §5 états (4 statuts + erreur runtime, lien officiel ciblé) → Tasks 6 + 8 + 10. ✅
- §6 indice d'assise descriptif neutre + `seuil_eleve` déprécié → Tasks 5 + 11. ✅
- §7 garde-fous (SEC-1, anti-XSS, RGPD pas de stockage, disclaimer gravé, pas d'emoji) → Task 10 (commentaires + implémentation) + Task 3 (test anti-emoji). ✅
- §8 tests (logique pure offline, pas de test UI) → Tasks 4-9 (tests) + 10 (validation visuelle). ✅
- §9 décisions verrouillées (D1-D7) → reflétées dans le plan. ✅

**2. Placeholders :** aucun « TODO/TBD » ; tout step de code contient le code complet ; commandes + sorties attendues fournies. ✅

**3. Cohérence des types :** `ModeleAffichage`/`CarteSource` (champs `genre, texte, cartes, assise, disclaimer, fraicheur, montre_lien_officiel` ; `reference, source, extrait, texte_integral, url`) utilisés de façon identique dans `ui/rendu.py`, la façade, les tests et `app.py`. `modele_affichage` / `modele_erreur_runtime` / `bloc_copie_markdown(rep, date_consultation)` cohérents partout. ✅
