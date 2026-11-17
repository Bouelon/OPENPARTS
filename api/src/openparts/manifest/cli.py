"""Commande ``openparts-manifest`` : valider un manifeste, exporter le schéma."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from openparts.manifest.errors import ManifestError
from openparts.manifest.loader import load_manifest_file
from openparts.manifest.schema import render_schema


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée. Renvoie 0 si tout va bien, 1 sinon."""
    parser = argparse.ArgumentParser(prog="openparts-manifest", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    validate = commands.add_parser("validate", help="valider un ou plusieurs piece.yaml")
    validate.add_argument("paths", nargs="+", type=Path)

    export = commands.add_parser("export-schema", help="écrire le JSON Schema du manifeste")
    export.add_argument("output", type=Path, nargs="?", help="fichier de sortie (défaut : stdout)")
    export.add_argument(
        "--check", action="store_true", help="échouer si le fichier n'est pas à jour"
    )

    args = parser.parse_args(argv)

    if args.command == "validate":
        return _validate(args.paths)
    return _export(args.output, check=args.check)


def _validate(paths: list[Path]) -> int:
    status = 0
    for path in paths:
        try:
            manifest = load_manifest_file(path)
        except ManifestError as exc:
            print(str(exc).replace(exc.source, str(path), 1), file=sys.stderr)
            status = 1
        except OSError as exc:
            print(f"{path} : lecture impossible ({exc.strerror})", file=sys.stderr)
            status = 1
        else:
            print(f"{path} : valide ({manifest.name} {manifest.version})")
    return status


def _export(output: Path | None, *, check: bool) -> int:
    content = render_schema()
    if output is None:
        sys.stdout.write(content)
        return 0
    if check:
        current = output.read_text(encoding="utf-8") if output.exists() else ""
        if current != content:
            print(f"{output} n'est pas à jour : lancez « make schema »", file=sys.stderr)
            return 1
        return 0
    output.write_text(content, encoding="utf-8")
    print(f"schéma écrit dans {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
