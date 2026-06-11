# patrimo-chat-conformite

Assistant conversationnel **RAG** sur le corpus réglementaire des CGP français (AMF + CIF + DDA +
**fiscalité CGI**, périmètre borné). Réponses sourcées article par article, indicateur de confiance,
mode « je ne sais pas » assumé, vérificateur de citations programmatique, hallucination zéro
tolérance. 4ᵉ produit PATRIMO, **premier RAG**. Cabinet pilote : Cabinet CGP (continuité C3).

## Périmètre du corpus (4 sources)

AMF (doctrine) · CIF + PSI (CMF) · DDA (directive + transposition Code des assurances) · **fiscalité
patrimoniale (CGI)**. La **doctrine AMF** est un périmètre **fermé et versionné** de 4 documents
(`amf_registry.PERIMETRE_AMF`) ; pas d'API AMF → fetch URL puis cache. Les documents hors-vigueur ou
réduits à un renvoi ESMA sont **exclus** (vérification à la source), les orientations ESMA étant une
décision de périmètre source future. Le CGI a été ajouté au cadrage initial c) ; c'est une source **sensible**
(risque de conseil juridique/fiscal) et **datée** (chaque loi de finances la modifie) — d'où des
obligations gravées (FISC-1/2) et un périmètre **délibérément borné** : assurance-vie, transmission
(Dutreil), IFI, plus-values, dons. **Hors-scope fiscal, à refuser et non à répondre** : revenus
fonciers, IS, fiscalité internationale.

## Thèse d'architecture

**Frontière LLM / déterministe, version RAG.** Toute l'indexation et tout le retrieval sont du code
Python déterministe ; le LLM (génération, commit 3) n'intervient qu'à la fin, encadré par le contexte
récupéré. Trois couches anti-hallucination distinctes et complémentaires : (1) confidence score
retrieval *avant* la génération, (2) constraint au prompt *pendant*, (3) vérificateur de citations
programmatique *après*.

**Config-driven adapté au RAG.** Le moteur `conformite_engine/` ne porte aucun terme cabinet. Mais ici
**le corpus EST le métier** : la logique de structure réglementaire (un chunker custom par source) vit
dans le moteur, pas en YAML. `tenants/<cabinet>.yaml` (commit 6) ne porte que le branding + la
sélection de sous-corpus.

Continuité C1-C3 : français partout, `from __future__ import annotations`, dataclasses `frozen`,
secrets via `os.environ` (jamais `st.secrets`), `__init__.py` façade avec `__all__`, tests 100 %
offline, `requirements.txt` entièrement pinné.

## Layout

```
conformite_engine/                 # moteur — zéro terme cabinet
  config.py                        # env vars (Anthropic, Voyage, OpenAI fallback, PISTE) + CleApiManquante
  models.py                        # @dataclass(frozen=True) Chunk + Literal Source/TypeChunk + to_chroma_metadata
  ingestion/
    sources.py                     # PISTE (OAuth + getArticle + /search daté + consult/legiPart) + EUR-Lex
    chunkers/
      base.py                      # ABC Chunker + fabrique de métadonnées + parent map + garde-fous bornes
      code_chunker.py              # CMF / Code assurances / CGI (getArticle → romains §, à défaut alinéas 1°/a + parent)
      amf_chunker.py               # doctrine AMF : Q/R + position/recommandation (1 chunk/énoncé) ; instruction différée
      dda_chunker.py               # directive UE 2016/97 (article + § ; considérants exclus)
    embedder.py                    # embed_documents / embed_query ; Voyage (défaut) + OpenAI (fallback)
    reranker.py                    # rerank des candidats (Voyage rerank-2) — socle du gate de confiance
    indexer.py                     # chunks → embed_documents → Chroma persisté + parents.json
    loader.py                      # ingestion bornée grandeur nature (périmètre codes) : TOC + /search → cache → chunk
    amf_registry.py                # PERIMETRE_AMF : liste FERMÉE versionnée de doctrine (URL→cache→chunk→index)
    dda_registry.py                # PERIMETRE_DDA : périmètre FERMÉ DDA (arts 17-30, conduite+IBIP) ; HTML committé→chunk→index
    reindex.py                     # indexation UNIFIÉE 4 familles + verifier_corpus_complet (échoue si une source chute)
    smoke_index.py                 # CLI : chunk+embed+index mini-corpus, retrieval brut sur 5 questions
  retrieval.py                     # Retriever : embed_query → Chroma → rerank → top-k + confiance + gate (commit 2)
  verificateur.py                  # couche 3 : citations ⊆ contexte + chiffres ⊆ articles cités (FISC-1, déterministe)
  mentions.py                      # FISC-2 : disclaimer conditionnel + fraîcheur (lus/composés par le code, pas le LLM)
  generator.py                     # couche 2 + orchestration : gate → prompt ancré → LLM → vérif → retry borné → refus (commit 3)
  eval/                            # commit 4 — golden + métriques + calibration (cœur offline) + run jugé Opus
    golden.py                      # schéma GoldenItem (+ champs sondes) + charger + valider
    cache.py                       # cache disque des sorties pipeline (obligatoire) → Pistes rejouables hors-ligne
    runner.py                      # passe le golden dans le pipeline (réseau) → cache ; sérialisation pure testée
    metriques.py                   # recall de références + calibration du gate (1D, repli 2D score×concordance)
    piste_a.py                     # qualité : juge OPUS DIRECT (SDK anthropic) faithfulness/precision + relevancy Voyage
    piste_c.py                     # sondes FISC-1 : réponse piégée → vérificateur → taux de faux négatifs
    rapport.py                     # verdicts des gates (A : recall/precision≥0.8, faithfulness≥0.9 ; B : refus)
    __main__.py                    # CLI : run / calibrer / sondes / qualite / rapport
  __init__.py                      # façade pure
data/
  corpus_manifest.json             # fraîcheur par source (à jour au / loi de finances) — FISC-2 + maintenance
  mini_corpus/{codes,amf,dda}/     # fixtures committées (échantillon) — base des tests offline
  raw/                             # dumps grande échelle + cache loader (TOC, articles) (gitignored)
chroma/                            # vector store persisté (gitignored)
tenants/cabinet-cgp.yaml           # tenant pilote MINCE : nom_cabinet (+ option lien_officiel_url) — commit 6
app.py                             # UI Streamlit mince (commit 5) — consomme ReponseConforme, zéro métier
smoke_e2e.py                       # smoke end-to-end (réseau) : tenant + store + 1 in-scope + 1 hors-corpus — commit 6
ui/                                # couche présentation PURE (testable offline) — dépend du moteur, jamais l'inverse
  textes.py                        # chaînes d'interface PRODUIT (titre/baseline gravés ; seul nom_cabinet en tenant)
  rendu.py                         # ReponseConforme → ModeleAffichage + CarteSource + nettoyage + bloc copie (pur)
  tenant.py                        # loader tenant PUR (branding par cabinet, fail-fast) — commit 6
.streamlit/config.toml             # thème — tokens PATRIMO V3 « Bleu & acier »
tests/                             # pytest, 100 % offline
conftest.py                        # ancrage rootdir pytest
```

## Règles dures (gravées, non désactivables via YAML)

- **SEC-1** : secrets via `os.environ` exclusivement (jamais `st.secrets`).
- **CHUNK-1** : chunking structurel (hiérarchie réglementaire), jamais par taille fixe.
- **CHUNK-2** : un chunker custom par source (CMF / Code assurances / **CGI** · doctrine AMF · DDA).
  Le CGI n'a pas de préfixe L/R/D (`990 I`, `150-0 B ter`, `199 terdecies-0 A`) → citation
  `CGI, art. <num>` (paragraphe romain : `, § II` ; alinéa : `, 1°` / `, b`).
- **CHUNK-3** : exclure les articles abrogés / hors-vigueur (citer un abrogé = faute conformité) ET
  les considérants DDA. Exclusion aussi **au grain paragraphe** : un § abrogé/périmé/transféré n'est
  pas indexé même si l'article parent est en vigueur.
- **CHUNK-4** : découpe en **une seule couche** : paragraphes romains (`I.- / II.-`) ; à défaut, pour
  un article long, marqueurs structurels de 1er niveau (`1°/2°` ou `a)/b)`, en tête de clause,
  séquence croissante) ; jamais de récursion dans les sous-points. Chapeau (texte avant le 1ᵉʳ
  marqueur) = chunk de niveau article.
- **META-1** : chaque chunk porte le schéma complet de métadonnées. `reference`, `parent_id` /
  `parent_texte_ref`, `source` sont critiques (carte source, vérif citations, redondance DDA).
- **EMB-1** : même modèle d'embedding pour indexer ET requêter (changer = ré-index complet).
- **EMB-2** : le préfixe de contexte (`"{hierarchie} — {reference}\n{texte}"`) s'applique aux
  documents à l'indexation **uniquement**, jamais à la question au retrieval (`embed_documents` vs
  `embed_query`). Préfixer la requête la déformerait.
- **DDA-1** : redondance directive/transposition → Code des assurances **prioritaire** pour la
  citation ; la directive est source d'appoint taggée `source=DDA`.
- **FISC-1** *(commit 3, `verificateur.py`)* : tout chiffre affiché (montant / taux / seuil / durée)
  DOIT provenir d'un article cité — le vérificateur contrôle chaque valeur contre le texte des
  articles cités. Mécanisme : masquer d'abord les **identifiants** (n° d'article, CELEX, §, réf. de
  doc → couche 3a), puis comparer les valeurs **normalisées** (espaces/insécables et milliers retirés,
  virgule décimale ramenée au point). Périmètre : **tous** les chiffres porteurs d'unité, toute source
  (pas seulement le fiscal) ; **durées vérifiées**, dates calendaires nues hors périmètre au MVP. Une
  hallucination de chiffre = faute grave. *Limite : vérification de présence de **magnitude**, pas
  d'**identité sémantique** — angle mort à évaluer au C4.*
- **FISC-2** *(commit 3 `mentions.py` ; indicateur UI = C5)* : réponses fiscales = disclaimer étendu
  (« ne constitue pas un conseil juridique ni fiscal ») + indicateur de **fraîcheur** (« à jour au … /
  loi de finances … », lu dans `data/corpus_manifest.json`, pas du `date_vigueur` brut). Déclencheur =
  source CGI parmi les sources **réellement citées** dans la réponse finale (étendu = sur-ensemble du
  standard). Mentions composées par le code, **jamais rédigées par le LLM**. **Refus** des questions
  fiscales hors-scope (revenus fonciers, IS, international) porté par le gate de confiance (RET-1).
- **GEN-1** *(commit 3, `generator.py`)* : génération ancrée — le LLM répond UNIQUEMENT depuis le
  contexte fourni et cite chaque affirmation en ligne **entre crochets** `[référence exacte]` (parsing
  fiable par le vérificateur). Sur anomalie de vérification : **un seul** retry borné (jamais de
  boucle) dont le prompt **nomme** l'anomalie précise ; si elle persiste → refus terminal
  `refus_invérifiable`, message DISTINCT du `refus_hors_corpus` du gate (« pertinent mais insourçable »
  vs « rien de pertinent »). `ReponseConforme.anomalies` + `retry_effectue` loggés pour les métriques C4.
- **RET-1** *(commit 2 ; calibré commit 4)* : confiance = score reranker top-1 + **sources
  concordantes** = nombre de **parents (articles) DISTINCTS** au-dessus du seuil dans le top-k
  (corroboration par provisions indépendantes, *pas* la redondance de chunks d'un même article). Gate
  « je ne sais pas » si top-1 < `seuil_refus`. **Défense du refus en DEUX couches** (constat C4 : le
  score reranker ne sépare pas proprement in-scope/hors-corpus) : (1) gate **bas** (`seuil_refus=0.30`,
  calibré) qui **préserve le recall** in-scope ; (2) **déclin de génération** (`refus_hors_contexte`,
  GEN-1) qui refuse les négatifs passant le gate. Mesuré : 100 % de refus négatifs au niveau **système**,
  0 faux refus in-scope. `seuil_eleve` (0.70) **déprécié au C5** : la confiance fine à 3 niveaux n'est
  pas tenable (le signal reranker ne sépare pas — 39 % d'accord avec `confiance_attendue`, plages
  chevauchantes) → l'UI affiche un indice d'**assise** descriptif neutre (décompte d'articles/sources
  cités), pas un badge de valeur. Voir `docs/cadrage-commit5-ui.md` §6.

## Variables d'environnement

- `ANTHROPIC_API_KEY` (génération commit 3) · `ANTHROPIC_MODEL` (défaut `claude-sonnet-4-6`).
- `VOYAGE_API_KEY` (embedding, requis) · `EMBEDDING_PROVIDER` (défaut `voyage`) ·
  `EMBEDDING_MODEL` (défaut `voyage-3-large`).
- `OPENAI_API_KEY` (fallback embedding, optionnel — non benchmarké tant qu'absent).
- `VOYAGE_MAX_TOKENS_REQUETE` (défaut 120000) · `VOYAGE_MIN_INTERVALLE_S` (défaut 0) : cadençage Voyage
  (sous-lots bornés en tokens + intervalle entre requêtes). Défauts permissifs en prod ; à resserrer
  pour le palier gratuit sans carte (3 RPM / 10K TPM), ex. `=3000` / `=21` pour le smoke.
- `VOYAGE_RERANK_MODEL` (défaut `rerank-2`) : reranker du retrieval (commit 2).
- `RETRIEVAL_SEUIL_REFUS` (défaut **0.30**, calibré C4 — gate bas qui préserve le recall, refus des
  négatifs porté par le déclin de génération ; caveat de marge : juste sous le plus bas in-scope 0.328) ·
  `RETRIEVAL_SEUIL_ELEVE` (défaut 0.70, **déprécié C5** — indice d'assise descriptif neutre, voir RET-1).
- `TENANT_CONFIG` (optionnelle, défaut `tenants/cabinet-cgp.yaml`) — tenant lu par `app.py` et `smoke_e2e.py`.
- `PISTE_CLIENT_ID` / `PISTE_CLIENT_SECRET` / `PISTE_BASE_URL` / `PISTE_OAUTH_URL` (API Légifrance).
  **Auth ≠ autorisation** : l'app doit être abonnée à l'API Légifrance sur piste.gouv.fr (validation
  DILA), sinon 403 passerelle malgré un token OAuth valide.

## Commandes

```bash
# Setup local
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # renseigner VOYAGE_API_KEY + PISTE_* (ANTHROPIC pour commit 3)

# Tests (offline, sans réseau ni clé)
pytest -q

# Smoke : embedding + indexation + retrieval brut sur le mini-corpus (nécessite VOYAGE_API_KEY)
python -m conformite_engine.ingestion.smoke_index
# Palier gratuit Voyage (sans carte) : throttler pour rester sous 3 RPM / 10K TPM
VOYAGE_MAX_TOKENS_REQUETE=3000 VOYAGE_MIN_INTERVALLE_S=21 python -m conformite_engine.ingestion.smoke_index

# Loader codes grandeur nature (périmètre borné ~111 art / cap 130 ; nécessite PISTE)
python -m conformite_engine.ingestion.loader            # dry-run : énumération + décompte par bloc
python -m conformite_engine.ingestion.loader --fetch    # récupère + cache (data/raw/) + chunke (pas d'embedding)
python -m conformite_engine.ingestion.loader --index    # embedde + indexe Chroma + retrieval de contrôle

# Ingestion AMF bornée (périmètre fermé de 4 docs ; pas d'API → URL→cache data/raw/amf/)
python -m conformite_engine.ingestion.amf_registry           # dry-run : décompte par doc
python -m conformite_engine.ingestion.amf_registry --fetch   # télécharge les PDF manquants dans le cache
python -m conformite_engine.ingestion.amf_registry --index   # embedde + indexe Chroma

# Smoke retrieval (commit 2) : embed + rerank + gate sur le store, scope + hors-scope (nécessite VOYAGE)
python -m conformite_engine.retrieval

# Smoke génération (commit 3) : réponse ancrée + vérif citations + disclaimer/fraîcheur + refus
# (nécessite VOYAGE + ANTHROPIC_API_KEY ; tourne sur le store chroma/ existant)
python -m conformite_engine.generator

# Indexation unifiée + garde-fou de complétude (commit 4) — empêche une source de chuter en silence
python -m conformite_engine.ingestion.reindex            # vérifie le store (lecture seule, exit≠0 si manque)
python -m conformite_engine.ingestion.reindex --dda      # (ré)indexe la DDA puis vérifie
python -m conformite_engine.ingestion.reindex --all      # (ré)indexe codes + AMF + DDA puis vérifie

# Évaluation RAG (commit 4) — cœur offline (cache) + run jugé Opus explicite
python -m conformite_engine.eval calibrer    # Piste B : seuils + gate refus (offline, sur le cache)
python -m conformite_engine.eval sondes       # Piste C : taux de faux négatifs FISC-1 (offline, store)
python -m conformite_engine.eval run          # passe le golden dans le pipeline → cache (PAYANT : Voyage+Anthropic)
python -m conformite_engine.eval qualite       # Piste A : recall + faithfulness/precision (juge OPUS, PAYANT)
python -m conformite_engine.eval rapport [--qualite]   # consolide B/C (+A) + verdict des gates

# UI Streamlit (commit 5) — nécessite VOYAGE + ANTHROPIC + un store chroma/ indexé
streamlit run app.py                                   # http://localhost:8501

# Smoke end-to-end (commit 6, réseau PAYANT) — valide tenant + store committé + pipeline réel
python smoke_e2e.py
```

## Roadmap commits

1. **Ingestion + indexation** ✅ 3 chunkers (CMF/Code assurances/CGI · AMF · DDA), embedder Voyage,
   Chroma + parent store, décision embedding tranchée, loader codes borné (111 art / 284 chunks).
2. **Retrieval déterministe + reranking + scoring de confiance** ✅ Retriever (embed_query → Chroma →
   Voyage rerank-2 → top-k + confiance + gate « je ne sais pas »). Seuils provisoires (calibrés C4).
3. **Couche LLM générative ancrée + vérificateur de citations + garde-fous gravés** ✅ génération
   contrainte (citations entre crochets), vérificateur déterministe (citations ⊆ contexte, chiffres ⊆
   articles cités — FISC-1), retry borné nommant l'anomalie puis refus `refus_invérifiable` distinct,
   mentions FISC-2 (disclaimer conditionnel + fraîcheur) composées par le code.
4. **Évaluation RAG** ✅ golden dataset **figé à 46 q / 6 blocs** (vérifié contre le store) ; DDA
   ingérée (le store l'omettait → corrigé) + garde-fou de complétude (`reindex`) ; harness 3 pistes
   (`conformite_engine/eval/`, juge Opus direct — voir déviation). **Tous les gates au vert** :
   **A** recall 0.833 · faithfulness 0.987 · precision 0.867 (≥ 0.8 / 0.8 / 0.9) ; **B** refus système
   100 % négatifs · 0 faux refus (gate bas 0.30 + déclin génération) ; **C** sondes FISC-1 mesurées =
   100 % faux négatifs (angle mort assumé) + faux positif « nombres en lettres » corrigé. Rapport :
   `data/rapport_eval_C4.md`. Seuil de refus calibré (`RETRIEVAL_SEUIL_REFUS=0.30`) ; `SEUIL_ELEVE`
   non calibré (confiance élevé/moyen = tâche C5).
5. **UI Streamlit chatbot** ✅ `app.py` mince + package `ui/` PUR (rendu testable offline) + thème V3.
   Transcript **stateless** (le moteur est sans état), 5 suggestions, cartes des articles **cités**
   (expandables, texte source nettoyé à l'affichage), bloc copie repliable, disclaimer produit gravé.
   Les 4 statuts moteur rendus distinctement + un état **erreur runtime** (incident technique ≠ « je ne
   sais pas »). **Indicateur de confiance reconçu** : descriptif NEUTRE « appuyée sur N articles, M
   sources » — le score reranker ne sépare pas les 3 niveaux annotés (39 % d'accord, plages
   chevauchantes, médianes inversées ; cf. `docs/cadrage-commit5-ui.md` §6) → `RETRIEVAL_SEUIL_ELEVE`
   **déprécié** (non utilisé par l'UI). Cadrage + plan : `docs/cadrage-commit5-ui.md`, `docs/plan-commit5-ui.md`.
6. **Cabinet pilote + déploiement** ✅ tenant MINCE `tenants/cabinet-cgp.yaml` (seul `nom_cabinet`
   externalisé ; titre + baseline PRODUIT restent gravés, PATRIMO en avant) + loader fail-fast
   `ui/tenant.py` ; **store `chroma/` committé** (autonomie Streamlit Cloud, corpus borné + public) ;
   smoke end-to-end (`smoke_e2e.py`) ; README acheteur. Déploiement Streamlit Cloud = runbook ci-dessous.
   Cadrage + plan : `docs/cadrage-commit6.md`, `docs/plan-commit6.md`. **Cycle C4 clos.**

**Déviation de cadrage (commit 4)** : le juge de qualité prévu était `ragas`. ragas 0.4.3 est
structurellement incompatible avec l'env épinglé (force langchain-0.3, downgrade `openai` 2→1, conflit
interne instructor/openai, +147 paquets) → remplacé par un **juge Opus direct** via le SDK `anthropic`
déjà épinglé (aucune nouvelle dépendance, prompts versionnés `piste_a.VERSION_PROMPTS` et auditables).
Déviation justifiée analogue à « Voyage rerank-2 vs Cohere ».

## Workflow de build (rappel session)

- Validation du diff par Corentin **AVANT chaque `git commit`** (présenter `git status` + `git diff`).
- Phase formation/mini-corpus AVANT l'ingestion grandeur nature (risque #7 : ne pas se précipiter).

## Runbook — store committé & déploiement (commit 6)

- **Store committé** : `chroma/` est versionné (l'app déployée le lit directement, aucune ré-indexation
  en ligne — ré-indexer coûterait du Voyage à chaque cold-start, ajouterait de la latence et imposerait
  les identifiants PISTE dans le cloud). **Après toute ré-ingestion** (loi de finances, changement de
  périmètre) : relancer `reindex --all`, **re-committer `chroma/`** ET `data/corpus_manifest.json`
  ensemble. (PISTE prod est fonctionnel depuis 2026-06 — le blocage 403/DILA est levé.)
- **Déploiement Streamlit Cloud** : repo public → `share.streamlit.io` (app `app.py`, branche `main`) →
  secrets root-level `VOYAGE_API_KEY`, `ANTHROPIC_API_KEY` (+ option `ANTHROPIC_MODEL`, `TENANT_CONFIG`).
  **PISTE inutile en prod** (store pré-construit). SEC-1 tient : les secrets Streamlit Cloud sont exposés
  comme variables d'environnement → lus via `os.environ`, jamais `st.secrets`.
