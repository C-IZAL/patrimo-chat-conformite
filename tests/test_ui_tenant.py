"""Tests offline du loader tenant (validation défensive, fail-fast — aucun réseau)."""
from __future__ import annotations

import pytest

from ui.tenant import ConfigTenant, ConfigTenantInvalide, charger_config_tenant

_VALIDE = """\
meta:
  slug: cabinet-cgp
branding:
  nom_cabinet: "Cabinet CGP"
  lien_officiel_url: "https://www.legifrance.gouv.fr"
"""


def _ecrire(tmp_path, contenu: str):
    p = tmp_path / "tenant.yaml"
    p.write_text(contenu, encoding="utf-8")
    return p


def test_charge_un_yaml_valide(tmp_path):
    cfg = charger_config_tenant(_ecrire(tmp_path, _VALIDE))
    assert cfg == ConfigTenant(
        slug="cabinet-cgp", nom_cabinet="Cabinet CGP",
        lien_officiel_url="https://www.legifrance.gouv.fr",
    )


def test_lien_officiel_optionnel(tmp_path):
    contenu = 'meta:\n  slug: x\nbranding:\n  nom_cabinet: "X"\n'
    assert charger_config_tenant(_ecrire(tmp_path, contenu)).lien_officiel_url == ""


def test_fichier_absent_leve_invalide(tmp_path):
    with pytest.raises(ConfigTenantInvalide):
        charger_config_tenant(tmp_path / "absent.yaml")


def test_nom_cabinet_manquant_leve_invalide(tmp_path):
    contenu = 'meta:\n  slug: x\nbranding:\n  lien_officiel_url: "https://x"\n'
    with pytest.raises(ConfigTenantInvalide):
        charger_config_tenant(_ecrire(tmp_path, contenu))


def test_branding_manquant_leve_invalide(tmp_path):
    with pytest.raises(ConfigTenantInvalide):
        charger_config_tenant(_ecrire(tmp_path, "meta:\n  slug: x\n"))


def test_yaml_mal_forme_leve_invalide(tmp_path):
    # parse en chaîne, pas en dict → invalide (pas de stack trace yaml qui fuit)
    with pytest.raises(ConfigTenantInvalide):
        charger_config_tenant(_ecrire(tmp_path, "juste une chaine"))


def test_facade_expose_le_loader():
    import ui
    for nom in ("ConfigTenant", "ConfigTenantInvalide", "charger_config_tenant"):
        assert hasattr(ui, nom), nom
