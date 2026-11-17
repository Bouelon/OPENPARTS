"""OpenParts : code partagé (manifeste, base de données, configuration) et API."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("openparts-api")
except PackageNotFoundError:  # pragma: no cover - exécution sans installation
    __version__ = "0.0.0"
