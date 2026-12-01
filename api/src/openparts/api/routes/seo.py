"""Référencement : ``/robots.txt`` et ``/sitemap.xml`` du site.

Caddy route ces deux adresses vers l'API (et non vers le site Angular), parce
que le plan du site se construit depuis la base. Les adresses publiées sont
celles du site : on les déduit de ``public_api_url`` (« …/api »), ou à défaut
de l'adresse de la requête. Chaque page existe en français (sans préfixe) et
en anglais (``/en``) : le plan déclare les deux versions (hreflang).
"""

from __future__ import annotations

import datetime as dt
from xml.sax.saxutils import escape, quoteattr

from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse, Response
from sqlalchemy import func, select

from openparts.api.deps import ResourcesDep, SessionDep
from openparts.db.models import Piece, Version
from openparts.services.catalog import published

router = APIRouter(tags=["référencement"])

#: Pages fixes du site (chemins de la version française).
STATIC_PAGES = (
    "/",
    "/recherche",
    "/comment-ca-marche",
    "/mentions-legales",
    "/confidentialite",
    "/conditions",
)

#: Langues du site et préfixe de leurs adresses.
LANGUAGES = (("fr", ""), ("en", "/en"))

ROBOTS = """User-agent: *
Allow: /
Disallow: /api/
Disallow: /connexion
Disallow: /en/connexion

Sitemap: {site}/sitemap.xml
"""


def site_url(request: Request, resources: ResourcesDep) -> str:
    """Adresse publique du site, sans « / » final."""
    api = resources.settings.public_api_url
    if api is not None:
        return str(api).rstrip("/").removesuffix("/api")
    return str(request.base_url).rstrip("/")


def url_entries(site: str, path: str, lastmod: dt.datetime | None) -> list[str]:
    """Blocs ``<url>`` d'une page : une par langue, chacune avec toutes ses versions."""
    links = "".join(
        f'<xhtml:link rel="alternate" hreflang="{lang}" href={quoteattr(site + prefix + path)}/>'
        for lang, prefix in LANGUAGES
    )
    modified = f"<lastmod>{lastmod.date().isoformat()}</lastmod>" if lastmod else ""
    return [
        f"<url><loc>{escape(site + prefix + path)}</loc>{modified}{links}</url>"
        for _, prefix in LANGUAGES
    ]


@router.get("/robots.txt", include_in_schema=False, response_class=PlainTextResponse)
async def robots(request: Request, resources: ResourcesDep) -> str:
    """Consignes aux robots : tout le site, sauf l'API et la connexion."""
    return ROBOTS.format(site=site_url(request, resources))


@router.get("/sitemap.xml", include_in_schema=False)
async def sitemap(request: Request, resources: ResourcesDep, session: SessionDep) -> Response:
    """Plan du site : pages fixes et fiches des pièces publiées, en deux langues."""
    site = site_url(request, resources)
    rows = await session.execute(
        select(Piece.host, Piece.owner, Piece.repo, func.max(Version.created_at))
        .join(Version, Version.piece_id == Piece.id)
        .where(published())
        .group_by(Piece.id)
        .order_by(Piece.host, Piece.owner, Piece.repo)
    )
    entries = [entry for path in STATIC_PAGES for entry in url_entries(site, path, None)]
    for host, owner, repo, lastmod in rows:
        entries += url_entries(site, f"/p/{host}/{owner}/{repo}", lastmod)
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(entries) + "\n</urlset>\n"
    )
    return Response(body, media_type="application/xml")
