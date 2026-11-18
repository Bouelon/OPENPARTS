"""Validation des URL de dépôt et protection contre les requêtes vers le réseau interne."""

from __future__ import annotations

import pytest

from openparts.config import Settings
from openparts.repo_url import (
    RepoUrl,
    RepoUrlError,
    is_public_address,
    parse_configured_url,
    parse_repo_url,
    resolve_repo_host,
)

ALLOWED = ("github.com", "gitlab.com", "codeberg.org")


def parse(raw: str, insecure: tuple[str, ...] = ()) -> RepoUrl:
    return parse_repo_url(raw, allowed_hosts=ALLOWED, insecure_hosts=insecure)


@pytest.mark.parametrize(
    ("raw", "url"),
    [
        ("https://github.com/atelier/cale", "https://github.com/atelier/cale"),
        ("https://github.com/atelier/cale.git", "https://github.com/atelier/cale"),
        ("https://github.com/atelier/cale/", "https://github.com/atelier/cale"),
        (
            "  https://GitHub.com/Atelier/Cale-De_Porte.v2  ",
            "https://github.com/atelier/cale-de_porte.v2",
        ),
        ("https://codeberg.org/a/b", "https://codeberg.org/a/b"),
        ("HTTPS://gitlab.com/a/b", "https://gitlab.com/a/b"),
    ],
)
def test_url_acceptee_et_normalisee(raw: str, url: str) -> None:
    repo = parse(raw)
    assert repo.url == url
    assert repo.port == 443
    assert repo.slug == url.removeprefix("https://")
    assert repo.insecure is False


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", "vide"),
        ("http://github.com/a/b", "https://"),
        ("git@github.com:a/b.git", "https://"),
        ("ssh://github.com/a/b", "https://"),
        ("file:///etc/passwd", "https://"),
        ("https://example.com/a/b", "hôte non autorisé"),
        ("https://github.com.evil.com/a/b", "hôte non autorisé"),
        ("https://user:pass@github.com/a/b", "identifiants"),
        ("https://token@github.com/a/b", "identifiants"),
        ("https://github.com:8443/a/b", "port"),
        ("https://github.com:abc/a/b", "illisible"),
        ("https://github.com/a/b?x=1", "paramètres"),
        ("https://github.com/a/b#main", "fragment"),
        ("https://github.com/a", "chemin attendu"),
        ("https://github.com/a/b/c", "chemin attendu"),
        ("https://github.com//a/b", "chemin attendu"),
        ("https://github.com/a/../b", "chemin attendu"),
        ("https://github.com/../b", "invalide"),
        ("https://github.com/./b", "invalide"),
        ("https://github.com/-a/b", "invalide"),
        ("https://github.com/a b/c", "espace"),
        ("https://github.com/a\n/b", "contrôle"),
        ("https://github.com/a/\x00b", "contrôle"),
        ("https://github.com/é/b", "ASCII"),
        ("https://" + "a" * 600, "trop longue"),
        ("https:///a/b", "hôte"),
    ],
)
def test_url_refusee(raw: str, expected: str) -> None:
    with pytest.raises(RepoUrlError, match=expected):
        parse(raw)


def test_hote_de_developpement() -> None:
    repo = parse("http://git-examples:8080/openparts/cale", insecure=("git-examples",))
    assert repo.insecure is True
    assert repo.url == "http://git-examples:8080/openparts/cale"
    assert repo.port == 8080
    # Le schéma https et l'absence de port restent permis.
    assert parse("https://git-examples/a/b", insecure=("git-examples",)).port == 443


def test_un_hote_de_developpement_n_ouvre_pas_le_http_aux_autres() -> None:
    with pytest.raises(RepoUrlError, match="https://"):
        parse("http://github.com/a/b", insecure=("git-examples",))


# --------------------------------------------------------------------------- adresses


@pytest.mark.parametrize("address", ["140.82.121.4", "2606:50c0:8000::153", "1.1.1.1"])
def test_adresses_publiques(address: str) -> None:
    assert is_public_address(address)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.17.0.1",
        "192.168.1.1",
        "169.254.169.254",  # métadonnées des fournisseurs cloud
        "100.64.0.1",  # CGNAT
        "0.0.0.0",  # noqa: S104
        "224.0.0.1",
        "::1",
        "fc00::1",
        "fe80::1%eth0",
        "::ffff:10.0.0.1",  # IPv4 encapsulée dans IPv6
        "::ffff:127.0.0.1",
    ],
)
def test_adresses_non_publiques(address: str) -> None:
    assert not is_public_address(address)


def resolver_of(*addresses: str):  # type: ignore[no-untyped-def]
    async def resolve(host: str, port: int) -> list[str]:
        return list(addresses)

    return resolve


async def test_resolution_publique_prefere_ipv4() -> None:
    repo = parse("https://github.com/a/b")
    address = await resolve_repo_host(repo, resolver_of("2606:50c0:8000::153", "140.82.121.4"))
    assert address == "140.82.121.4"


@pytest.mark.parametrize(
    "addresses",
    [("10.0.0.5",), ("140.82.121.4", "127.0.0.1"), ("::1",), ("169.254.169.254",)],
)
async def test_resolution_vers_le_reseau_interne_refusee(addresses: tuple[str, ...]) -> None:
    repo = parse("https://github.com/a/b")
    with pytest.raises(RepoUrlError, match="non publique"):
        await resolve_repo_host(repo, resolver_of(*addresses))


async def test_hote_introuvable() -> None:
    repo = parse("https://github.com/a/b")
    with pytest.raises(RepoUrlError, match="introuvable"):
        await resolve_repo_host(repo, resolver_of())

    async def failing(host: str, port: int) -> list[str]:
        raise OSError("NXDOMAIN")

    with pytest.raises(RepoUrlError, match="introuvable"):
        await resolve_repo_host(repo, failing)


async def test_hote_de_developpement_peut_etre_interne() -> None:
    repo = parse("http://git-examples:8080/a/b", insecure=("git-examples",))
    assert await resolve_repo_host(repo, resolver_of("172.18.0.5")) == "172.18.0.5"


async def test_resolution_systeme() -> None:
    repo = parse("http://localhost:1/a/b", insecure=("localhost",))
    assert await resolve_repo_host(repo) in {"127.0.0.1", "::1"}


# --------------------------------------------------------------------------- forges ouvertes


def open_parse(raw: str, blocked: tuple[str, ...] = ()) -> RepoUrl:
    return parse_repo_url(raw, allowed_hosts=("*",), blocked_hosts=blocked)


@pytest.mark.parametrize(
    "raw",
    [
        "https://codeberg.org/atelier/cale",
        "https://git.atelier-camille.fr/camille/cale",  # Forgejo auto-hébergé
        "https://gitea.example.org/a/b",
        "https://framagit.org/a/b",
        "https://xn--forg-bpa.fr/a/b",  # nom de domaine internationalisé (punycode)
    ],
)
def test_toute_forge_publique(raw: str) -> None:
    assert open_parse(raw).url == raw


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://140.82.121.4/a/b", "pas une adresse IP"),
        ("https://[2606:50c0:8000::153]/a/b", "invalide"),
        ("https://forge/a/b", "nom de domaine invalide"),
        ("https://-forge.org/a/b", "nom de domaine invalide"),
        ("https://forge-.org/a/b", "nom de domaine invalide"),
        ("https://forge..org/a/b", "nom de domaine invalide"),
        ("https://forge.123/a/b", "nom de domaine invalide"),
        ("https://localhost/a/b", "nom de domaine invalide"),
        ("https://nas.local/a/b", "pas un nom de domaine public"),
        ("https://git.maison.lan/a/b", "pas un nom de domaine public"),
        ("https://forgejo.home.arpa/a/b", "pas un nom de domaine public"),
        ("https://git.corp.internal/a/b", "pas un nom de domaine public"),
        ("https://api.localhost/a/b", "pas un nom de domaine public"),
        ("https://forge.example/a/b", "pas un nom de domaine public"),
        ("https://git.abus.org/a/b", "forge bloquée"),
        ("https://abus.org/a/b", "forge bloquée"),
    ],
)
def test_forge_refusee(raw: str, expected: str) -> None:
    with pytest.raises(RepoUrlError, match=expected):
        open_parse(raw, blocked=("Abus.org",))


def test_le_blocage_ne_touche_pas_les_domaines_voisins() -> None:
    assert open_parse("https://pasabus.org/a/b", blocked=("abus.org",)).host == "pasabus.org"


def test_le_blocage_s_applique_aussi_a_une_liste() -> None:
    with pytest.raises(RepoUrlError, match="forge bloquée"):
        parse_repo_url(
            "https://github.com/a/b", allowed_hosts=ALLOWED, blocked_hosts=("github.com",)
        )


def test_un_hote_de_developpement_reste_permis() -> None:
    repo = parse_repo_url(
        "http://git-examples:8080/a/b", allowed_hosts=("*",), insecure_hosts=("git-examples",)
    )
    assert repo.insecure is True


def test_url_selon_la_configuration() -> None:
    settings = Settings.model_validate(
        {
            "database_url": "postgresql+asyncpg://u:p@db/x",
            "valkey_url": "redis://valkey:6379/0",
            "meili_url": "http://meili:7700",
            "meili_master_key": "cle",
            "s3_endpoint_url": "http://s3:3900",
            "s3_access_key_id": "id",
            "s3_secret_access_key": "secret",
            "blocked_git_hosts": ("abus.org",),
        }
    )
    assert parse_configured_url("https://git.atelier.fr/a/b", settings).host == "git.atelier.fr"
    with pytest.raises(RepoUrlError, match="forge bloquée"):
        parse_configured_url("https://abus.org/a/b", settings)
