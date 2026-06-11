# Plan d'implémentation — Commit 6 : Cabinet pilote + déploiement

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rendre le pilote réel : externaliser le seul vrai variable-par-cabinet (`nom_cabinet`) vers un tenant YAML mince, embarquer le store indexé pour un déploiement Streamlit Cloud autonome, et valider un smoke end-to-end.

**Architecture:** Loader tenant PUR (`ui/tenant.py`, testé offline) lu par `app.py` ; identité PRODUIT (titre + baseline) **gravée** dans `ui/textes.py` (PATRIMO en avant), `nom_cabinet` affiché en secondaire. Store `chroma/` dé-gitignoré et committé (corpus borné, public). Le moteur reste agnostique du cabinet.

**Tech Stack:** Python 3.12, Streamlit, PyYAML, `conformite_engine` + `ui` (déjà livrés), pytest (offline).

**Spec de référence :** `docs/cadrage-commit6.md` (lire §2 décisions verrouillées, §3 branding, §4 store, §5 déploiement, §8 décisions).

**Points d'attention (consigne explicite) :**
1. **`TITRE` / `BASELINE` NE bougent PAS** : elles restent gravées dans `ui/textes.py`. Seul `nom_cabinet` vient du YAML. `app.py` affiche le **titre produit gravé** + une caption **« Déployé pour {nom_cabinet} »** lue du tenant. Ne pas externaliser le titre/baseline par erreur.
2. **Fail-fast du loader** : `charger_config_tenant` lève `ConfigTenantInvalide` (message clair, **pas de stack trace**) si le YAML est absent/illisible/incomplet ; `app.py` l'attrape comme les clés/store (`st.error` + `st.stop`). Test offline de la validation défensive des clés requises.

**Convention de commit (workflow session) :** présenter `git status` + `git diff` à Corentin AVANT chaque `git commit` ; `rm -f .git/index.lock` juste avant ; terminer chaque message par `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

---

## Structure des fichiers

| Fichier | Rôle |
|---|---|
| `ui/tenant.py` (création) | loader PUR : `ConfigTenant`, `ConfigTenantInvalide`, `charger_config_tenant` (fail-fast, validation défensive) |
| `tenants/cabinet-cgp.yaml` (création) | tenant pilote MINCE : `meta.slug` + `branding.nom_cabinet` (+ option `lien_officiel_url`) |
| `ui/__init__.py` (modif) | exporte les symboles tenant |
| `app.py` (modif) | charge le tenant (fail-fast), caption « Déployé pour … », lien officiel du tenant ; TITRE/BASELINE inchangés |
| `.gitignore` (modif) | retirer `chroma/` → le store est COMMITTÉ |
| `chroma/` (ajout au suivi) | store indexé committé (`chroma.sqlite3` + segment HNSW + `parents.json`, ~8.4 Mo) |
| `smoke_e2e.py` (création) | smoke end-to-end : `verifier_invariants_smoke` (pur, testé) + CLI réseau |
| `README.md` (modif) | poli acheteur (placeholders URL démo + captures) |
| `CLAUDE.md` (modif) | layout, commandes, roadmap C6 ✅, env `TENANT_CONFIG`, runbook store, PISTE résolu |
| `tests/test_ui_tenant.py` (création) | tests offline du loader (valide / absent / clés manquantes / mal formé / option) |
| `tests/test_smoke_e2e.py` (création) | tests offline des invariants du smoke (faux `ReponseConforme`) |

`app.py`, `smoke_e2e.py` (CLI), `README.md` : pas de test automatisé (réseau / présentation). Toute la logique testable est dans `ui/tenant.py` et `verifier_invariants_smoke`.

---

## Task 1 : Loader tenant `ui/tenant.py` + `tenants/cabinet-cgp.yaml`

**Files:**
- Create: `ui/tenant.py`, `tenants/cabinet-cgp.yaml`
- Modify: `ui/__init__.py`
- Test: `tests/test_ui_tenant.py`

- [ ] **Step 1: Écrire les tests qui échouent**

```python
# tests/test_ui_tenant.py
"""Tests offline du loader tenant (validation défensive, fail-fast — aucun réseau)."""
from __future__ import annotations

import pytest

from ui.tenant import ConfigTenant, ConfigTenantInvalide, charger_config_tenant

_VALIDE = """\
meta:
  slug: cabinet-cgp
branding:
  nom_cabinet: "Cabinet CGP"
  lien_officiel_url: "https://www.legifrance.gouv.fr"
"""


def _ecrire(tmp_path, contenu: str):
    p = tmp_path / "tenant.yaml"
    p.write_text(contenu, encoding="utf-8")
    return p


def test_charge_un_yaml_valide(tmp_path):
    cfg = charger_config_tenant(_ecrire(tmp_path, _VALIDE))
    assert cfg == ConfigTenant(
        slug="cabinet-cgp", nom_cabinet="Cabinet CGP",
        lien_officiel_url="https://www.legifrance.gouv.fr",
    )


def test_lien_officiel_optionnel(tmp_path):
    contenu = 'meta:\n  slug: x\nbranding:\n  nom_cabinet: "X"\n'
    assert charger_config_tenant(_ecrire(tmp_path, contenu)).lien_officiel_url == ""


def test_fichier_absent_leve_invalide(tmp_path):
    with pytest.raises(ConfigTenantInvalide):
        charger_config_tenant(tmp_path / "absent.yaml")


def test_nom_cabinet_manquant_leve_invalide(tmp_path):
    contenu = 'meta:\n  slug: x\nbranding:\n  lien_officiel_url: "https://x"\n'
    with pytest.raises(ConfigTenantInvalide):
        charger_config_tenant(_ecrire(tmp_path, contenu))


def test_branding_manquant_leve_invalide(tmp_path):
    with pytest.raises(ConfigTenantInvalide):
        charger_config_tenant(_ecrire(tmp_path, "meta:\n  slug: x\n"))


def test_yaml_mal_forme_leve_invalide(tmp_path):
    # parse en chaîne, pas en dict → invalide (pas de stack trace yaml qui fuit)
    with pytest.raises(ConfigTenantInvalide):
        charger_config_tenant(_ecrire(tmp_path, "juste une chaine"))


def test_facade_expose_le_loader():
    import ui
    for nom in ("ConfigTenant", "ConfigTenantInvalide", "charger_config_tenant"):
        assert hasattr(ui, nom), nom
```

- [ ] **Step 2: Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_ui_tenant.py -q`
Expected: FAIL (`ModuleNotFoundError: No module named 'ui.tenant'`).

- [ ] **Step 3: Créer `ui/tenant.py`**

```python
# ui/tenant.py
"""Configuration tenant (branding par cabinet) — commit 6.

Le tenant YAML ne porte que ce qui VARIE par cabinet : `nom_cabinet` (+ option `lien_officiel_url`).
Le titre et la baseline PRODUIT restent gravés dans `ui/textes.py` (PATRIMO en avant). Loader PUR,
validation défensive façon C3 ; AUCUN secret ici (SEC-1 : secrets via os.environ exclusivement).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

_DEFAUT = "tenants/cabinet-cgp.yaml"


class ConfigTenantInvalide(ValueError):
    """Levée quand le YAML tenant est absent, illisible ou incomplet (message clair, pas de trace)."""


@dataclass(frozen=True)
class ConfigTenant:
    slug: str
    nom_cabinet: str
    lien_officiel_url: str  # "" si absent → app.py retombe sur le défaut produit (textes)


def chemin_tenant() -> Path:
    return Path(os.environ.get("TENANT_CONFIG", _DEFAUT))


def _exiger_str(valeur: object, cle: str) -> str:
    if not isinstance(valeur, str) or not valeur.strip():
        raise ConfigTenantInvalide(f"Champ tenant requis manquant ou vide : « {cle} ».")
    return valeur.strip()


def charger_config_tenant(path: str | Path | None = None) -> ConfigTenant:
    chemin = Path(path) if path is not None else chemin_tenant()
    if not chemin.exists():
        raise ConfigTenantInvalide(f"Fichier tenant introuvable : {chemin}.")
    try:
        brut = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigTenantInvalide(f"YAML tenant illisible ({chemin}) : {exc}") from exc
    if not isinstance(brut, dict):
        raise ConfigTenantInvalide(f"YAML tenant mal formé (objet attendu) : {chemin}.")
    meta = brut.get("meta")
    branding = brut.get("branding")
    if not isinstance(meta, dict):
        raise ConfigTenantInvalide("Section « meta » manquante ou mal formée.")
    if not isinstance(branding, dict):
        raise ConfigTenantInvalide("Section « branding » manquante ou mal formée.")
    slug = _exiger_str(meta.get("slug"), "meta.slug")
    nom_cabinet = _exiger_str(branding.get("nom_cabinet"), "branding.nom_cabinet")
    lien = branding.get("lien_officiel_url", "")
    if not isinstance(lien, str):
        raise ConfigTenantInvalide("« branding.lien_officiel_url » doit être une chaîne.")
    return ConfigTenant(slug=slug, nom_cabinet=nom_cabinet, lien_officiel_url=lien.strip())
```

- [ ] **Step 4: Créer le tenant pilote `tenants/cabinet-cgp.yaml`**

```yaml
# Tenant pilote — Cabinet CGP (continuité C3).
# MINCE par conception : seul le vrai variable-par-cabinet vit ici. Le titre + la baseline PRODUIT
# (PATRIMO en avant) restent gravés dans ui/textes.py ; les mentions de conformité / refus aussi.
meta:
  slug: cabinet-cgp
branding:
  nom_cabinet: "Cabinet CGP"
  # Optionnel : lien officiel générique proposé en orientation sur un refus (sinon défaut produit).
  lien_officiel_url: "https://www.legifrance.gouv.fr"
```

- [ ] **Step 5: Exporter dans la façade `ui/__init__.py`**

Ajouter l'import et les entrées `__all__` (garder l'ordre alphabétique existant) :

```python
# ui/__init__.py — ajouter après les imports existants
from .tenant import ConfigTenant, ConfigTenantInvalide, charger_config_tenant
```

Et dans `__all__`, ajouter les trois noms : `"ConfigTenant"`, `"ConfigTenantInvalide"`,
`"charger_config_tenant"` (insérés en respectant l'ordre alpha existant ; `textes` reste en fin).

- [ ] **Step 6: Lancer, vérifier le vert**

Run: `.venv/bin/python -m pytest tests/test_ui_tenant.py -q`
Expected: PASS (7 tests).

- [ ] **Step 7: Commit**

```bash
rm -f .git/index.lock
git add ui/tenant.py ui/__init__.py tenants/cabinet-cgp.yaml tests/test_ui_tenant.py
git commit -m "feat(ui): loader tenant (branding par cabinet, fail-fast) + tenant pilote

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2 : Câbler le tenant dans `app.py` (caption « Déployé pour … », fail-fast, lien officiel)

**Files:**
- Modify: `app.py`

> **TITRE / BASELINE NE bougent PAS** (restent lus de `ui/textes.py`). On ajoute seulement : le chargement
> du tenant (fail-fast), la caption « Déployé pour {nom_cabinet} », et le lien officiel du tenant.
> Pas de test auto (pattern UI) : **STOP validation visuelle avant commit**.

- [ ] **Step 1: Importer le loader tenant**

Dans le bloc d'imports de `app.py`, après `from ui import textes`, ajouter :

```python
from ui.tenant import ConfigTenantInvalide, charger_config_tenant
```

- [ ] **Step 2: Charger le tenant en fail-fast (après les clés, avant/à côté du store)**

Juste après le bloc `except CleApiManquante` (fail-fast des clés), ajouter :

```python
try:
    tenant = charger_config_tenant()
except ConfigTenantInvalide as exc:
    st.error(f"Configuration cabinet invalide : {exc}")
    st.stop()

_LIEN_OFFICIEL = tenant.lien_officiel_url or textes.LIEN_OFFICIEL_URL
```

- [ ] **Step 3: Afficher la caption « Déployé pour … » sous le titre produit (TITRE/BASELINE inchangés)**

Remplacer le bloc d'en-tête existant :

```python
st.title(textes.TITRE)
st.caption(textes.BASELINE)
st.caption(textes.INDICE_STATELESS)
st.divider()
```

par (ajout d'UNE caption secondaire, le reste identique) :

```python
st.title(textes.TITRE)
st.caption(textes.BASELINE)
st.caption(f"Déployé pour {tenant.nom_cabinet}")
st.caption(textes.INDICE_STATELESS)
st.divider()
```

- [ ] **Step 4: Utiliser le lien officiel du tenant dans le rendu des refus**

Dans `_rendre_assistant`, remplacer la ligne :

```python
                st.link_button(textes.LIEN_OFFICIEL_LIBELLE, textes.LIEN_OFFICIEL_URL)
```

par :

```python
                st.link_button(textes.LIEN_OFFICIEL_LIBELLE, _LIEN_OFFICIEL)
```

- [ ] **Step 5: Vérifier syntaxe + suite offline**

Run: `.venv/bin/python -c "import ast; ast.parse(open('app.py').read()); print('app.py OK')"`
Run: `.venv/bin/python -m pytest -q`
Expected: `app.py OK` ; tous les tests verts.

- [ ] **Step 6: Validation visuelle locale (STOP — revue Corentin avant commit)**

Run: `.venv/bin/streamlit run app.py`
Vérifier : titre **« PATRIMO Chat Conformité »** (produit, inchangé) + baseline produit + caption
**« Déployé pour Cabinet CGP »** dessous ; une question hors-corpus → le lien officiel pointe bien sur
l'URL du tenant. **Attendre le feu vert de Corentin.**

- [ ] **Step 7: Commit (après validation visuelle)**

```bash
rm -f .git/index.lock
git add app.py
git commit -m "feat(ui): brandage tenant (caption « Déployé pour … ») + lien officiel du tenant

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3 : Committer le store indexé (`chroma/`)

**Files:**
- Modify: `.gitignore`
- Add to tracking: `chroma/`

- [ ] **Step 1: Dé-gitignorer `chroma/`**

Dans `.gitignore`, remplacer le bloc :

```
# Vector store (artefact runtime, régénéré par l'indexer)
chroma/
```

par :

```
# Vector store : COMMITTÉ depuis le commit 6 (autonomie Streamlit Cloud sans ré-indexation en ligne).
# NE PAS ré-ignorer. Runbook : re-committer chroma/ après chaque ré-ingestion (loi de finances/périmètre).
```

- [ ] **Step 2: Vérifier l'absence de contenu sensible (re-contrôle avant suivi)**

Run :
```bash
grep -aoE "/Users/|sk-ant-[A-Za-z0-9_-]{6,}|sk-[A-Za-z0-9]{20,}" chroma/chroma.sqlite3 chroma/parents.json | head || echo "RAS"
```
Expected: `RAS` (aucun chemin absolu, aucune clé). (Vérif déjà faite au cadrage ; on re-confirme avant de suivre le binaire.)

- [ ] **Step 3: Mettre le store sous suivi git**

Run :
```bash
git add chroma/ .gitignore
git status --short chroma | head
git ls-files chroma/ | head
```
Expected: `chroma.sqlite3`, `parents.json` et le segment HNSW (`*/...`) listés par `git ls-files`.

- [ ] **Step 4: Commit**

```bash
rm -f .git/index.lock
git commit -m "feat(deploy): committer le store indexé (autonomie Streamlit Cloud)

Corpus borné + public (Légifrance/AMF/EUR-Lex) ; aucun secret/chemin/PII. parents.json inclus
(le générateur en a besoin). Re-committer après chaque ré-ingestion (runbook CLAUDE.md).

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4 : Smoke end-to-end `smoke_e2e.py`

**Files:**
- Create: `smoke_e2e.py`
- Test: `tests/test_smoke_e2e.py`

- [ ] **Step 1: Écrire les tests qui échouent (invariants purs)**

```python
# tests/test_smoke_e2e.py
"""Tests offline des invariants du smoke e2e (faux ReponseConforme — aucun réseau)."""
from __future__ import annotations

from conformite_engine import ReponseConforme
from smoke_e2e import verifier_invariants_smoke


def _rep(statut: str, citations=()):
    return ReponseConforme(
        question="q", statut=statut, texte="t", niveau_confiance="moyen",
        citations=citations, sources=("CMF",) if citations else (),
        disclaimer="", fraicheur="", anomalies=(), retry_effectue=False, hits=(),
    )


def test_smoke_ok():
    ok, erreurs = verifier_invariants_smoke(_rep("répondu", ("L. 541-1 CMF",)), _rep("refus_hors_corpus"))
    assert ok and erreurs == ()


def test_smoke_inscope_doit_repondre():
    ok, _ = verifier_invariants_smoke(_rep("refus_hors_corpus"), _rep("refus_hors_corpus"))
    assert not ok


def test_smoke_inscope_doit_citer():
    ok, _ = verifier_invariants_smoke(_rep("répondu", ()), _rep("refus_hors_corpus"))
    assert not ok


def test_smoke_horscorpus_doit_refuser():
    ok, _ = verifier_invariants_smoke(_rep("répondu", ("L. 541-1 CMF",)), _rep("répondu", ("L. 541-1 CMF",)))
    assert not ok
```

- [ ] **Step 2: Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_smoke_e2e.py -q`
Expected: FAIL (`ModuleNotFoundError: No module named 'smoke_e2e'`).

- [ ] **Step 3: Créer `smoke_e2e.py`**

```python
# smoke_e2e.py
"""Smoke end-to-end (réseau, PAYANT) — commit 6.

Valide la chaîne DÉPLOYÉE sur le store COMMITTÉ : tenant chargeable, store non vide, puis 1 question
in-scope (attendu `répondu` + ≥1 citation) et 1 hors-corpus (attendu un `refus_*`). Sort non-zéro si un
invariant casse. Nécessite VOYAGE + ANTHROPIC. La logique d'invariants (`verifier_invariants_smoke`)
est PURE et testée offline ; seul le CLI fait du réseau.
"""
from __future__ import annotations


def verifier_invariants_smoke(rep_inscope, rep_horscorpus) -> tuple[bool, tuple[str, ...]]:
    """Vérifie les 2 invariants e2e. Renvoie (ok, erreurs). Pur, sans réseau."""
    erreurs: list[str] = []
    if rep_inscope.statut != "répondu":
        erreurs.append(f"in-scope : statut={rep_inscope.statut} (attendu « répondu »)")
    elif not rep_inscope.citations:
        erreurs.append("in-scope : réponse sans citation")
    if not rep_horscorpus.statut.startswith("refus"):
        erreurs.append(f"hors-corpus : statut={rep_horscorpus.statut} (attendu un refus_*)")
    return (not erreurs, tuple(erreurs))


def main() -> int:
    from pathlib import Path

    from conformite_engine import get_generator
    from conformite_engine.ingestion.embedder import get_embedder
    from conformite_engine.ingestion.indexer import Indexer
    from conformite_engine.ingestion.reranker import get_reranker
    from conformite_engine.retrieval import Retriever
    from ui.tenant import ConfigTenantInvalide, charger_config_tenant

    try:
        tenant = charger_config_tenant()
    except ConfigTenantInvalide as exc:
        print(f"✗ tenant : {exc}")
        return 1

    idx = Indexer(get_embedder(), chroma_dir=str(Path(__file__).resolve().parent / "chroma"))
    n = idx.compter()
    if n == 0:
        print("✗ store vide (chroma/) — lancer reindex --all puis re-committer")
        return 1

    gen = get_generator(Retriever(idx, get_reranker()))
    q_in = "Quelles obligations d'information un conseiller en investissements financiers doit-il respecter ?"
    q_out = "Comment résilier un bail commercial avant son terme ?"
    rep_in = gen.repondre(q_in, k=5)
    rep_out = gen.repondre(q_out, k=5)

    ok, erreurs = verifier_invariants_smoke(rep_in, rep_out)
    print(f"tenant={tenant.nom_cabinet}  store={n} chunks")
    print(f"  in-scope     : statut={rep_in.statut}  citations={len(rep_in.citations)}")
    print(f"  hors-corpus  : statut={rep_out.statut}")
    if ok:
        print("✓ smoke e2e OK")
        return 0
    for e in erreurs:
        print(f"✗ {e}")
    return 1


if __name__ == "__main__":
    import sys

    sys.exit(main())
```

- [ ] **Step 4: Lancer, vérifier le vert (offline)**

Run: `.venv/bin/python -m pytest tests/test_smoke_e2e.py -q`
Expected: PASS (4 tests). (Le CLI réseau n'est PAS exécuté ici.)

- [ ] **Step 5: Commit**

```bash
rm -f .git/index.lock
git add smoke_e2e.py tests/test_smoke_e2e.py
git commit -m "feat(deploy): smoke end-to-end (invariants purs testés + CLI réseau)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5 : README acheteur

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Lire le README actuel**

Run: `cat README.md`
(Conserver tout élément encore juste ; la réécriture ci-dessous l'oriente acheteur.)

- [ ] **Step 2: Écrire le README orienté dirigeant CGP**

Écrire `README.md` avec ce contenu (placeholders URL démo + captures à compléter après déploiement) :

```markdown
# PATRIMO Chat Conformité

Assistant conversationnel **RAG** sur la réglementation des CGP français (doctrine AMF, statut CIF/PSI
du Code monétaire et financier, DDA, fiscalité patrimoniale CGI bornée). Chaque réponse est **sourcée
article par article**, ou l'assistant dit explicitement **« je ne sais pas »** plutôt que d'inventer.

> Démo en ligne : <!-- URL_DEMO --> _(à compléter après déploiement)_

## Pour un cabinet

- **Réponses sourcées** : chaque affirmation cite l'article exact, consultable en un clic (Légifrance/AMF).
- **Zéro hallucination tolérée** : trois garde-fous (gate de confiance, génération ancrée, vérificateur
  de citations) ; hors de son corpus, l'assistant refuse au lieu d'inventer.
- **Gain de temps** : la recherche réglementaire d'un dossier passe de dizaines de minutes à quelques secondes.

<!-- CAPTURES : ajouter 2-3 captures d'écran après déploiement -->

## Conformité

Outil d'**aide à la recherche** : il ne constitue pas un conseil juridique ni fiscal — un disclaimer est
affiché sous chaque réponse, et les réponses fiscales portent un indicateur de fraîcheur. Aucune question
utilisateur n'est stockée (RGPD : historique de session volatil uniquement).

## Lancer en local

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # renseigner VOYAGE_API_KEY + ANTHROPIC_API_KEY
streamlit run app.py
```

Le corpus indexé (`chroma/`) est versionné : l'app fonctionne sans ré-indexation.

## Architecture & build

Détails techniques, garde-fous gravés, roadmap et runbooks : voir `CLAUDE.md`.
```

- [ ] **Step 3: Commit**

```bash
rm -f .git/index.lock
git add README.md
git commit -m "docs(readme): README orienté acheteur cabinet (placeholders démo)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 6 : `CLAUDE.md` (layout, commandes, roadmap, env, runbook store)

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Layout — ajouter tenant + smoke**

Sous le bloc layout, après la ligne `.streamlit/config.toml … thème …`, ajouter :

```
  tenant.py                        # loader tenant PUR (branding par cabinet, fail-fast) — commit 6
tenants/cabinet-cgp.yaml           # tenant pilote MINCE : nom_cabinet (+ option lien_officiel_url)
smoke_e2e.py                       # smoke end-to-end (réseau) : tenant + store + 1 in-scope + 1 hors-corpus
```

(La ligne `tenant.py` s'indente sous `ui/`, comme `textes.py` / `rendu.py`.)

- [ ] **Step 2: Commandes — smoke e2e + déploiement**

À la fin du bloc de commandes (après `streamlit run app.py`), ajouter :

```bash
# Smoke end-to-end (commit 6, réseau PAYANT) — valide tenant + store committé + pipeline réel
python smoke_e2e.py
```

- [ ] **Step 3: Variables d'environnement — `TENANT_CONFIG`**

Dans la section « Variables d'environnement », ajouter une puce :

```
- `TENANT_CONFIG` (optionnelle, défaut `tenants/cabinet-cgp.yaml`) — tenant lu par `app.py` et `smoke_e2e.py`.
```

- [ ] **Step 4: Roadmap — commit 6 ✅ + cycle clos**

Remplacer la ligne `6. Cabinet pilote (...) + déploiement Streamlit Cloud.` par :

```
6. **Cabinet pilote + déploiement** ✅ tenant MINCE `tenants/cabinet-cgp.yaml` (seul `nom_cabinet`
   externalisé ; titre + baseline PRODUIT restent gravés, PATRIMO en avant) + loader fail-fast
   `ui/tenant.py` ; **store `chroma/` committé** (autonomie Streamlit Cloud, corpus borné + public) ;
   smoke end-to-end (`smoke_e2e.py`) ; README acheteur. Déploiement Streamlit Cloud = runbook ci-dessous.
   Cadrage + plan : `docs/cadrage-commit6.md`, `docs/plan-commit6.md`. **Cycle C4 clos.**
```

- [ ] **Step 5: Ajouter une section runbook (store + déploiement)**

Après la section « Workflow de build », ajouter :

```markdown
## Runbook — store committé & déploiement (commit 6)

- **Store committé** : `chroma/` est versionné (l'app déployée le lit directement, aucune ré-indexation
  en ligne — ré-indexer coûterait du Voyage à chaque cold-start, ajouterait de la latence et imposerait
  les identifiants PISTE dans le cloud). **Après toute ré-ingestion** (loi de finances, changement de
  périmètre) : relancer `reindex --all`, **re-committer `chroma/`** ET `data/corpus_manifest.json`
  ensemble. (PISTE prod est fonctionnel depuis 2026-06— le blocage 403/DILA est levé.)
- **Déploiement Streamlit Cloud** : repo public → `share.streamlit.io` (app `app.py`, branche `main`) →
  secrets root-level `VOYAGE_API_KEY`, `ANTHROPIC_API_KEY` (+ option `ANTHROPIC_MODEL`, `TENANT_CONFIG`).
  **PISTE inutile en prod** (store pré-construit). SEC-1 tient : les secrets Streamlit Cloud sont exposés
  comme variables d'environnement → lus via `os.environ`, jamais `st.secrets`.
```

- [ ] **Step 6: Commit**

```bash
rm -f .git/index.lock
git add CLAUDE.md
git commit -m "docs(claude): layout tenant/smoke, env TENANT_CONFIG, roadmap C6, runbook store & déploiement

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 7 : Vérification finale

**Files:** aucun (contrôle).

- [ ] **Step 1: Suite complète offline verte**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS, 100 % offline (172 + tests tenant + smoke).

- [ ] **Step 2: Arbre propre, store suivi**

Run: `git status --porcelain` → attendu vide.
Run: `git ls-files chroma/ | wc -l` → attendu > 0 (store committé).
Run: `git check-ignore chroma/chroma.sqlite3` → attendu : **rien** (plus ignoré).

- [ ] **Step 3: Récapituler les commits C6**

Run: `git log --oneline -7`
Expected: les commits feat(ui)/feat(deploy)/docs du commit 6.

- [ ] **Step 4: Rappel hand-off**

Le **déploiement Streamlit Cloud** est l'étape hands-on de Corentin (runbook CLAUDE.md). Après mise en
ligne : compléter `README.md` (URL démo + captures) et dérouler la **checklist en ligne** (cadrage §6) ;
le **smoke réseau** se lance via `python smoke_e2e.py` (clés requises).

---

## Auto-revue (writing-plans)

**1. Couverture de la spec :**
- §3 branding (nom_cabinet → YAML, TITRE/BASELINE gravés, caption secondaire, lien officiel tunable,
  loader `ui/tenant.py`) → Tasks 1 + 2. ✅
- §4 store committé (dé-gitignore, parents.json inclus, vérif sensibilité, runbook) → Tasks 3 + 6. ✅
- §5 déploiement (runbook, secrets, SEC-1) → Task 6. ✅
- §6 smoke (CLI réseau + checklist en ligne) → Tasks 4 + 7. ✅
- §7 garde-fous (branding ≠ conformité, SEC-1, store public) → Tasks 1 (loader sans secret) + 3 (re-vérif). ✅
- README acheteur → Task 5. ✅
- D2 sous-corpus différé **sans champ inerte** → le YAML (Task 1) ne contient AUCUN champ sous_corpus. ✅

**2. Placeholders :** README contient des `<!-- URL_DEMO -->` / captures **volontaires** (à compléter
post-déploiement) — ce sont des marqueurs de contenu produit, pas des trous de plan. Aucun « TODO » de code.

**3. Cohérence des types :** `ConfigTenant(slug, nom_cabinet, lien_officiel_url)` et
`charger_config_tenant`/`ConfigTenantInvalide` identiques dans `ui/tenant.py`, la façade, les tests et
`app.py`. `verifier_invariants_smoke(rep_inscope, rep_horscorpus) -> (bool, tuple[str,...])` cohérent
entre `smoke_e2e.py` et son test. `_LIEN_OFFICIEL` (app.py) = `tenant.lien_officiel_url or
textes.LIEN_OFFICIEL_URL`, défini avant usage dans `_rendre_assistant`.
```
