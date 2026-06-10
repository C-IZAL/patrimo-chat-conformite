# Amorce Commit 5 — UI Streamlit chatbot (PATRIMO Chat Conformité)

> **But de ce document.** Cadrage de design du commit 5 (première interface du produit RAG), à
> challenger avec Claude cowork **avant** d'écrire le plan d'implémentation. Le moteur (`conformite_engine/`,
> commits 1-4) est complet et figé. **L'UI ne fait que consommer** la sortie du moteur — zéro logique
> métier dans l'UI, continuité stricte du découplage C1-C3.
>
> Statut : **spec à valider** (pas de code, pas de commit tant que non validé). Décisions ouvertes
> rassemblées au §9.

---

## 1. Périmètre MVP de l'UI

### Ce que le chatbot FAIT au commit 5

- **Saisie unique** : un champ question (`st.chat_input`), pas de formulaire.
- **Questions suggérées** (suggestion-first) : 5 questions de démarrage cliquables à l'ouverture
  (état vide non culpabilisant). Proposées = les 5 questions in-scope éprouvées (`retrieval._QUESTIONS_SCOPE`)
  qui couvrent les blocs : AV fiscalité, Dutreil, IFI, obligations CIF, rétrocessions PSI.
- **Réponse structurée** (discipline > liberté, cadrage §7A) : synthèse (le `texte` du moteur, prose
  avec citations en ligne `[L. 533-12 CMF]`) → cartes des articles **cités** → indice d'assise factuel (§6).
- **4 états de réponse rendus distinctement** : `répondu` + les **3 refus** distincts (cf. §5). C'est
  tout l'intérêt de les avoir distingués au C3/C4.
- **Disclaimer + fraîcheur** : affichés tels que **composés par le code** (`mentions.py`), jamais
  rédigés par le LLM ni par l'UI.
- **Bouton « Copier »** : bloc Markdown (question + réponse + sources + date de consultation) prêt à
  coller dans un dossier.
- **Historique de session** : transcript de la session courante (`st.session_state`), volatil. Pas de
  mémoire inter-sessions.
- **Micro-indice « stateless »** : une mention discrète (caption sous le titre, ou note au pied du
  transcript) signalant que **chaque question est traitée indépendamment** — l'assistant ne mémorise pas
  les échanges précédents. Évite le malentendu « il se souvient de ma question d'avant ». Sobre, une
  ligne, pas d'emoji.
- **Fail-fast** : clés (`ANTHROPIC_API_KEY`, `VOYAGE_API_KEY`) + store `chroma/` non vide vérifiés
  AVANT d'accepter une question (message clair sinon).

### Ce que le chatbot NE FAIT PAS au commit 5

- **Pas de conversation multi-tours contextuelle.** Le moteur `Generator.repondre()` est **sans état** :
  chaque question est traitée indépendamment. Le « chatbot » est un **transcript de Q→R indépendantes**,
  pas un dialogue qui porte le contexte d'un tour à l'autre. (Cohérent avec le cadrage §7 : la
  conversation libre est une surface d'attaque pour l'hallucination → on l'évite par construction.)
- **Pas de branding tenant** : `tenants/cabinet-cgp.yaml` + déploiement Streamlit Cloud = **commit 6**.
  Le C5 tourne sur un branding PATRIMO minimal inline (voir D3).
- Hors-scope cadrage (nice-to-have / V2) : mémoire long terme, mode audit (coller un acte), export PDF,
  sélection dynamique de sous-corpus, authentification multi-utilisateurs.

---

## 2. Architecture UI ↔ moteur

```
app.py (Streamlit)
   │  (init coûteuse, une seule fois — @st.cache_resource)
   ├─ get_embedder()            ┐
   ├─ get_reranker()            ├─ conformite_engine.ingestion / retrieval / generator
   ├─ Indexer(embedder, chroma/)│
   ├─ Retriever(indexer, reranker)
   └─ get_generator(retriever)  ┘
   │
   │  (par question)
   └─ ReponseConforme = generator.repondre(question, k=5)
          │
          └─ rendu : statut → composant V4 (fonctions PURES, testables offline)
```

- **Contrat unique consommé par l'UI** : `ReponseConforme` (frozen dataclass, `generator.py`) —
  `statut`, `texte`, `niveau_confiance`, `citations`, `sources`, `disclaimer`, `fraicheur`,
  `anomalies`, `retry_effectue`, `hits`. L'UI **ne touche à rien d'autre** du moteur.
- **Zéro logique métier dans l'UI.** L'UI mappe `statut` → rendu et formate. Toute décision
  (refus, confiance, mentions, vérification) est déjà prise par le moteur. Continuité de la thèse
  C1-C3 « `app.py` mince qui compose la façade » (lead-capture `app.py` ≈ 383 l ; diagnostic-ia ≈ 98 l).
- **Initialisation** : l'embedder Voyage + le client Chroma + le reranker sont coûteux → chargés **une
  fois** via `@st.cache_resource`. Le générateur réel appelle Voyage (embed + rerank) **et** Anthropic
  à chaque question → latence réelle de quelques secondes → `st.spinner`.
- **Secrets** : `os.environ` exclusivement (SEC-1), **jamais `st.secrets`**. Le backoff 429 du client
  Anthropic (déjà en place) protège l'UI des pics de débit.
- **Testabilité** : extraire le mapping `statut → rendu` et le format « Copier » dans un module **pur**
  (ex. `conformite_engine/ui_rendu.py` ou un `ui/format.py`) → testé 100 % offline, comme tout le reste.
  L'`app.py` lui-même n'est pas testé en auto (pattern `ui-validation-before-commit` C1-C3 ; revue
  visuelle locale avant commit).

---

## 3. Les 5 composants V4 « Conversationnel »

Référence : `vault/wiki/concepts/design-system-v4-conversationnel.md`. Tokens V3 inchangés
(`primaryColor #023E7D`, `backgroundColor #F4F6F9`, `secondaryBackgroundColor #E7ECF2`,
`textColor #001233`). Chaque composant ajouté est formalisé dans le design system V4 (réutilisable C6).

| # | Composant V4 | Alimenté par | Rendu |
|---|---|---|---|
| 1 | **Bulle utilisateur** | la question saisie | alignée droite, fond Surface `#E7ECF2`, coin arrondi gauche-bas |
| 2 | **Bulle assistant** | `ReponseConforme` | alignée gauche, fond Brume `#F4F6F9`, bord fin `#023E7D`, **3 strates** : synthèse → sources → confiance |
| 3 | **Carte source** | `hits` filtrés sur `sources`/`citations` cités | `st.expander` : réf en monospace `#023E7D` gras + extrait + lien Légifrance/AMF (`Hit.url`) |
| 4 | **Indicateur d'assise** (ex-« confiance ») | décompte de `citations`/`sources` cités (**reconçu, §6**) | ligne factuelle neutre « appuyée sur N articles, M sources » — pas de badge de valeur |
| 5 | **État « je ne sais pas »** | les 3 statuts de refus | bulle grisée, icône info, formulation orientée action (§5) |

**Mapping de la liste fonctionnelle** demandée :
- *Fil de conversation* = composants 1 + 2 dans un transcript `st.session_state`.
- *Citations expandables* = composant 3 (une carte par **article réellement cité**, pas par hit brut — voir D5).
- *Indicateur de confiance + calibration SEUIL_ELEVE* = composant 4 → **§6** (atterrissage de la tâche
  reportée du C4).
- *Disclaimer / fraîcheur* = strate basse de la bulle assistant, **lus depuis `ReponseConforme`**
  (`mentions.py` les a déjà composés). L'UI ne les rédige pas.
- *Questions suggérées* = chrome d'ouverture (5 boutons), pré-remplissent le `chat_input`.

**Invariants V4 tenus** : pas d'animation (pas de typing indicator), pas d'emoji (UI **et** sorties LLM —
déjà imposé par GEN-1), monospace pour les références d'article, densité généreuse (Notion AI, pas Slack).

---

## 4. Maquette ASCII (un écran)

```
┌──────────────────────────────────────────────────────────────────────┐
│  PATRIMO Chat Conformité                                               │
│  Assistant réglementaire CGP — réponses sourcées, ou « je ne sais pas »│
│  Chaque question est traitée indépendamment (pas de mémoire de session)│  ← micro-indice stateless
├──────────────────────────────────────────────────────────────────────┤
│  Pour démarrer :                                                       │
│  [ Fiscalité d'un rachat AV > 8 ans ]  [ Conditions du pacte Dutreil ] │
│  [ Assiette de l'IFI ]  [ Obligations d'information du CIF ]  [ … ]    │
│                                                                        │
│                          ┌───────────────────────────────────────────┐│
│                          │ Quelles obligations d'information un CIF…? ││  ← bulle user
│                          └───────────────────────────────────────────┘│
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │ Le CIF doit agir de manière honnête, loyale et professionnelle   │  │  ← strate 1 : synthèse
│  │ [L. 541-8-1 CMF] et communiquer une information exacte, claire   │  │     (texte du moteur,
│  │ et non trompeuse [L. 533-12 CMF].                                 │  │      citations inline)
│  │ ───────────────────────────────────────────────────────────────│  │
│  │ Sources                                                          │  │  ← strate 2 : cartes
│  │  ▸ L. 541-8-1 CMF  · CMF        [Voir le texte ▾] [Légifrance ↗]  │  │     (articles cités)
│  │  ▸ L. 533-12 CMF   · CMF        [Voir le texte ▾] [Légifrance ↗]  │  │
│  │ ───────────────────────────────────────────────────────────────│  │
│  │ Réponse appuyée sur 2 articles, 1 source       [ Copier ]        │  │  ← strate 3 : assise (§6)
│  └────────────────────────────────────────────────────────────────┘  │
│  Cet assistant est un outil d'aide à la recherche. Il ne constitue     │  ← disclaimer (mentions.py)
│  pas un conseil juridique. · À jour au … / loi de finances …          │  ← fraîcheur (si CGI cité)
│                                                                        │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │ ⓘ Les articles que j'ai retrouvés ne traitent pas de cette       │  │  ← état « je ne sais pas »
│  │   question. Je préfère ne pas répondre. (refus_hors_contexte)    │  │     bulle grisée, pas de
│  │   Vous pouvez reformuler, ou consulter Légifrance / l'AMF ↗      │  │     sources/confiance
│  └────────────────────────────────────────────────────────────────┘  │
├──────────────────────────────────────────────────────────────────────┤
│  [ Posez votre question réglementaire…                            ▷ ] │  ← st.chat_input
└──────────────────────────────────────────────────────────────────────┘
```

---

## 5. Les états de réponse à afficher (4 du moteur + 1 UI)

L'UI **distingue visuellement** les 4 statuts de `ReponseConforme.statut` — chaque refus dit une chose
différente à l'utilisateur — **plus** un **état d'erreur runtime** géré au niveau UI (le moteur n'a pas
rendu de `ReponseConforme` du tout : il a **levé** une exception).

| état | Sens | Rendu | Assise | Sources | Disclaimer/fraîcheur | Action proposée |
|---|---|---|---|---|---|---|
| `répondu` | réponse sourcée | bulle assistant 3 strates | oui (§6) | cartes des articles cités | oui (si applicable) | Copier |
| `refus_hors_corpus` | rien de pertinent dans le corpus (gate) | bulle grisée « je ne sais pas » | non | aucune | non | reformuler / lien officiel¹ |
| `refus_hors_contexte` | articles trouvés mais hors-sujet (déclin génération) | bulle grisée, libellé distinct | non | aucune | non | reformuler / lien officiel¹ |
| `refus_invérifiable` | pertinent mais un point reste insourçable | bulle « prudence », ton distinct | non | aucune | non | reformuler / préciser |
| **`erreur_runtime`** (UI) | appel Voyage/Anthropic en échec (réseau, 429 épuisé, crédits, clé) | bulle « incident technique » sobre, **distincte d'un refus** | non | aucune | non | réessayer plus tard |

¹ Le **message du moteur** (`texte`) ne suggère AUCUNE source externe (GEN-1 l'interdit). Le lien
générique Légifrance/AMF est du **chrome UI** ajouté hors de la réponse LLM (cf. D4 — **verrouillé**) —
il ne prétend pas pointer l'article exact, c'est une orientation.

Notes :
- Pour les refus, `citations`, `sources`, `disclaimer`, `fraicheur` sont vides → l'UI n'affiche ni
  cartes ni mentions. `niveau_confiance == "refus"`.
- `refus_invérifiable` mérite un ton à part (« j'ai trouvé du pertinent mais je ne peux pas le sourcer
  avec certitude ») — c'est rassurant sur la rigueur, pas un échec corpus.
- **`erreur_runtime` n'est PAS un refus** : ne jamais afficher « je ne sais pas » sur un incident
  technique (cela laisserait croire à une lacune du corpus). L'UI **entoure `repondre()` d'un
  try/except** ; sur exception (`RuntimeError` post-backoff, `CleApiManquante`, erreur réseau/SDK),
  elle rend cet état dédié, **mode dégradé** façon C3 (l'app ne crashe pas). La question reste dans le
  transcript, rejouable.
- `retry_effectue` / `anomalies` : **non affichés** (debug/métriques), pas pour l'utilisateur final.

---

## 6. Indicateur de confiance — calibration SEUIL_ELEVE (décision centrale)

**Tâche reportée du C4** : `RETRIEVAL_SEUIL_ELEVE` (0.70) est resté **non calibré**. La consigne :
calibrer hors-ligne **MAIS** d'abord valider que le signal supporte un badge à 3 niveaux — sinon
simplifier. Ne rien graver à l'aveugle.

### Constat empirique (offline, sur le cache des 33 questions in-scope)

Pour chaque question : `score_top1` (reranker) et nombre de **parents concordants** confrontés à
`confiance_attendue` (annotation experte du golden : 21 élevé / 11 moyen / 1 faible).

```
niveau attendu   n    score_top1 : min     médiane   max
élevé           21    0.328  ───────  0.707  ───────  0.934
moyen           11    0.484  ───────  0.770  ───────  0.961
faible           1    0.910  ───────  0.910  ───────  0.910
```

- **Accord heuristique actuelle (0.70 + ≥2 parents) vs attendu : 13/33 = 39 %.**
- **Plages totalement chevauchantes** : élevé [0.328 ; 0.934] ⊃ recouvre entièrement moyen [0.484 ; 0.961].
- **Médianes inversées** : élevé (0.707) **<** moyen (0.770) **<** faible (0.910). La **seule** question
  annotée « faible » a le **score le plus haut** du jeu.

### Conclusion

**Aucun seuil sur `score_top1` ne peut reproduire l'annotation** : le signal n'est pas seulement mal
calibré, il est **non monotone** par rapport au jugement attendu. Donc **calibrer `seuil_eleve` seul ne
peut PAS** rendre le badge fidèle. Pourquoi : `confiance_attendue` est un jugement d'expert sur la
**robustesse / couverture** du corpus pour la question ; le score reranker mesure la **qualité du
meilleur match**, pas la corroboration ni la complétude. (Même nature que l'angle mort FISC-1
« magnitude ≠ identité sémantique » acté au C4.)

### Recommandation (à confirmer avec cowork — D1)

Ne **pas** afficher un badge épistémique « élevé / moyen / faible » qu'on ne peut pas tenir, ni même un
jugement binaire (« corroboré » / « à vérifier ») qui sur-interprète encore le signal. **Orientation
retenue (à confirmer) : descriptif neutre.**

- **Option recommandée — descriptif neutre, sans jugement** : afficher un **fait observable**, pas une
  évaluation. Ex. « **Réponse appuyée sur N article(s), M source(s)** » (N = parents distincts cités,
  M = familles de source citées). Pas de badge couleur de valeur, pas de mot « confiance ». L'utilisateur
  voit l'assise factuelle et juge lui-même. C'est le plus honnête : rien qui dépasse ce qu'on observe.
  `seuil_eleve` **déprécié** (laissé en var d'env neutralisée, non gravée) ; seul `seuil_refus` (0.30,
  gravé) pilote le gate.
- **Variante B — 2 niveaux corroboration** (jugement binaire sobre) : « Corroboré (≥2 articles) » vert
  `#2B7A66` / « Source unique — à vérifier » orange `#C18A2B`. Reprend le hover de la cadrage, mais
  émet déjà un jugement. Repli si le descriptif neutre paraît trop sec à l'usage.
- **Variante C — garder 3 niveaux** : écarté — les données ci-dessus montrent qu'on tromperait
  l'utilisateur.

`confiance_attendue` du golden reste utile comme **référence d'éval** (analyse hors-ligne), pas comme
promesse runtime.

---

## 7. Garde-fous

- **SEC-1** : secrets via `os.environ` exclusivement, **jamais `st.secrets`**.
- **Anti-XSS sur sortie LLM** : le `texte` et les citations viennent du LLM → rendus via `st.markdown`
  **sans `unsafe_allow_html`**. `unsafe_allow_html=True` réservé au **bloc CSS statique** qu'on contrôle
  (pattern C3). Jamais d'injection HTML de contenu modèle.
- **RGPD** : **aucun stockage des questions utilisateur** au MVP (pas de SQLite des questions). Historique
  = `st.session_state` volatil, perdu à la fermeture. Logs éventuels = métriques anonymes (score, statut,
  latence), **jamais** le contenu. (Cadrage §11 RGPD + out-of-scope.)
- **Disclaimer non désactivable** : le disclaimer produit gravé est toujours présent ; le disclaimer/
  fraîcheur métier vient de `mentions.py` (déclenché par les sources réellement citées, FISC-2).
- **Invariants V4** : pas d'animation, pas d'emoji, monospace références d'article, densité généreuse.
- **Vocabulaire prudentiel** : déjà imposé par GEN-1 dans le moteur — l'UI ne réécrit rien.
- **Fail-fast** : clés + store `chroma/` non vide vérifiés avant la 1ʳᵉ question (sinon `st.error`+`st.stop`).

---

## 8. Tests & vérification

- **Logique pure extraite et testée offline** : mapping `statut → rendu`, choix du badge confiance
  (§6), filtrage des cartes sources (articles cités ⊆ hits), format du bloc « Copier » Markdown.
- **Calibration (si une variante numérique est retenue)** : test offline déterministe sur le cache,
  comme Piste B.
- **Pas de test UI automatisé** (continuité C1-C3) : revue visuelle locale `streamlit run app.py`
  **avant commit** (pattern `ui-validation-before-commit`).
- `pytest -q` reste **100 % offline et vert**.

---

## 9. Décisions à trancher (pour la revue cowork)

| # | Décision | Recommandation |
|---|---|---|
| **D1** | Indicateur de confiance : 3 niveaux calibrés / 2 niveaux corroboration / **descriptif neutre** | **Descriptif neutre** (à confirmer cowork) — « appuyée sur N articles, M sources », pas de jugement ; déprécier `seuil_eleve` |
| **D2** | Modèle de conversation : transcript stateless / multi-tours contextuel | **Transcript stateless** (le moteur est sans état ; cadrage §7) |
| **D3** | Branding : inline minimal au C5 / YAML tenant dès le C5 | **Inline minimal**, tenant YAML = **C6** (roadmap) |
| **D4** | Refus : lien officiel générique en chrome UI / rien | **Verrouillé** : lien officiel **générique** (Légifrance/AMF) en chrome UI, hors réponse LLM (respecte GEN-1) |
| **D5** | Sources affichées : tous les `hits` / seulement les articles **cités** | **Articles cités** (`sources`/`citations`), évite le bruit du sur-échantillon |
| **D6** | `k` (hits par question) | **5** (défaut moteur), inchangé |
| **D7** | Emplacement du code UI | `app.py` mince + module **pur** de rendu/format ; dégrouper si > 500 l (limite C3) |

---

## 10. Hors-scope C5 → renvoi C6

Tenant `cabinet-cgp.yaml` (branding + sélection sous-corpus) · déploiement Streamlit Cloud + secrets
root-level + URL stable · smoke end-to-end en ligne. Nice-to-have V2 : mémoire inter-sessions, mode
audit, export PDF, multi-corpus dynamique, auth.

---

## Annexe — rappel du contrat `ReponseConforme`

```python
@dataclass(frozen=True)
class ReponseConforme:
    question: str
    statut: "répondu" | "refus_hors_corpus" | "refus_hors_contexte" | "refus_invérifiable"
    texte: str                       # synthèse (prose + citations [réf] en ligne) OU message de refus
    niveau_confiance: str            # "élevé"|"moyen"|"faible" si répondu ; "refus" sinon  (→ reconçu §6)
    citations: tuple[str, ...]       # références effectivement citées (⊆ contexte, vérifiées)
    sources: tuple[str, ...]         # familles de source citées (CMF, CGI, Doctrine AMF, DDA…)
    disclaimer: str                  # composé par mentions.py (vide si refus)
    fraicheur: str                   # composé par mentions.py (vide si pas de CGI cité / refus)
    anomalies: tuple[Anomalie, ...]  # debug/métriques — NON affiché
    retry_effectue: bool             # debug/métriques — NON affiché
    hits: tuple[Hit, ...]            # chunks retenus (réf, source, score, texte, parent_texte, url…)
```
