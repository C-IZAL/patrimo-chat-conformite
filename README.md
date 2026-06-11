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

Moteur générique `conformite_engine/` (zéro terme cabinet — le corpus EST le métier) ; couche de
présentation `ui/` ; branding du cabinet dans `tenants/<cabinet>.yaml`. Détails techniques, garde-fous
gravés, roadmap et runbooks : voir `CLAUDE.md`.
