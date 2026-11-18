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


PROVIDERS = (
    '[{"id": "github", "kind": "github", "host": "GitHub.com", "client_id": "a",'
    ' "client_secret": "s1"},'
    ' {"id": "codeberg", "kind": "forgejo", "host": "codeberg.org", "name": "Codeberg",'
    ' "client_id": "b", "client_secret": "s2"}]'
)


def test_forges_de_connexion(env: pytest.MonkeyPatch) -> None:
    assert Settings().auth_enabled is False  # ni clé ni fournisseur
    env.setenv("OPENPARTS_OAUTH_PROVIDERS", PROVIDERS)
    assert Settings().auth_enabled is False  # pas de clé
    env.setenv("OPENPARTS_SECRET_KEY", "c" * 32)
    settings = Settings()
    assert settings.auth_enabled is True
    github = settings.provider("github")
    assert github is not None
    assert github.host == "github.com"
    assert github.client_secret.get_secret_value() == "s1"
    assert "s1" not in repr(settings)
    assert settings.provider("codeberg") is not None
    assert settings.provider("inconnu") is None


@pytest.mark.parametrize(
    ("variable", "value", "message"),
    [
        ("OPENPARTS_SECRET_KEY", "courte", "32 caractères"),
        (
            "OPENPARTS_OAUTH_PROVIDERS",
            '[{"id": "Git Hub", "kind": "github", "host": "github.com", "client_id": "a",'
            ' "client_secret": "s"}]',
            "identifiant",
        ),
        (
            "OPENPARTS_OAUTH_PROVIDERS",
            '[{"id": "a", "kind": "bitbucket", "host": "b.org", "client_id": "a",'
            ' "client_secret": "s"}]',
            "kind",
        ),
        (
            "OPENPARTS_OAUTH_PROVIDERS",
            '[{"id": "a", "kind": "github", "host": "github.com", "client_id": "a",'
            ' "client_secret": "s"}, {"id": "a", "kind": "gitlab", "host": "gitlab.com",'
            ' "client_id": "b", "client_secret": "t"}]',
            "en double",
        ),
    ],
)
def test_configuration_de_connexion_invalide(
    env: pytest.MonkeyPatch, variable: str, value: str, message: str
) -> None:
    env.setenv(variable, value)
    with pytest.raises(ValidationError, match=message):
        Settings()


def test_variables_de_connexion_vides(env: pytest.MonkeyPatch) -> None:
    """Docker Compose passe des variables vides quand rien n'est configuré."""
    env.setenv("OPENPARTS_SECRET_KEY", "")
    env.setenv("OPENPARTS_OAUTH_PROVIDERS", "[]")
    settings = Settings()
    assert settings.secret_key is None
    assert settings.oauth_providers == ()
    assert settings.auth_enabled is False


def test_proxys_de_confiance(env: pytest.MonkeyPatch) -> None:
    assert "172.16.0.0/12" in Settings().trusted_proxies
    env.setenv("OPENPARTS_TRUSTED_PROXIES", "10.0.0.0/8, 203.0.113.10")
    assert Settings().trusted_proxies == ("10.0.0.0/8", "203.0.113.10")
    env.setenv("OPENPARTS_TRUSTED_PROXIES", "10.0.0.0/8,pas-un-reseau")
    with pytest.raises(ValidationError, match="réseau invalide"):
        Settings()
