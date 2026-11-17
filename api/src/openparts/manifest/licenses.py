"""Licences acceptées dans le catalogue.

Le champ ``license`` d'un manifeste est une expression SPDX
(``MIT``, ``CC-BY-SA-4.0``, ``MIT OR Apache-2.0``…). Chaque licence citée doit
appartenir à la liste ci-dessous : des licences libres ou ouvertes adaptées au
logiciel, au matériel ou aux contenus. Les licences « NC » (pas d'usage
commercial) sont acceptées mais signalées comme non libres. Les licences « ND »
(pas de modification) sont refusées, car elles interdisent les forks.

Les identifiants SPDX sont insensibles à la casse : ``mit`` est normalisé en
``MIT``.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING

from license_expression import ExpressionError, get_spdx_licensing

if TYPE_CHECKING:
    from license_expression import Licensing

#: Licences libres : autorisent usage, modification et redistribution sans restriction d'usage.
FREE_LICENSES: frozenset[str] = frozenset(
    {
        # Domaine public et équivalents
        "CC0-1.0",
        "Unlicense",
        "0BSD",
        # Creative Commons (contenus, modèles)
        "CC-BY-3.0",
        "CC-BY-4.0",
        "CC-BY-SA-3.0",
        "CC-BY-SA-4.0",
        # Logiciel permissif
        "MIT",
        "ISC",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "Apache-2.0",
        "Zlib",
        # Logiciel copyleft
        "MPL-2.0",
        "LGPL-2.1-only",
        "LGPL-2.1-or-later",
        "LGPL-3.0-only",
        "LGPL-3.0-or-later",
        "GPL-2.0-only",
        "GPL-2.0-or-later",
        "GPL-3.0-only",
        "GPL-3.0-or-later",
        "AGPL-3.0-only",
        "AGPL-3.0-or-later",
        # Matériel libre
        "CERN-OHL-P-2.0",
        "CERN-OHL-W-2.0",
        "CERN-OHL-S-2.0",
        "TAPR-OHL-1.0",
        "SHL-0.51",
    }
)

#: Licences acceptées mais non libres (usage commercial interdit).
NON_COMMERCIAL_LICENSES: frozenset[str] = frozenset(
    {
        "CC-BY-NC-3.0",
        "CC-BY-NC-4.0",
        "CC-BY-NC-SA-3.0",
        "CC-BY-NC-SA-4.0",
    }
)

ACCEPTED_LICENSES: frozenset[str] = FREE_LICENSES | NON_COMMERCIAL_LICENSES


@dataclass(frozen=True, slots=True)
class LicenseInfo:
    """Résultat de l'analyse d'une expression de licence."""

    expression: str
    """Expression normalisée (casse SPDX officielle)."""
    licenses: tuple[str, ...]
    """Identifiants des licences citées, sans les exceptions (``WITH …``)."""
    is_free: bool
    """Vrai si l'expression permet un usage libre (au moins une branche « OR » libre)."""


class LicenseError(ValueError):
    """Expression de licence invalide ou refusée. Le message est destiné à l'utilisateur."""


@lru_cache(maxsize=1)
def _licensing() -> Licensing:
    return get_spdx_licensing()


def analyze_license(expression: str) -> LicenseInfo:
    """Valide une expression SPDX et vérifie que ses licences sont acceptées.

    Lève :class:`LicenseError` avec un message en français sinon.
    """
    licensing = _licensing()
    text = expression.strip()
    if not text:
        raise LicenseError("l'expression de licence est vide")
    try:
        info = licensing.validate(text)
    except (ExpressionError, AttributeError) as exc:
        # validate() peut lever sur certaines expressions mal formées.
        raise LicenseError(f"expression SPDX mal formée : « {text} »") from exc

    if info.invalid_symbols:
        unknown = ", ".join(f"« {s} »" for s in info.invalid_symbols if s)
        if unknown:
            raise LicenseError(
                f"identifiant SPDX inconnu : {unknown} "
                "(liste officielle : https://spdx.org/licenses/)"
            )
        raise LicenseError(f"expression SPDX mal formée : « {text} »")
    if info.errors or info.normalized_expression is None:
        raise LicenseError(f"expression SPDX mal formée : « {text} »")

    parsed = licensing.parse(info.normalized_expression)
    symbols = licensing.license_symbols(parsed, decompose=True)
    keys = tuple(dict.fromkeys(s.key for s in symbols if not getattr(s, "is_exception", False)))
    refused = [k for k in keys if k not in ACCEPTED_LICENSES]
    if refused:
        names = ", ".join(f"« {k} »" for k in refused)
        raise LicenseError(
            f"licence non acceptée dans le catalogue : {names}. "
            "Seules les licences libres ou ouvertes sont acceptées "
            "(voir spec/README.md, section « Licences »)"
        )

    return LicenseInfo(
        expression=str(info.normalized_expression),
        licenses=keys,
        is_free=_is_free(str(info.normalized_expression)),
    )


def _is_free(expression: str) -> bool:
    """Une expression est libre si l'on peut choisir une combinaison de licences libres.

    ``MIT OR CC-BY-NC-4.0`` est libre (on peut choisir MIT) ;
    ``MIT AND CC-BY-NC-4.0`` ne l'est pas.
    """
    licensing = _licensing()
    parsed = licensing.parse(expression)
    simplified = licensing.dnf(parsed)  # forme normale disjonctive : OU de ET
    is_or = getattr(simplified, "operator", None) == " OR "
    branches = simplified.args if is_or else (simplified,)
    for branch in branches:
        branch_symbols = licensing.license_symbols(branch, decompose=True)
        branch_keys = [s.key for s in branch_symbols if not getattr(s, "is_exception", False)]
        if all(k in FREE_LICENSES for k in branch_keys):
            return True
    return False
