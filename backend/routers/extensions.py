
from fastapi import APIRouter, HTTPException

from app.database import (
    get_extensions_with_sources,
    set_extension_enabled,
    set_source_enabled,
)

router = APIRouter(
    prefix="/extensions",
    tags=["Extensions"],
)


@router.get("/")
def get_extensions():
    return get_extensions_with_sources()


@router.patch("/{extension_id}/enabled")
def update_extension_status(
    extension_id: int,
    enabled: bool,
):
    extensions = get_extensions_with_sources()

    extension = next(
        (
            item for item in extensions
            if item["id"] == extension_id
        ),
        None,
    )

    if extension is None:
        raise HTTPException(
            status_code=404,
            detail="Extension not found",
        )

    set_extension_enabled(extension_id, enabled)

    return {
        "success": True,
        "extension_id": extension_id,
        "is_enabled": enabled,
    }


@router.patch("/sources/{source_id}/enabled")
def update_source_status(
    source_id: int,
    enabled: bool,
):
    from app.database import get_source

    source = get_source(source_id)

    if source is None:
        raise HTTPException(
            status_code=404,
            detail="Source not found",
        )

    set_source_enabled(source_id, enabled)

    return {
        "success": True,
        "source_id": source_id,
        "is_enabled": enabled,
    }
