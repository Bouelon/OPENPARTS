"""Licences acceptées et caractère libre d'une expression SPDX."""

from __future__ import annotations

import pytest

from openparts.manifest import LicenseError, analyze_license
from openparts.manifest.licenses import ACCEPTED_LICENSES, FREE_LICENSES, NON_COMMERCIAL_LICENSES


def test_listes_coherentes() -> None:
    assert FREE_LICENSES.isdisjoint(NON_COMMERCIAL_LICENSES)
    assert all("-ND-" not in key for key in ACCEPTED_LICENSES)
    assert all("-NC-" in key for key in NON_COMMERCIAL_LICENSES)


@pytest.mark.parametrize("key", sorted(ACCEPTED_LICENSES))
def test_chaque_licence_acceptee_est_un_identifiant_spdx(key: str) -> None:
    assert analyze_license(key).expression == key


@pytest.mark.parametrize(
    ("expression", "normalized", "licenses", "free"),
    [
        ("mit", "MIT", ("MIT",), True),
        ("GPL-3.0+", "GPL-3.0-or-later", ("GPL-3.0-or-later",), True),
        ("CC-BY-NC-SA-4.0", "CC-BY-NC-SA-4.0", ("CC-BY-NC-SA-4.0",), False),
        ("MIT OR CC-BY-NC-4.0", "MIT OR CC-BY-NC-4.0", ("MIT", "CC-BY-NC-4.0"), True),
        ("MIT AND CC-BY-NC-4.0", "MIT AND CC-BY-NC-4.0", ("MIT", "CC-BY-NC-4.0"), False),
        (
            "GPL-3.0-or-later WITH Classpath-exception-2.0",
            "GPL-3.0-or-later WITH Classpath-exception-2.0",
            ("GPL-3.0-or-later",),
            True,
        ),
        (
            "(MIT OR CC-BY-NC-4.0) AND CC-BY-SA-4.0",
            "(MIT OR CC-BY-NC-4.0) AND CC-BY-SA-4.0",
            ("MIT", "CC-BY-NC-4.0", "CC-BY-SA-4.0"),
            True,
        ),
    ],
)
def test_expressions_acceptees(
    expression: str, normalized: str, licenses: tuple[str, ...], free: bool
) -> None:
    info = analyze_license(expression)
    assert info.expression == normalized
    assert info.licenses == licenses
    assert info.is_free is free


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("", "vide"),
        ("Foo-1.0", "identifiant SPDX inconnu : « Foo-1.0 »"),
        ("LicenseRef-maison", "identifiant SPDX inconnu"),
        ("CC-BY-ND-4.0", "non acceptée"),
        ("Elastic-2.0", "non acceptée"),
        ("MIT OR CC-BY-ND-4.0", "« CC-BY-ND-4.0 »"),
        ("MIT AND", "mal formée"),
        ("(MIT", "mal formée"),
    ],
)
def test_expressions_refusees(expression: str, expected: str) -> None:
    with pytest.raises(LicenseError, match=expected.replace("(", r"\(")):
        analyze_license(expression)
