from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.database import (
    get_available_sources,
    add_manga_to_library,
    get_library_manga,
    remove_manga_from_library,
    set_manga_favorite,
)

router = APIRouter(prefix="/library", tags=["Library"])


class MangaData(BaseModel):
    id: str
    title: str
    description: str | None = None
    cover_url: str | None = None
    status: str | None = None
    authors: list[str] = Field(default_factory=list)
    genres: list[str] = Field(default_factory=list)


class AddMangaRequest(BaseModel):
    source_id: int
    manga: MangaData


class FavoriteRequest(BaseModel):
    is_favorite: bool


@router.get("")
def get_library(downloaded_only: bool = False):
    return get_library_manga(downloaded_only=downloaded_only)


@router.post("")
def add_to_library(data: AddMangaRequest):
    # Не разрешаем добавлять произведения из отключённых источников.
    sources = get_available_sources()

    source = next(
        (item for item in sources if item["id"] == data.source_id),
        None,
    )

    if source is None:
        raise HTTPException(
            status_code=404,
            detail="Source not found or disabled",
        )

    manga_id = add_manga_to_library(
        source_id=data.source_id,
        manga=data.manga.model_dump(),
        language_code=source["language_code"],
    )

    return {
        "success": True,
        "manga_id": manga_id,
    }


@router.delete("/{manga_id}")
def remove_from_library(manga_id: int):
    removed = remove_manga_from_library(manga_id)

    if not removed:
        raise HTTPException(
            status_code=404,
            detail="Manga not found in library",
        )

    return {"success": True}


@router.patch("/{manga_id}/favorite")
def update_favorite(manga_id: int, data: FavoriteRequest):
    updated = set_manga_favorite(
        manga_id=manga_id,
        is_favorite=data.is_favorite,
    )

    if not updated:
        raise HTTPException(
            status_code=404,
            detail="Manga not found in library",
        )

    return {
        "success": True,
        "is_favorite": data.is_favorite,
    }
