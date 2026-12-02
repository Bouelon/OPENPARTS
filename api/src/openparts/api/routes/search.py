"""Recherche plein texte avec filtres (Meilisearch)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status

from openparts.api.catalog_schemas import SearchOut, SortOption
from openparts.api.deps import ResourcesDep, SessionDep
from openparts.api.routes.catalog import card
from openparts.api.schemas import ErrorOut
from openparts.manifest import Material
from openparts.search import SearchError, SearchQuery
from openparts.services.searches import record_search

router = APIRouter(tags=["recherche"])

TagParam = Annotated[str, Query(pattern=r"^[a-z0-9][a-z0-9-]{0,31}$")]
LicenseParam = Annotated[str, Query(pattern=r"^[A-Za-z0-9.+-]{1,64}$")]


@router.get(
    "/search",
    summary="Rechercher des pièces",
    response_model=SearchOut,
    responses={503: {"model": ErrorOut, "description": "Recherche indisponible."}},
)
async def search(
    *,
    request: Request,
    resources: ResourcesDep,
    session: SessionDep,
    q: Annotated[
        str, Query(max_length=200, description="Texte recherché (nom, tags, description, auteurs).")
    ] = "",
    tag: Annotated[
        list[TagParam] | None, Query(description="Tag exigé (répétable : tous exigés).")
    ] = None,
    license: Annotated[
        list[LicenseParam] | None,
        Query(description="Identifiant SPDX exigé, par exemple MIT (répétable)."),
    ] = None,
    material: Annotated[
        list[Material] | None, Query(description="Matière exigée (répétable).")
    ] = None,
    free: Annotated[
        bool, Query(description="Licences libres uniquement (exclut les « NC »).")
    ] = False,
    validated: Annotated[
        bool, Query(description="Pièces dont la dernière version est validée.")
    ] = False,
    sort: Annotated[
        SortOption, Query(description="Pertinence, plus récentes ou nom.")
    ] = "relevance",
    page: Annotated[int, Query(ge=1, le=500)] = 1,
    per_page: Annotated[int, Query(ge=1, le=100)] = 20,
) -> SearchOut:
    """Recherche tolérante aux fautes de frappe, filtrable par tags, licence et
    matière. Les facettes indiquent, pour chaque valeur, le nombre de résultats.

    Le texte recherché est compté (par jour, sans rien sur le visiteur) pour savoir
    quelles pièces manquent au catalogue."""
    if resources.search is None:  # pragma: no cover - erreur de configuration
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "recherche indisponible")
    query = SearchQuery(
        text=q.strip(),
        tags=tag or (),
        licenses=license or (),
        materials=[m.value for m in material or ()],
        free_only=free,
        validated_only=validated,
        sort=sort,
        page=page,
        per_page=per_page,
    )
    try:
        result = await resources.search.search(query)
    except SearchError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "recherche indisponible") from exc
    if page == 1:  # une recherche, pas la page suivante de ses résultats
        await record_search(session, query.text, result.total)
        await session.commit()
    return SearchOut(
        query=query.text,
        items=[card(request, hit) for hit in result.hits],
        total=result.total,
        page=page,
        per_page=per_page,
        pages=result.pages,
        facets=result.facets,
    )
