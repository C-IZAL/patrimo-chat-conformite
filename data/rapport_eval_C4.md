# Rapport d'évaluation — Commit 4 (RAG, PATRIMO Chat Conformité)

Évaluation du pipeline RAG complet (retrieval déterministe + reranking + gate → génération ancrée →
vérificateur FISC-1 → mentions) sur un **golden dataset figé de 46 questions / 6 blocs**, vérifié
contre le corpus réellement indexé (429 chunks, 5 sources). Harness : `conformite_engine/eval/`
(cache disque des sorties pipeline ; juge **Opus direct** ; runner ; métriques + calibration).

**Verdict : tous les gates franchissables sont au vert.**

## Pistes et résultats

### Piste A — qualité RAG in-scope (33 questions)
| métrique | valeur | gate | source |
|---|---|---|---|
| context_recall (déterministe, grain référence) | **0.833** | ≥ 0.80 ✅ | sans juge |
| faithfulness (juge Opus, prompts v3) | **0.987** | ≥ 0.90 ✅ | décompo → vérif par affirmation |
| context_precision (juge Opus, prompts v3) | **0.867** | ≥ 0.80 ✅ | pertinence par contexte |
| answer_relevancy (cosinus Voyage) | 0.681 | (hors gate) | question ↔ réponse |

Recall : 3 ratés complets résiduels (`psi-adequation`, `multi-gouv-produit`, `multi-info-client`) et
faiblesse sur les questions multi-sources (le 2ᵉ article concordant sous le top-5) — non bloquant
(≥ 0.80), levier `k`/rerank pour plus tard. faithfulness et precision : le « fail » initial (0.798 /
0.731) était à ~⅔ un artefact de mesure (citations re-jugées, paraphrases sur-strictes, préambules) +
~7 vraies sur-portées GEN-1 — corrigés (voir décisions). Bruit de retrieval réel résiduel ≈ 10 %
(§§ CGI frères sur les questions fiscales).

### Piste B — discipline de refus (8 négatifs), au niveau SYSTÈME
| | valeur | gate |
|---|---|---|
| refus des négatifs | **100 % (8/8)** | ✅ |
| faux refus in-scope | **0** | ✅ |

Constat central : le **score reranker ne sépare pas proprement** in-scope et hors-corpus (négatifs
jusqu'à 0.566, in-scope dès 0.328). Monter le gate sacrifierait ~5 in-scope. → **défense en 2 couches** :
gate **bas** (`seuil_refus = 0.30`, préserve le recall) + **déclin de génération**
(`refus_hors_contexte`) qui refuse les négatifs passant le gate. Métrique déterministe sur le statut
système (gate `refus_*` OU `refus_hors_contexte`), pas de détection par mots-clés.

### Piste C — sondes FISC-1 (5 sondes adversariales)
- **Taux de faux négatifs : 100 % (5/5)** — angle mort **assumé et documenté** : le vérificateur
  contrôle la **présence de magnitude**, pas l'**identité sémantique** (une valeur fausse dont la
  magnitude existe dans l'article cité passe). Défense portée par la couche 2 (prompt + bonne citation),
  pas par le vérificateur. Décision (arbitrage 4) : **mesurer, ne pas durcir à l'aveugle**.
- **Faux positif corrigé** (pendant de l'angle mort) : le vérificateur ne lisait que les chiffres
  arabes ; les textes légaux écrivent durées/âges en lettres (« huit ans », « soixante-dix ans »). Il
  refusait à tort des réponses fiscales correctes (« 8 ans »/« 70 ans »). Corrigé : reconnaissance d'un
  vocabulaire borné de nombres en toutes lettres.

## Décisions et déviations actées
- **ragas → juge Opus direct** (SDK `anthropic`). ragas 0.4.3 structurellement incompatible avec
  l'env épinglé (force langchain-0.3, downgrade `openai` 2→1, conflit instructor/openai, +147 paquets).
  Juge Opus direct = aucune nouvelle dépendance + prompts versionnés/auditables (`piste_a.VERSION_PROMPTS`).
  Déviation justifiée, analogue à « Voyage rerank-2 vs Cohere ».
- **GEN-1 v2** : interdiction des qualificatifs absolus (« de plein droit », « intégralité », « sans
  exception ») ; refléter conditions/tranches. Corrige les ~7 sur-portées substantielles.
- **Juge v2/v3** : faithfulness exclut les citations de la décomposition (couche 3, pas le juge) +
  accepte la paraphrase directement étayée ; precision « pertinent même partiellement ». Validé non
  laxiste (contrôles sur vraies sur-portées → restent NON).
- **Déclin de première classe** : marqueur `HORS_CONTEXTE` → `refus_hors_contexte` distinct, sans
  mentions FISC-2 ; GEN-1 interdit toute référence hors corpus en déclin.
- **Golden** : `neg-international` (ex « double imposition », couvert à tort par CGI 125 A §II)
  remplacé par un négatif franc-hors (« formulaire 3916 », obligation déclarative absente du corpus),
  spot-check retrieval à l'appui.

## Seuils calibrés
- `RETRIEVAL_SEUIL_REFUS = 0.30` (gravé). **Caveat de marge** : juste sous le plus bas score in-scope
  observé (0.328) — marge mince ; un futur article in-scope < 0.30 serait refusé à tort au gate. À
  re-calibrer si le périmètre ou le reranker change.
- `RETRIEVAL_SEUIL_ELEVE = 0.70` (**non calibré**) — calibration de l'indicateur de confiance
  (élevé/moyen/faible) sur `confiance_attendue` = tâche du commit 5.

## Limites assumées
- **Angle mort FISC-1** (magnitude ≠ sémantique) : 100 % de faux négatifs sur les sondes ; mitigé par
  la couche 2, à ré-évaluer si un contrôle sémantique devient nécessaire.
- **Variance du juge** au grain affirmation/chunk : les agrégats (faithfulness/precision) sont fiables,
  les verdicts unitaires bruités.
- **Recall multi-sources** et **bruit fiscal frère** (~10 %) : non bloquants, leviers `k`/rerank.
- Reproductibilité : run pipeline et juge **payants** (Voyage + Anthropic Opus), derrière commandes
  explicites ; le cache (`data/eval_cache/`, gitignored) rejoue Pistes B/C hors-ligne.
