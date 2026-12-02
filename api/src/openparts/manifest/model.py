"""Modèle Pydantic du manifeste ``piece.yaml``.

Ce modèle est la source de vérité : le JSON Schema publié dans
``spec/piece.schema.json`` en est généré (``openparts-manifest export-schema``).
La documentation des champs se trouve dans ``spec/README.md``.

Règle générale : le modèle est strict (champs inconnus refusés, pas de
conversion implicite de type) pour que les fautes de frappe soient signalées
plutôt qu'ignorées. Chaque erreur porte un message en français.
"""

from __future__ import annotations

import math
import re
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Annotated, Any, Self
from urllib.parse import urlsplit

import semver
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    Strict,
    StringConstraints,
    WithJsonSchema,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from openparts.manifest.licenses import LicenseError, analyze_license

MANIFEST_FILENAME = "piece.yaml"

# Limites de taille : un manifeste reste un petit fichier lisible.
MAX_AUTHORS = 50
MAX_PARAMETERS = 100
MAX_CHOICES = 100
MAX_TAGS = 20
MAX_MATERIALS = 10
MAX_TRANSLATIONS = 20

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_TAG_PATTERN = r"^[a-z0-9][a-z0-9-]{0,31}$"
_AUTHOR_STRING_RE = re.compile(r"^\s*(?P<name>[^<>]+?)\s*(?:<(?P<email>[^<>\s]+)>)?\s*$")

# Mots réservés d'OpenSCAD, interdits comme nom de paramètre.
_OPENSCAD_RESERVED = frozenset(
    {
        "module",
        "function",
        "if",
        "else",
        "for",
        "let",
        "each",
        "assert",
        "echo",
        "true",
        "false",
        "undef",
        "include",
        "use",
        "intersection_for",
    }
)


def _error(message: str, **context: Any) -> PydanticCustomError:
    """Erreur de validation dont le message (en français) est affiché tel quel."""
    return PydanticCustomError("manifest", message, context or None)


SingleLine = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, pattern=r"^[^\r\n]*$"),
]


# --------------------------------------------------------------------------- auteurs


class Author(BaseModel):
    """Auteur d'une pièce. Forme courte acceptée : ``"Nom <courriel>"``."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    name: Annotated[SingleLine, StringConstraints(max_length=100)] = Field(
        description="Nom ou pseudonyme."
    )
    email: EmailStr | None = Field(default=None, description="Adresse de contact (facultative).")
    url: Annotated[str, StringConstraints(max_length=500)] | None = Field(
        default=None, description="Page personnelle ou profil (https)."
    )

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str | None) -> str | None:
        if value is not None:
            _require_https_url(value)
        return value


def _parse_author(value: object) -> object:
    """Convertit la forme courte ``"Nom <courriel>"`` en dictionnaire."""
    if not isinstance(value, str):
        return value
    match = _AUTHOR_STRING_RE.match(value)
    if match is None or not match.group("name").strip():
        raise _error(
            "auteur illisible : « {value} ». Formes acceptées : "
            "« Nom », « Nom <courriel> » ou un objet {{name, email, url}}",
            value=value,
        )
    result: dict[str, str] = {"name": match.group("name").strip()}
    if match.group("email"):
        result["email"] = match.group("email")
    return result


_AUTHOR_STRING_SCHEMA: dict[str, Any] = {
    "type": "string",
    "pattern": r"^\s*[^<>]+?\s*(<[^<>\s]+>)?\s*$",
    "description": "Forme courte : « Nom » ou « Nom <courriel> ».",
    "examples": ["Ada Lovelace <ada@example.org>"],
}

AuthorEntry = Annotated[Author, BeforeValidator(_parse_author)]


# --------------------------------------------------------------------------- paramètres


class ParameterType(StrEnum):
    """Types de paramètres, alignés sur le personnalisateur d'OpenSCAD."""

    NUMBER = "number"
    INTEGER = "integer"
    BOOLEAN = "boolean"
    STRING = "string"
    ENUM = "enum"


_SCALAR_SCHEMA: dict[str, Any] = {"type": ["number", "integer", "boolean", "string"]}
_NUMBER_SCHEMA: dict[str, Any] = {"type": "number"}
_CHOICES_SCHEMA: dict[str, Any] = {
    "type": "array",
    "items": {"type": ["number", "string"]},
    "minItems": 1,
    "maxItems": MAX_CHOICES,
    "uniqueItems": True,
}


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _show(value: object) -> str:
    """Rendu court d'une valeur dans un message d'erreur."""
    if isinstance(value, str):
        return f"« {value[:80]} »"
    if isinstance(value, bool):
        return str(value).lower()
    return str(value)[:80]


def _type_name(value: object) -> str:
    match value:
        case bool():
            return "booléen"
        case int():
            return "entier"
        case float():
            return "nombre"
        case str():
            return "texte"
        case list():
            return "liste"
        case dict():
            return "objet"
        case None:
            return "vide"
        case _:
            return type(value).__name__


class Parameter(BaseModel):
    """Paramètre exposé par le fichier OpenSCAD (variable de premier niveau)."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    name: str = Field(
        max_length=64,
        description="Nom de la variable OpenSCAD (lettres, chiffres, « _ »).",
        examples=["width", "hole_diameter"],
    )
    type: Annotated[ParameterType, Strict(False)] = Field(description="Type de la valeur.")
    default: Annotated[Any, WithJsonSchema(_SCALAR_SCHEMA)] = Field(
        description="Valeur par défaut, utilisée pour le build de référence."
    )
    min: Annotated[Any, WithJsonSchema(_NUMBER_SCHEMA)] = Field(
        default=None, description="Borne inférieure (types number et integer)."
    )
    max: Annotated[Any, WithJsonSchema(_NUMBER_SCHEMA)] = Field(
        default=None, description="Borne supérieure (types number et integer)."
    )
    choices: Annotated[Any, WithJsonSchema(_CHOICES_SCHEMA)] = Field(
        default=None, description="Valeurs possibles (type enum uniquement)."
    )
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = (
        Field(default=None, description="Rôle du paramètre, unité comprise.")
    )

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        if not _IDENTIFIER_RE.match(value):
            raise _error(
                "nom de paramètre invalide : « {value} ». Un nom OpenSCAD commence par "
                "une lettre ou « _ » et ne contient que lettres, chiffres et « _ »",
                value=value,
            )
        if value in _OPENSCAD_RESERVED or value.startswith("$"):
            raise _error("« {value} » est un mot réservé d'OpenSCAD", value=value)
        return value

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        kind = self.type
        numeric = kind in (ParameterType.NUMBER, ParameterType.INTEGER)

        for bound_name in ("min", "max"):
            bound = getattr(self, bound_name)
            if bound is None:
                continue
            if not numeric:
                raise _error(
                    "« {bound} » n'a de sens que pour les types number et integer "
                    "(type déclaré : {kind})",
                    bound=bound_name,
                    kind=kind.value,
                )
            self._check_value(bound, f"« {bound_name} »")

        if self.choices is not None and kind is not ParameterType.ENUM:
            raise _error(
                "« choices » est réservé au type enum (type déclaré : {kind})", kind=kind.value
            )

        if kind is ParameterType.ENUM:
            self._check_choices()

        self._check_value(self.default, "la valeur par défaut")

        if numeric:
            low, high = self.min, self.max
            if low is not None and high is not None and low > high:
                raise _error(
                    "min doit être inférieur ou égal à max ({low} > {high})", low=low, high=high
                )
            if low is not None and self.default < low:
                raise _error(
                    "la valeur par défaut ({default}) est inférieure à min ({low})",
                    default=self.default,
                    low=low,
                )
            if high is not None and self.default > high:
                raise _error(
                    "la valeur par défaut ({default}) est supérieure à max ({high})",
                    default=self.default,
                    high=high,
                )
        return self

    def _check_choices(self) -> None:
        choices = self.choices
        if not isinstance(choices, list) or not choices:
            raise _error("le type enum exige une liste « choices » non vide")
        if len(choices) > MAX_CHOICES:
            raise _error("au plus {limit} choix sont permis", limit=MAX_CHOICES)
        for choice in choices:
            if not (isinstance(choice, str) or _is_number(choice)):
                raise _error(
                    "chaque choix doit être un texte ou un nombre (reçu : {got})",
                    got=_type_name(choice),
                )
        if len(set(map(repr, choices))) != len(choices):
            raise _error("la liste « choices » contient des doublons")

    def _check_value(self, value: object, label: str) -> None:
        """Vérifie qu'une valeur correspond au type déclaré du paramètre."""
        kind = self.type
        ok: bool
        match kind:
            case ParameterType.NUMBER:
                ok = _is_number(value) and math.isfinite(float(value))  # type: ignore[arg-type]
            case ParameterType.INTEGER:
                ok = isinstance(value, int) and not isinstance(value, bool)
            case ParameterType.BOOLEAN:
                ok = isinstance(value, bool)
            case ParameterType.STRING:
                ok = isinstance(value, str) and len(value) <= 1000
            case ParameterType.ENUM:
                ok = isinstance(self.choices, list) and value in self.choices
                if not ok:
                    raise _error(
                        "{label} ({value}) ne fait pas partie des choix possibles",
                        label=label,
                        value=_show(value),
                    )
        if not ok:
            raise _error(
                "{label} doit être de type {kind} (reçu : {got} {value})",
                label=label,
                kind=kind.value,
                got=_type_name(value),
                value=_show(value),
            )


# --------------------------------------------------------------------------- impression


class Material(StrEnum):
    """Matières d'impression reconnues (vocabulaire contrôlé, utilisé pour les filtres)."""

    PLA = "PLA"
    PLA_CF = "PLA-CF"
    PETG = "PETG"
    PETG_CF = "PETG-CF"
    ABS = "ABS"
    ASA = "ASA"
    TPU = "TPU"
    PA = "PA"
    PA_CF = "PA-CF"
    PC = "PC"
    HIPS = "HIPS"
    PVA = "PVA"
    RESIN = "RESIN"


class Supports(StrEnum):
    """Besoin en supports d'impression."""

    NONE = "none"
    BUILDPLATE = "buildplate"
    EVERYWHERE = "everywhere"


class RecommendedBy(StrEnum):
    """Qui propose les matières et réglages d'impression du manifeste."""

    AUTHOR = "author"
    MAINTAINER = "maintainer"


class PrintSettings(BaseModel):
    """Réglages d'impression recommandés."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    layer_height_mm: float | None = Field(
        default=None, gt=0, le=1, description="Hauteur de couche recommandée, en mm."
    )
    infill_percent: int | None = Field(
        default=None, ge=0, le=100, description="Taux de remplissage recommandé, en %."
    )
    supports: Annotated[Supports, Strict(False)] | None = Field(
        default=None,
        description="Supports nécessaires : none, buildplate (depuis le plateau) ou everywhere.",
    )


# --------------------------------------------------------------------------- utilitaires


#: Extensions acceptées pour l'image de la pièce.
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")


def _repo_path(value: str) -> PurePosixPath:
    """Chemin relatif à la racine du dépôt, sans « .. » ni séparateur « \\ »."""
    if "\\" in value or "\x00" in value:
        raise _error("le chemin doit utiliser « / » comme séparateur : « {value} »", value=value)
    path = PurePosixPath(value)
    if path.is_absolute():
        raise _error("le chemin doit être relatif à la racine du dépôt : « {value} »", value=value)
    if ".." in path.parts:
        raise _error("le chemin ne doit pas sortir du dépôt (« .. ») : « {value} »", value=value)
    return path


def _require_https_url(value: str) -> None:
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname:
        raise _error("URL invalide : « {value} » (une URL https:// est attendue)", value=value)
    if parts.username or parts.password:
        raise _error("l'URL ne doit pas contenir d'identifiants : « {value} »", value=value)


def _enum_suggestion(value: str, enum: type[StrEnum]) -> str:
    for member in enum:
        if member.value.lower() == value.lower():
            return f" (vouliez-vous dire « {member.value} » ?)"
    return ""


# --------------------------------------------------------------------------- manifeste


Tag = Annotated[str, StringConstraints(pattern=_TAG_PATTERN)]


class Translation(BaseModel):
    """Nom et description de la pièce dans une autre langue (champ ``translations``)."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    name: Annotated[SingleLine, StringConstraints(max_length=100)] | None = Field(
        default=None, description="Nom d'affichage dans cette langue."
    )
    description: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
        | None
    ) = Field(default=None, description="Description courte dans cette langue.")

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if self.name is None and self.description is None:
            raise _error("une traduction doit donner au moins le nom ou la description")
        return self


_LANGUAGE_PATTERN = r"^[a-z]{2,3}$"


class Manifest(BaseModel):
    """Contenu du fichier ``piece.yaml`` placé à la racine du dépôt d'une pièce."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        title="Manifeste de pièce OpenParts (piece.yaml)",
    )

    # Champs obligatoires
    name: Annotated[SingleLine, StringConstraints(max_length=100)] = Field(
        description="Nom d'affichage de la pièce.", examples=["Support de fixation murale"]
    )
    version: str = Field(
        description="Version de la pièce, au format semver strict (sans « v »).",
        examples=["1.2.0"],
        json_schema_extra={
            "pattern": r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
            r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
        },
    )
    license: str = Field(
        description="Expression de licence SPDX, parmi les licences acceptées.",
        examples=["CC-BY-SA-4.0", "MIT OR Apache-2.0"],
        max_length=200,
    )
    description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ] = Field(description="Description courte : à quoi sert la pièce.")
    entrypoint: str = Field(
        description="Chemin relatif du fichier OpenSCAD principal (.scad).",
        examples=["src/main.scad"],
        max_length=255,
        json_schema_extra={"pattern": r"^[^/\\].*\.scad$"},
    )
    authors: list[AuthorEntry] = Field(
        min_length=1, max_length=MAX_AUTHORS, description="Auteurs de la pièce (au moins un)."
    )

    # Champs facultatifs
    parameters: list[Parameter] = Field(
        default_factory=list,
        max_length=MAX_PARAMETERS,
        description="Paramètres modifiables exposés par le fichier OpenSCAD.",
    )
    material: list[Annotated[Material, Strict(False)]] = Field(
        default_factory=list,
        max_length=MAX_MATERIALS,
        description="Matières conseillées, par ordre de préférence.",
    )
    tolerance_mm: float | None = Field(
        default=None,
        gt=0,
        le=5,
        description="Jeu d'assemblage prévu par le modèle, en mm.",
    )
    print: PrintSettings | None = Field(
        default=None, description="Réglages d'impression recommandés."
    )
    image: str | None = Field(
        default=None,
        max_length=255,
        description=(
            "Chemin relatif d'une image de la pièce (PNG, JPEG ou WebP, 5 Mo au plus), "
            "affichée comme vignette à la place du rendu automatique."
        ),
        examples=["photos/piece.jpg"],
        json_schema_extra={
            "pattern": r"^[^/\\].*\.([Pp][Nn][Gg]|[Jj][Pp][Ee]?[Gg]|[Ww][Ee][Bb][Pp])$"
        },
    )
    recommended_by: Annotated[RecommendedBy, Strict(False)] | None = Field(
        default=None,
        description=(
            "Qui propose « material » et « print » : « author » (l'auteur du modèle, qui les a "
            "essayés) ou « maintainer » (le mainteneur de ce dépôt, sans essai de l'auteur). "
            "Absent : « maintainer » si « forked_from » est renseigné, sinon « author »."
        ),
    )
    tags: list[Tag] = Field(
        default_factory=list,
        max_length=MAX_TAGS,
        description="Mots-clés en minuscules (lettres, chiffres, tirets).",
    )
    forked_from: str | None = Field(
        default=None,
        max_length=500,
        description="URL https du dépôt d'origine, si la pièce est un fork.",
    )
    translations: dict[str, Translation] = Field(
        default_factory=dict,
        max_length=MAX_TRANSLATIONS,
        description=(
            "Nom et description dans d'autres langues, par code de langue ISO 639 "
            "en minuscules (« en », « de »…). Le site affiche la traduction de sa langue "
            "si elle existe, sinon « name » et « description »."
        ),
        json_schema_extra={"propertyNames": {"pattern": _LANGUAGE_PATTERN}},
    )

    # ----------------------------------------------------------------- validateurs

    @field_validator("version")
    @classmethod
    def _check_version(cls, value: str) -> str:
        if value.startswith(("v", "V")) and semver.Version.is_valid(value[1:]):
            raise _error(
                "version invalide : « {value} ». Le manifeste attend le numéro seul, "
                "sans « v » : « {fixed} »",
                value=value,
                fixed=value[1:],
            )
        if not semver.Version.is_valid(value):
            raise _error(
                "version invalide : « {value} ». Format semver attendu : "
                "MAJEUR.MINEUR.CORRECTIF, par exemple « 1.0.0 »",
                value=value,
            )
        return value

    @field_validator("license")
    @classmethod
    def _check_license(cls, value: str) -> str:
        try:
            return analyze_license(value).expression
        except LicenseError as exc:
            raise _error("{reason}", reason=str(exc)) from exc

    @field_validator("entrypoint")
    @classmethod
    def _check_entrypoint(cls, value: str) -> str:
        path = _repo_path(value)
        if path.suffix != ".scad":
            raise _error(
                "le point d'entrée doit être un fichier OpenSCAD (.scad) : « {value} »", value=value
            )
        return str(path)

    @field_validator("image")
    @classmethod
    def _check_image(cls, value: str | None) -> str | None:
        if value is None:
            return None
        path = _repo_path(value)
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            raise _error(
                "l'image doit être un fichier PNG, JPEG ou WebP : « {value} »", value=value
            )
        return str(path)

    @field_validator("material", mode="before")
    @classmethod
    def _check_material(cls, value: object) -> object:
        if isinstance(value, list):
            known = {m.value for m in Material}
            for item in value:
                if isinstance(item, str) and item not in known:
                    raise _error(
                        "matière inconnue : « {item} »{hint}. Valeurs possibles : {values}",
                        item=item,
                        hint=_enum_suggestion(item, Material),
                        values=", ".join(sorted(known)),
                    )
        return value

    @field_validator("material")
    @classmethod
    def _unique_material(cls, value: list[Material]) -> list[Material]:
        if len(set(value)) != len(value):
            raise _error("la liste « material » contient des doublons")
        return value

    @field_validator("tags", mode="before")
    @classmethod
    def _check_tags(cls, value: object) -> object:
        if isinstance(value, list):
            for item in value:
                if isinstance(item, str) and not re.match(_TAG_PATTERN, item):
                    hint = ""
                    fixed = re.sub(r"[^a-z0-9-]+", "-", item.strip().lower()).strip("-")
                    if fixed and re.match(_TAG_PATTERN, fixed):
                        hint = f" ; proposition : « {fixed} »"
                    raise _error(
                        "mot-clé invalide : « {item} ». Minuscules, chiffres et tirets "
                        "uniquement, 32 caractères au plus{hint}",
                        item=item,
                        hint=hint,
                    )
        return value

    @field_validator("tags")
    @classmethod
    def _unique_tags(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise _error("la liste « tags » contient des doublons")
        return value

    @field_validator("forked_from")
    @classmethod
    def _check_forked_from(cls, value: str | None) -> str | None:
        if value is not None:
            _require_https_url(value)
        return value

    @field_validator("translations", mode="before")
    @classmethod
    def _check_languages(cls, value: object) -> object:
        if isinstance(value, dict):
            for code in value:
                if not isinstance(code, str) or not re.match(_LANGUAGE_PATTERN, code):
                    base = str(code).split("-")[0].split("_")[0].lower()
                    fixable = re.match(_LANGUAGE_PATTERN, base)
                    hint = f" ; proposition : « {base} »" if fixable else ""
                    raise _error(
                        "code de langue invalide : « {code} ». Code ISO 639 en minuscules "
                        "attendu, par exemple « en »{hint}",
                        code=str(code),
                        hint=hint,
                    )
        return value

    @model_validator(mode="after")
    def _unique_parameter_names(self) -> Self:
        seen: set[str] = set()
        for param in self.parameters:
            if param.name in seen:
                raise _error("paramètre déclaré deux fois : « {name} »", name=param.name)
            seen.add(param.name)
        return self

    # ----------------------------------------------------------------- accès pratiques

    @property
    def semver(self) -> semver.Version:
        """Version analysée, pour comparer et trier."""
        return semver.Version.parse(self.version)

    @property
    def recommendations_by(self) -> RecommendedBy:
        """Auteur des recommandations : déclaré, sinon déduit de « forked_from »."""
        if self.recommended_by is not None:
            return self.recommended_by
        return RecommendedBy.MAINTAINER if self.forked_from else RecommendedBy.AUTHOR

    @property
    def license_is_free(self) -> bool:
        """Vrai si la licence permet un usage libre (pas seulement non commercial)."""
        return analyze_license(self.license).is_free

    def default_parameters(self) -> dict[str, Any]:
        """Valeurs par défaut des paramètres, pour le build de référence."""
        return {p.name: p.default for p in self.parameters}
