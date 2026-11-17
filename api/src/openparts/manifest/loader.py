"""Lecture sûre d'un fichier ``piece.yaml``.

Le fichier vient d'un dépôt tiers : on le traite comme une donnée hostile.

- taille plafonnée (:data:`MAX_MANIFEST_BYTES`) ;
- un seul document YAML ;
- ancres et alias refusés (pas de « bombe YAML ») ;
- étiquettes explicites refusées (``!!python/object`` et consorts) ;
- profondeur d'imbrication plafonnée ;
- clés dupliquées refusées.

Les numéros de ligne sont conservés pour que chaque erreur indique où regarder.
"""

from __future__ import annotations

import io
from datetime import date
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import MarkedYAMLError, YAMLError
from ruamel.yaml.events import (
    AliasEvent,
    CollectionEndEvent,
    CollectionStartEvent,
    DocumentStartEvent,
    NodeEvent,
)

from openparts.manifest.errors import Location, ManifestError, ManifestIssue, translate_error
from openparts.manifest.model import MANIFEST_FILENAME, Manifest

if TYPE_CHECKING:
    from pathlib import Path

MAX_MANIFEST_BYTES = 64 * 1024
MAX_DEPTH = 16

LineMap = dict[Location, int]


def load_manifest(content: str | bytes, *, source: str = MANIFEST_FILENAME) -> Manifest:
    """Analyse et valide un manifeste. Lève :class:`ManifestError` en cas de problème."""
    text = _decode(content, source)
    data, lines = _parse_yaml(text, source)
    if not isinstance(data, dict):
        raise ManifestError(
            [
                ManifestIssue(
                    (), "le fichier doit contenir un objet (des lignes « clé: valeur »)", 1
                )
            ],
            source,
        )
    try:
        return Manifest.model_validate(data)
    except ValidationError as exc:
        issues = [
            ManifestIssue(
                location=tuple(err["loc"]),
                message=translate_error(err),
                line=_line_for(tuple(err["loc"]), lines),
            )
            for err in exc.errors(include_url=False)
        ]
        raise ManifestError(issues, source) from None


def load_manifest_file(path: Path) -> Manifest:
    """Lit un fichier ``piece.yaml`` sur disque, en respectant la limite de taille."""
    with path.open("rb") as handle:
        content = handle.read(MAX_MANIFEST_BYTES + 1)
    return load_manifest(content, source=path.name)


# --------------------------------------------------------------------------- interne


def _decode(content: str | bytes, source: str) -> str:
    raw = content.encode("utf-8") if isinstance(content, str) else content
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ManifestError(
            [
                ManifestIssue(
                    (), f"fichier trop volumineux ({MAX_MANIFEST_BYTES // 1024} Kio au plus)"
                )
            ],
            source,
        )
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ManifestError(
            [ManifestIssue((), "le fichier doit être encodé en UTF-8")], source
        ) from None
    if not text.strip():
        raise ManifestError([ManifestIssue((), "le fichier est vide")], source)
    return text


def _yaml() -> YAML:
    yaml = YAML(typ="rt")  # aller-retour : conserve les numéros de ligne
    yaml.allow_duplicate_keys = False
    return yaml


def _parse_yaml(text: str, source: str) -> tuple[Any, LineMap]:
    """Contrôle les événements YAML, puis construit les données et la table des lignes."""
    try:
        _check_events(text, source)
        document = _yaml().load(io.StringIO(text))
    except MarkedYAMLError as exc:
        mark = exc.problem_mark or exc.context_mark
        line = mark.line + 1 if mark is not None else None
        problem = exc.problem or exc.context or "syntaxe invalide"
        message = _translate_yaml_problem(str(problem))
        raise ManifestError(
            [ManifestIssue((), f"YAML invalide : {message}", line)], source
        ) from None
    except YAMLError:
        raise ManifestError([ManifestIssue((), "YAML invalide")], source) from None

    lines: LineMap = {}
    data = _to_plain(document, (), lines)
    return data, lines


def _check_events(text: str, source: str) -> None:
    depth = 0
    documents = 0
    for event in _yaml().parse(io.StringIO(text)):
        line = event.start_mark.line + 1
        if isinstance(event, DocumentStartEvent):
            documents += 1
            if documents > 1:
                raise ManifestError(
                    [ManifestIssue((), "un seul document YAML est permis (« --- » en trop)", line)],
                    source,
                )
        if isinstance(event, AliasEvent) or (
            isinstance(event, NodeEvent) and event.anchor is not None
        ):
            raise ManifestError(
                [ManifestIssue((), "les ancres et alias YAML (& et *) ne sont pas permis", line)],
                source,
            )
        if getattr(event, "tag", None) is not None:
            raise ManifestError(
                [
                    ManifestIssue(
                        (), "les étiquettes YAML explicites (!…) ne sont pas permises", line
                    )
                ],
                source,
            )
        if isinstance(event, CollectionStartEvent):
            depth += 1
            if depth > MAX_DEPTH:
                raise ManifestError(
                    [
                        ManifestIssue(
                            (), f"imbrication trop profonde ({MAX_DEPTH} niveaux au plus)", line
                        )
                    ],
                    source,
                )
        elif isinstance(event, CollectionEndEvent):
            depth -= 1


def _translate_yaml_problem(problem: str) -> str:
    if problem.startswith("found duplicate key"):
        key = problem.split('"')[1] if '"' in problem else "?"
        return f"clé « {key} » présente deux fois"
    if "mapping values are not allowed" in problem:
        return "« : » inattendu (une valeur contenant « : » doit être entre guillemets)"
    if "found character '\\t'" in problem:
        return "tabulation interdite, indentez avec des espaces"
    return problem


def _to_plain(node: Any, location: Location, lines: LineMap) -> Any:
    """Convertit l'arbre ruamel en types Python simples et note la ligne de chaque nœud."""
    if isinstance(node, CommentedMap):
        result: dict[Any, Any] = {}
        for key, value in node.items():
            plain_key = _scalar(key)
            child: Location = (
                *location,
                plain_key if isinstance(plain_key, str) else str(plain_key),
            )
            key_line, _ = node.lc.key(key)
            lines[child] = key_line + 1
            result[plain_key] = _to_plain(value, child, lines)
        return result
    if isinstance(node, CommentedSeq):
        items: list[Any] = []
        for index, value in enumerate(node):
            child = (*location, index)
            item_line, _ = node.lc.item(index)
            lines[child] = item_line + 1
            items.append(_to_plain(value, child, lines))
        return items
    return _scalar(node)


def _scalar(value: Any) -> Any:
    """Ramène les scalaires ruamel (ScalarFloat, ScalarInt…) à leurs types de base."""
    match value:
        case bool() | None:
            return value
        case int():
            return int(value)
        case float():
            return float(value)
        case str():
            return str(value)
        case date():
            # Une date YAML non entre guillemets : on la rend en texte, Pydantic dira
            # ensuite si le champ attendait autre chose.
            return value.isoformat()
        case _:
            return value


def _line_for(location: Location, lines: LineMap) -> int | None:
    """Ligne de l'élément le plus proche connu (un champ manquant renvoie à son parent)."""
    for size in range(len(location), 0, -1):
        line = lines.get(location[:size])
        if line is not None:
            return line
    return None
