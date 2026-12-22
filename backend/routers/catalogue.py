from fastapi import APIRouter, HTTPException, Query, Request

from app.database import get_available_sources


router = APIRouter(
    prefix="/catalogue",
    tags=["Catalogue"],
)


def get_source_extension(request: Request, source_id: int):
    # Получаем только включённые источники.
    available_sources = get_available_sources()

    source = next(
        (
            item for item in available_sources
            if item["id"] == source_id
        ),
        None,
    )

    if source is None:
        raise HTTPException(
            status_code=404,
            detail="Source not found or disabled",
        )

    manager = request.app.state.extension_manager

    # Ищем уже загруженное расширение.
    extension = next(
        (
            item for item in manager.loaded.values()
            if item.database_id == source["extension_id"]
        ),
        None,
    )

    if extension is None:
        raise HTTPException(
            status_code=503,
            detail="Extension is not loaded",
        )

    return extension.instance, source["source_key"]


@router.get("/popular")
async def get_popular(
    request: Request,
    source_id: int,
    page: int = 1,
    genres: list[str] = Query(default=[])
):
    extension, source_key = get_source_extension(
        request,
        source_id,
    )

    return await extension.get_popular(
        source_id=source_key,
        page=page,
        filters={"genres": genres}
    )


@router.get("/latest")
async def get_latest(
    request: Request,
    source_id: int,
    page: int = 1,
    genres: list[str] = Query(default=[])
):
    extension, source_key = get_source_extension(
        request,
        source_id,
    )

    return await extension.get_latest(
        source_id=source_key,
        page=page,
        filters={"genres": genres}
    )


@router.get("/search")
async def search_manga(
    request: Request,
    source_id: int,
    q: str,
    page: int = 1,
    genres: list[str] = Query(default=[])
):
    extension, source_key = get_source_extension(
        request,
        source_id,
    )

    return await extension.search(
        source_id=source_key,
        query=q,
        page=page,
        filters={"genres": genres}
    )


@router.get("/genres")
async def get_genres(
    request: Request,
    source_id: int,
):
    extension, source_key = get_source_extension(
        request,
        source_id,
    )

    return await extension.get_genres(source_key)


@router.get("/manga/{manga_id}")
async def get_manga_details(
    request: Request,
    manga_id: str,
    source_id: int,
):
    extension, source_key = get_source_extension(
        request,
        source_id,
    )

    return await extension.get_details(
        source_id=source_key,
        manga_id=manga_id,
    )


@router.get("/manga/{manga_id}/chapters")
async def get_manga_chapters(
    request: Request,
    manga_id: str,
    source_id: int,
):
    extension, source_key = get_source_extension(
        request,
        source_id,
    )

    return await extension.get_chapters(
        source_id=source_key,
        manga_id=manga_id,
    )
