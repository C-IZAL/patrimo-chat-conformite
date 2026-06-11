"""Couche de présentation du chatbot (commit 5) — façade pure.

Ré-exporte les fonctions/données de rendu PURES (testables offline) + le loader tenant (commit 6).
`app.py` importe d'ici. La couche UI dépend du moteur (`conformite_engine`) ; le moteur, lui, ignore
l'UI (reste agnostique de la présentation).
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
    nettoyer_texte_source,
)
from .tenant import ConfigTenant, ConfigTenantInvalide, charger_config_tenant

__all__ = [
    "CarteSource",
    "ConfigTenant",
    "ConfigTenantInvalide",
    "ModeleAffichage",
    "bloc_copie_markdown",
    "cartes_sources",
    "charger_config_tenant",
    "est_refus",
    "libelle_assise",
    "modele_affichage",
    "modele_erreur_runtime",
    "montre_lien_officiel",
    "nettoyer_texte_source",
    "textes",
]
