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
LIBELLE_COPIE = "Copier la réponse"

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
