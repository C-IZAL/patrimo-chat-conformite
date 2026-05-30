# PATRIMO Chat Conformité

Assistant conversationnel **RAG** sur la réglementation des conseillers en gestion de patrimoine (CGP)
français : **AMF + CIF + DDA**. Chaque réponse est sourcée article par article, accompagnée d'un
indicateur de confiance, et l'assistant assume de dire « je ne sais pas » plutôt que d'inventer.
Hallucination zéro tolérance, garantie par trois couches déterministes (gate de confiance, constraint
au prompt, vérificateur de citations programmatique).

4ᵉ produit de la gamme PATRIMO, le premier sur une architecture RAG (retrieval-augmented generation).

## État

**Commit 1 — ingestion + indexation (phase mini-corpus).** En cours. On valide les 3 chunkers custom
et l'embedding sur un échantillon avant toute ingestion grandeur nature.

## Stack

Python 3.12 · Chroma (vector store local persisté) · Voyage-3-large (embedding, fallback OpenAI) ·
Anthropic SDK (génération, commit 3) · ragas (évaluation, commit 4) · Streamlit (UI, commit 5).
Sources officielles : API Légifrance via PISTE (codes), EUR-Lex (DDA), plan de classement AMF (doctrine).

## Démarrage

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # renseigner VOYAGE_API_KEY + PISTE_*

pytest -q                                        # tests offline
python -m conformite_engine.ingestion.smoke_index  # indexation + retrieval brut (mini-corpus)
```

## Architecture

Moteur générique `conformite_engine/` (zéro terme cabinet — le corpus EST le métier), branding et
sélection de sous-corpus en `tenants/<cabinet>.yaml`. Voir `CLAUDE.md` pour le détail des règles dures
et le layout.

## Avertissement

Cet outil est une aide à la recherche réglementaire. Il ne constitue pas un conseil juridique.
Vérifiez auprès des textes officiels avant toute décision.
