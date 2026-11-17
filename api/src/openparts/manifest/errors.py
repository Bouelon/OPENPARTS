"""Erreurs du manifeste, présentées de façon lisible.

Une :class:`ManifestError` regroupe toutes les erreurs trouvées dans un
fichier, chacune avec son emplacement (``parameters[1].min``) et, si possible,
son numéro de ligne. Les messages de Pydantic sont traduits en français.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pydantic_core import ErrorDetails

Location = tuple[str | int, ...]


@dataclass(frozen=True, slots=True)
class ManifestIssue:
    """Une erreur précise dans un manifeste."""

    location: Location
    message: str
    line: int | None = None

    @property
    def path(self) -> str:
        """Emplacement lisible, par exemple ``parameters[1].min``."""
        return format_location(self.location)

    def format(self, source: str) -> str:
        """Rendu d'une ligne : ``piece.yaml, ligne 12, parameters[1].min : …``."""
        where = [source]
        if self.line is not None:
            where.append(f"ligne {self.line}")
        if self.location:
            where.append(self.path)
        return f"{', '.join(where)} : {self.message}"

    def to_dict(self) -> dict[str, Any]:
        """Forme sérialisable, pour l'API et les journaux de jobs."""
        return {"path": self.path, "line": self.line, "message": self.message}


class ManifestError(ValueError):
    """Manifeste illisible ou invalide. ``str(erreur)`` liste toutes les erreurs."""

    def __init__(self, issues: Sequence[ManifestIssue], source: str = "piece.yaml") -> None:
        self.issues: tuple[ManifestIssue, ...] = tuple(issues)
        self.source = source
        super().__init__(self._render())

    def _render(self) -> str:
        count = len(self.issues)
        title = f"{self.source} : 1 erreur" if count == 1 else f"{self.source} : {count} erreurs"
        lines = [f"  - {issue.format(self.source)}" for issue in self.issues]
        return "\n".join([title, *lines])


def format_location(location: Location) -> str:
    """``("parameters", 1, "min")`` → ``parameters[1].min``."""
    out = ""
    for part in location:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else part
    return out


# --------------------------------------------------------------------------- traduction

_TYPE_NAMES = {
    "string": "un texte",
    "int": "un entier",
    "float": "un nombre",
    "bool": "un booléen (true ou false)",
    "list": "une liste",
    "dict": "un objet (clé: valeur)",
    "model": "un objet (clé: valeur)",
}

_HINTS: dict[str, str] = {
    # Champs souvent mal typés par YAML.
    "version": ' ; mettez la version entre guillemets si besoin, par exemple « "1.0.0" »',
}


def _describe(value: object) -> str:
    match value:
        case bool():
            return f"booléen {str(value).lower()}"
        case int():
            return f"entier {value}"
        case float():
            return f"nombre {value}"
        case str():
            return f"texte « {value} »"
        case list():
            return "une liste"
        case dict():
            return "un objet"
        case None:
            return "une valeur vide"
        case _:
            return f"{type(value).__name__} {value}"


def translate_error(error: ErrorDetails) -> str:  # noqa: PLR0911, PLR0912 (table de traduction)
    """Traduit une erreur Pydantic en message français."""
    kind = error["type"]
    ctx: dict[str, Any] = dict(error.get("ctx") or {})
    received = error.get("input")
    last = error["loc"][-1] if error["loc"] else ""
    hint = _HINTS.get(str(last), "")

    if kind == "manifest":  # erreurs déjà rédigées en français par nos validateurs
        return error["msg"]
    if kind == "missing":
        return "champ obligatoire manquant"
    if kind == "extra_forbidden":
        return "champ inconnu (vérifiez l'orthographe ; voir spec/README.md)"
    for suffix, expected in _TYPE_NAMES.items():
        if kind in (f"{suffix}_type", f"{suffix}_parsing", f"{suffix}_attributes_type"):
            return f"doit être {expected} (reçu : {_describe(received)}){hint}"
    if kind == "int_from_float":
        return f"doit être un entier (reçu : {_describe(received)})"
    if kind == "string_too_short":
        return "ne doit pas être vide"
    if kind == "string_too_long":
        return f"trop long : {ctx.get('max_length')} caractères au plus"
    if kind == "string_pattern_mismatch":
        return f"format invalide (reçu : {_describe(received)})"
    if kind == "too_short":
        minimum = ctx.get("min_length")
        return f"doit contenir au moins {minimum} élément{'s' if minimum != 1 else ''}"
    if kind == "too_long":
        return f"trop d'éléments : {ctx.get('max_length')} au plus"
    if kind == "greater_than":
        return f"doit être strictement supérieur à {ctx.get('gt')} (reçu : {received})"
    if kind == "greater_than_equal":
        return f"doit être supérieur ou égal à {ctx.get('ge')} (reçu : {received})"
    if kind == "less_than":
        return f"doit être strictement inférieur à {ctx.get('lt')} (reçu : {received})"
    if kind == "less_than_equal":
        return f"doit être inférieur ou égal à {ctx.get('le')} (reçu : {received})"
    if kind == "finite_number":
        return "doit être un nombre fini"
    if kind in ("enum", "literal_error"):
        expected = str(ctx.get("expected", "")).replace("' or '", "', '")
        return f"valeur non permise : {_describe(received)}. Valeurs possibles : {expected}"
    if kind == "value_error" and "email" in str(ctx.get("reason", "")).lower() + error["msg"]:
        return f"adresse électronique invalide : {_describe(received)}"
    if kind == "value_error":
        return f"valeur invalide : {ctx.get('reason') or error['msg']}"
    return error["msg"]
