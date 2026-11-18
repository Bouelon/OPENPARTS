"""Tests de la configuration lue depuis l'environnement."""

from __future__ import annotations

import os

import pytest
from pydantic import ValidationError

from openparts.config import Settings

BASE_ENV = {
    "OPENPARTS_DATABASE_URL": "postgresql+asyncpg://u:p@db:5432/openparts",
    "OPENPARTS_VALKEY_URL": "redis://valkey:6379/0",
    "OPENPARTS_MEILI_URL": "http://meilisearch:7700",
    "OPENPARTS_MEILI_MASTER_KEY": "cle-meili",
    "OPENPARTS_S3_ENDPOINT_URL": "http://garage:3900",
    "OPENPARTS_S3_ACCESS_KEY_ID": "GK0123",
    "OPENPARTS_S3_SECRET_ACCESS_KEY": "valeur-confidentielle",
}


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for key in list(os.environ):
        if key.startswith("OPENPARTS_"):
            monkeypatch.delenv(key)
    for key, value in BASE_ENV.items():
        monkeypatch.setenv(key, value)
    return monkeypatch


@pytest.mark.usefixtures("env")
def test_lit_les_variables_et_applique_les_valeurs_par_defaut() -> None:
    settings = Settings()
    assert str(settings.database_url).startswith("postgresql+asyncpg://")
    assert settings.build_timeout_s == 120
    assert settings.allowed_git_hosts == ("*",)  # toute forge publique
    assert settings.blocked_git_hosts == ()
    assert settings.recheck_interval_h == 6
    assert settings.source_missing_after == 3
    assert settings.s3_bucket == "openparts"


@pytest.mark.usefixtures("env")
def test_les_secrets_ne_sont_pas_affiches() -> None:
    settings = Settings()
    assert "valeur-confidentielle" not in repr(settings)
    assert settings.s3_secret_access_key.get_secret_value() == "valeur-confidentielle"


def test_hotes_git_autorises_depuis_une_liste(env: pytest.MonkeyPatch) -> None:
    env.setenv("OPENPARTS_ALLOWED_GIT_HOSTS", " GitHub.com, codeberg.org ,")
    assert Settings().allowed_git_hosts == ("github.com", "codeberg.org")


def test_forges_bloquees_depuis_une_liste(env: pytest.MonkeyPatch) -> None:
    env.setenv("OPENPARTS_BLOCKED_GIT_HOSTS", "Abus.example.org,")
    assert Settings().blocked_git_hosts == ("abus.example.org",)


def test_variable_obligatoire_manquante(env: pytest.MonkeyPatch) -> None:
    env.delenv("OPENPARTS_MEILI_MASTER_KEY")
    with pytest.raises(ValidationError, match="meili_master_key"):
        Settings()


def test_pilote_de_base_impose(env: pytest.MonkeyPatch) -> None:
    env.setenv("OPENPARTS_DATABASE_URL", "postgresql://u:p@db/openparts")
    with pytest.raises(ValidationError, match="database_url"):
        Settings()


@pytest.mark.usefixtures("env")
def test_hotes_de_developpement_interdits_en_production(env: pytest.MonkeyPatch) -> None:
    env.setenv("OPENPARTS_INSECURE_GIT_HOSTS", "git-examples")
    assert Settings().insecure_git_hosts == ("git-examples",)
    env.setenv("OPENPARTS_ENVIRONMENT", "production")
    with pytest.raises(ValidationError, match="interdit en production"):
        Settings()
