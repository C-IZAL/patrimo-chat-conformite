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
