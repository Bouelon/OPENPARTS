"""Manifeste ``piece.yaml`` : modèle, chargement sûr, erreurs lisibles, JSON Schema."""

from openparts.manifest.errors import ManifestError, ManifestIssue
from openparts.manifest.licenses import LicenseError, LicenseInfo, analyze_license
from openparts.manifest.loader import MAX_MANIFEST_BYTES, load_manifest, load_manifest_file
from openparts.manifest.model import (
    MANIFEST_FILENAME,
    Author,
    Manifest,
    Material,
    Parameter,
    ParameterType,
    PrintSettings,
    RecommendedBy,
    Supports,
    Translation,
)
from openparts.manifest.schema import manifest_json_schema, render_schema

__all__ = [
    "MANIFEST_FILENAME",
    "MAX_MANIFEST_BYTES",
    "Author",
    "LicenseError",
    "LicenseInfo",
    "Manifest",
    "ManifestError",
    "ManifestIssue",
    "Material",
    "Parameter",
    "ParameterType",
    "PrintSettings",
    "RecommendedBy",
    "Supports",
    "Translation",
    "analyze_license",
    "load_manifest",
    "load_manifest_file",
    "manifest_json_schema",
    "render_schema",
]
