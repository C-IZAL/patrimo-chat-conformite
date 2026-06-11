# Amorce Commit 6 — Cabinet pilote + déploiement (PATRIMO Chat Conformité)

> **But.** Cadrage de design du commit 6 (dernier du cycle C4), à challenger avec Claude cowork
> **avant** d'écrire le plan d'implémentation. Le commit 6 rend le pilote **réel** : sortir le branding
> inline vers un tenant YAML, **committer le store indexé** pour que l'app soit autonome en ligne,
> **déployer sur Streamlit Cloud**, et valider un **smoke end-to-end**.
>
> Statut : **spec à valider** (pas de code, pas de commit tant que non validé). Décisions ouvertes au §8.

---

## 1. Périmètre MVP

### Ce que le commit 6 FAIT

- **Externalise le seul vrai variable-par-cabinet** vers **`tenants/cabinet-cgp.yaml`** + un loader pur
  (`ui/tenant.py`). L'identité **produit** (titre + baseline « PATRIMO en avant ») reste **gravée** ; le
  YAML ne porte que le **nom du cabinet** (affiché en secondaire) + éventuellement le lien officiel.
- **Committe le store indexé** : dé-gitignore `chroma/` (dossier complet, **parents.json inclus**) →
  l'app fonctionne en ligne **sans ré-indexer** (décision D1, store ~8.4 Mo).
- **Déploiement Streamlit Cloud** : repo public, secrets root-level, URL stable (**étape hands-on
  Corentin**, comme C3 — la spec fournit le runbook + les prérequis).
- **Smoke end-to-end** : un contrôle qui valide le pipeline réel sur le store committé (1 in-scope
  sourcée + 1 hors-corpus refusée) + une checklist post-déploiement en ligne.
- **README acheteur** : poli pour le dirigeant CGP (placeholder URL démo + captures).
- **Runbook de maintenance du store** (gravé dans `CLAUDE.md`) : toute ré-ingestion impose de
  **régénérer ET re-committer** `chroma/`.

### Ce que le commit 6 NE FAIT PAS

- **Pas de sélection de sous-corpus** (cadrage F12) — **différée** (D2). Le pilote couvre **tout** le
  corpus → filtrage inutile au MVP. **Pas de champ inerte** dans le YAML : la capacité future est
  documentée (CLAUDE.md / cette spec), pas amorcée par un champ mort. Tâche fléchée si un futur tenant
  la réclame (filtre `where` Chroma sur `source`, threadé Indexer→Retriever→Generator).
- Pas de console multi-tenant, pas d'authentification, aucun nice-to-have V2 (mémoire inter-sessions,
  mode audit, export PDF…).

---

## 2. Décisions verrouillées (entrées de cette spec)

- **D1 — Store committé** : on dé-gitignore `chroma/` et on le versionne. Justifié : ré-indexer **dans
  le cloud** serait inutilement coûteux et fragile — re-embedding Voyage (**payant**) à **chaque
  cold-start**, **latence** de démarrage de plusieurs minutes, et **identifiants PISTE** à exposer dans
  le cloud juste pour l'indexation. Le corpus étant **borné et stable**, on embarque le store
  pré-construit. Trois précisions actées :
  1. **Vérif sensibilité — FAITE** : 0 chemin absolu local, 0 clé réelle (`sk-…` introuvable), 0 PII ;
     seules occurrences « secret » = « **secret professionnel** » (texte légal CIF). Métadonnées =
     `reference / source / url (Légifrance/AMF/EUR-Lex, publiques) / date_vigueur / parent`. **Sûr à
     committer** sur repo public.
  2. **`parents.json` inclus** : le parent store vit dans `chroma/` et le générateur en a besoin pour
     le contexte → committer le **dossier complet** (`chroma.sqlite3` + segment HNSW + `parents.json`).
  3. **Maintenance** : après toute ré-ingestion (loi de finances, changement de périmètre), le store
     committé doit être **régénéré et re-committé** → runbook dans `CLAUDE.md` (rejoint la dette CGI).
- **D2 — Sous-corpus différé, sans champ inerte** : focaliser le commit 6 sur ce qui rend le pilote réel.

---

## 3. Externalisation du branding

### Frontière branding ≠ conformité (règle structurante)

| Va dans le tenant YAML (vraiment variable par cabinet) | Reste GRAVÉ dans le code (produit / conformité) |
|---|---|
| `nom_cabinet` (affiché en **secondaire**) | **`TITRE`** + **`BASELINE`** — identité PRODUIT (PATRIMO en avant) |
| `lien_officiel_url` (option, si on veut le rendre tunable) | `DISCLAIMER_PRODUIT` (mention légale gravée, FISC-2) |
| | messages de refus (`refus_hors_*`, `refus_invérifiable`) — moteur |
| | `MSG_ERREUR_RUNTIME`, libellés UI (`Sources`, `Copier la réponse`, placeholder) |
| | **suggestions** = liées au CORPUS, pas au cabinet |
| | vocabulaire prudentiel (GEN-1, moteur) |

**Principe gravé** : le YAML ne porte JAMAIS une mention de conformité ni un message de refus. Branding
≠ contenu réglementaire (continuité de la thèse « le corpus est le métier »).

### Schéma `tenants/cabinet-cgp.yaml`

```yaml
meta:
  slug: cabinet-cgp
branding:
  nom_cabinet: "Cabinet CGP"
  lien_officiel_url: "https://www.legifrance.gouv.fr"   # option : orientation générique sur refus (D4)
```

**YAML volontairement mince** : avec PATRIMO en avant, le tenant ne porte que ce qui **varie réellement
par cabinet** (`nom_cabinet`, au plus `lien_officiel_url`) — **pas de contenu produit déguisé**. Un YAML
mince est **normal et assumé** : le mécanisme tenant est le **livrable architectural** (preuve
config-driven, multi-tenant-ready), pas un prétexte à externaliser du produit. **Titre** et **baseline**
restent gravés (`ui/textes.py`) ; le `nom_cabinet` s'affiche **en secondaire** (caption « Déployé pour
{nom_cabinet} » sous le titre, ou en pied) — c'est ce qui démontre le modèle déployé-par-cabinet tout en
gardant PATRIMO au premier plan.

### Loader `ui/tenant.py` (pur, testable offline)

- `@dataclass(frozen=True) ConfigTenant` (slug, nom_cabinet, lien_officiel_url).
- `charger_config_tenant(path) -> ConfigTenant` : lit le YAML, **valide défensivement** (clés requises,
  types) façon `_exiger_str` (continuité C3 `config_tenant.py`), lève `ConfigTenantInvalide` sinon.
- **Jamais de secret dans le YAML ni le loader** (SEC-1 : secrets = `os.environ` exclusivement).
- Chemin via `os.environ.get("TENANT_CONFIG", "tenants/cabinet-cgp.yaml")` (override par déploiement).
- Vit dans `ui/` (présentation), pas dans `conformite_engine/` (qui reste agnostique du cabinet) — D2
  ayant écarté toute logique de sous-corpus côté moteur. (Choix à confirmer, §8 D-loader.)

`app.py` : charge la config en tête (fail-fast si invalide, comme les clés/store), affiche le **titre +
baseline produit** (depuis `ui/textes.py`, **inchangé**) puis une **caption secondaire** « Déployé pour
{nom_cabinet} ». Seuls le `nom_cabinet` et le lien officiel viennent du YAML — `ui/textes.py` ne perd rien.

---

## 4. Store committé (`chroma/`)

- **Dé-gitignore** : retirer la ligne `chroma/` du `.gitignore` (et committer `chroma.sqlite3`, le
  segment HNSW `af8e9.../`, `parents.json`).
- **Artefact versionné** : chaque ré-index produira un diff binaire de `chroma.sqlite3`. Acceptable pour
  un corpus **borné et stable** ; c'est le prix de l'autonomie en ligne sans PISTE.
- **Runbook (CLAUDE.md)** : « Après `reindex --all` (loi de finances / périmètre), re-committer
  `chroma/` — le store en ligne EST le store versionné. » Rejoint la dette de maintenance CGI déjà tracée.
- **Cohérence manifeste** : `data/corpus_manifest.json` (fraîcheur) et le store committé doivent être
  régénérés ensemble.

---

## 5. Déploiement Streamlit Cloud (runbook — étape hands-on Corentin)

**Prérequis (déjà prêts sauf mention)** : `app.py` à la racine ✅ · `requirements.txt` avec `streamlit`
pinné ✅ · store committé (Task store) · repo **public**.

**Secrets root-level** (dashboard Streamlit Cloud) : `VOYAGE_API_KEY`, `ANTHROPIC_API_KEY`
(+ optionnels `ANTHROPIC_MODEL`, `TENANT_CONFIG`). **PISTE inutile en prod** (store pré-construit,
aucune ré-indexation en ligne). **SEC-1 tient** : Streamlit Cloud expose les secrets aussi comme
**variables d'environnement** → l'app les lit via `os.environ` (jamais `st.secrets`), exactement comme
le déploiement C3 lead-capture validé.

**Étapes** : pousser le repo public → `share.streamlit.io` nouvelle app (`app.py`, branche `main`) →
renseigner les secrets → URL stable `…streamlit.app`. (Identique au runbook C3.)

---

## 6. Smoke end-to-end

But : prouver que l'app **déployée** (ou local-prod) répond correctement sur le **store committé**.

- **`smoke_e2e` (réseau, explicite/payant)** : charge le tenant + vérifie store non vide, puis passe
  **1 question in-scope** (attendu `statut == "répondu"`, ≥ 1 citation) et **1 question hors-corpus**
  (attendu un `refus_*`). Sort non-zéro si un invariant casse. Réutilise le pipeline réel (comme
  `python -m conformite_engine.generator`). Gated derrière une commande explicite (clés requises).
- **Checklist en ligne (post-déploiement)** : URL accessible, header **PATRIMO** + caption « Déployé pour
  Cabinet CGP », une suggestion → réponse sourcée + cartes + assise, une question hors-corpus → « je ne
  sais pas », pas d'emoji/anim, disclaimer en pied. (Forme à confirmer §8 D-smoke.)

---

## 7. Garde-fous

- **Branding ≠ conformité** : le YAML ne porte aucune mention légale ni message de refus (gravés).
- **SEC-1** : `os.environ` exclusivement, jamais `st.secrets` — tient sur Streamlit Cloud.
- **Store public** : vérif sensibilité faite (§2 D1.1) — aucun secret/chemin/PII.
- **RGPD** : pas de stockage des questions (acquis C5, transcript volatil).
- **Repo public** : corpus = droit public (Légifrance/AMF/EUR-Lex) — diffusion légitime.

---

## 8. Décisions à trancher / confirmer (revue cowork)

| # | Décision | Recommandation |
|---|---|---|
| **D-store** | Committer un artefact binaire versionné (`chroma/`) | **Oui** (verrouillé D1) — confirmer l'acceptation du diff binaire à chaque ré-index |
| **D-sous-corpus** | Différer le filtrage, sans champ inerte | **Oui** (verrouillé D2) — capacité documentée seulement |
| **D-loader** | Emplacement du loader tenant | **`ui/tenant.py`** (verrouillé) — branding = présentation ; moteur reste agnostique |
| **D-branding** | **PATRIMO en avant** (verrouillé) | `TITRE`+`BASELINE`+`page_title` = « PATRIMO Chat Conformité » **gravés** ; YAML = `nom_cabinet` (+ option `lien_officiel_url`) ; `nom_cabinet` affiché **en secondaire** (« Déployé pour … ») ; suggestions = produit |
| **D-smoke** | CLI `smoke_e2e` payant **et/ou** checklist manuelle | **Les deux** (verrouillé) : CLI réseau gated + checklist en ligne |
| **D-readme** | Profondeur du README acheteur | Poli orienté dirigeant CGP + placeholders (URL démo, captures), sans disclaimer LLM verbatim |

---

## 9. Hors-scope C6 → au-delà du cycle

Sélection de sous-corpus active · multi-tenant/console · auth · mémoire inter-sessions · mode audit ·
export PDF · API CRM. **Fin du cycle C4 après le commit 6** (produit RAG complet, pilote déployé).

---

## Annexe — strings de `ui/textes.py` : destination

| String | Destination |
|---|---|
| `TITRE` (« PATRIMO Chat Conformité ») | **reste gravé** — header + page_title (PATRIMO en avant) |
| `BASELINE` | **reste gravé** (décrit le produit, pas le cabinet) |
| `LIEN_OFFICIEL_URL` | **→ YAML** (`branding.lien_officiel_url`, option) |
| (nouveau) `nom_cabinet` | **← YAML uniquement**, affiché en secondaire (« Déployé pour … ») |
| `SUGGESTIONS` | reste (liées au corpus, pas au cabinet) |
| `INDICE_STATELESS`, `PLACEHOLDER_SAISIE`, `TITRE_SOURCES`, `LIBELLE_COPIE`, `LIEN_OFFICIEL_LIBELLE`, `ORIENTATION_REFUS` | restent (UI produit-invariant) |
| `DISCLAIMER_PRODUIT`, `MSG_ERREUR_RUNTIME`, `MSG_CLE_MANQUANTE`, `MSG_STORE_VIDE` | restent **gravés** (produit / conformité) |
