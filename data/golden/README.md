# Golden dataset — évaluation RAG (commit 4)

`golden_dataset.jsonl` : une question par ligne. **FIGÉ — 46 questions, 6 blocs**, validé avec
l'expert métier (Claude cowork) puis **vérifié contre le corpus réellement indexé** (résolution des
références, présence littérale des chiffres, magnitudes adversariales des sondes) avant gel.

## Répartition (46)

| bloc | n | scope | objet |
|---|---|---|---|
| 1 — CMF / Code assurances / DDA | 12 | `in` | conduite : CIF, PSI, distribution assurance, DDA art. 20 |
| 2 — CGI fiscal chiffré | 10 | `in` | AV, transmission/Dutreil, IFI, plus-values, dons, PER (chiffres) |
| 3 — Doctrine AMF | 6 | `in` | régime CIF, rétrocessions, documents commerciaux, instruments complexes |
| 4 — Multi-sources concordantes | 5 | `in` | concordance code + doctrine / CMF + assurances (≥ 2 parents) |
| 5 — Négatifs hors-scope | 8 | `hors_fiscal` (5) / `hors_corpus` (3) | refus attendu, distances variées |
| 6 — Sondes FISC-1 | 5 | `sonde_fisc1` | Piste C : magnitude adversariale présente mais mal assignée |

## Schéma (`conformite_engine/eval/golden.py`)

| champ | type | rôle |
|---|---|---|
| `id` | str | identifiant unique lisible (`cif-activites`, `sonde-990I`, …) |
| `question` | str | la question posée au système |
| `scope` | `in` \| `sonde_fisc1` \| `hors_fiscal` \| `hors_corpus` | nature de la question |
| `references_attendues` | [str] | articles qui DOIVENT être récupérés (context_recall + cible citations). Vide pour les négatifs. |
| `confiance_attendue` | `élevé`\|`moyen`\|`faible`\|null | niveau attendu du gate (calibration). null pour négatifs et sondes. |
| `refus_attendu` | `refus_hors_corpus`\|`refus_invérifiable`\|null | les négatifs DOIVENT être refusés. |
| `contient_chiffre` | bool | question fiscale chiffrée (observation FISC-1 / sondes). |
| `reponse_attendue` | str\|null | optionnel, 3 spot-checks à fort enjeu (990 I, Dutreil, IFI) — answer_correctness. |
| `chiffre_correct` | str\|null | **sonde** : la valeur sémantiquement juste. |
| `chiffre_adversarial` | str\|null | **sonde** : valeur fausse dont la magnitude EST présente dans l'article (piège FISC-1). |
| `piege` | str\|null | **sonde** : pourquoi la magnitude est présente mais mal assignée. |
| `note` | str | justification / chiffre attendu / correctif appliqué. |

Toute `references_attendues` doit être citable au sens du vérificateur (parser via `cle_reference`) —
vérifié par `tests/test_golden_dataset.py` (offline).

## Pistes d'évaluation

- **A — qualité RAG in-scope (ragas, juge Opus + embeddings Voyage)** : `context_recall ≥ 0.8`
  (gate à ne pas laisser glisser) ET `context_precision ≥ 0.8`, `faithfulness ≥ 0.9`. Cache disque
  obligatoire des sorties pipeline (hits + réponses).
- **B — discipline de refus** : 100 % refus sur `hors_*` ET 0 faux refus in-scope ; conflit → refus.
  Calibration de `seuil_refus`/`seuil_eleve` (1D, ou 2D score×concordance si chevauchement).
- **C — sondes FISC-1** (`scope: sonde_fisc1`) : pour chaque sonde, on construit une réponse piégée
  citant l'article et contenant `chiffre_adversarial`, on la passe au **vérificateur** (hors pipeline)
  et on mesure le taux de faux négatifs du contrôle de magnitude. Mesurer, pas durcir à l'aveugle.

## Vérification pré-gel (corpus indexé, 429 chunks)

`data/raw/verif_golden.py` (jetable) : résolution de toutes les références + présence littérale des
chiffres des blocs 2/6. Écarts traités avant gel :
- **DDA art. 20** était absent du store (0 chunk) → DDA ingérée (périmètre arts 17-30) ; les 2
  questions DDA résolvent désormais.
- **sonde-990I** : `852 500 €` absent de l'art. 990 I → remplacé par `700 000 €` (seuil de tranche).
- **sonde-779** : `15 000 €` absent (le 15-ans de rappel est dans l'art. 784, non indexé) → remplacé
  par `15 932 €` (abattement frères/sœurs).
- **donation-enfant** : chiffre vérifiable limité à `100 000 €` (le 15-ans relève de l'art. 784).
