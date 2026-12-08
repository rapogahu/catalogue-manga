import httpx

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

router = APIRouter(prefix="/covers", tags=["Covers"])

@router.get("/")
async def get_cover(url: str = Query(...)):
    if not url.startswith("https://uploads.mangadex.org/"):
        raise HTTPException(status_code=400, detail="Invalid cover URL")

    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=20.0,
            headers={
                "User-Agent": "CatalogueManga/0.1.0",
                "Referer": "https://mangadex.org/",
            },
        ) as client:
            response = await client.get(url)

        response.raise_for_status()

        content_type = response.headers.get("content-type", "")

        if not content_type.startswith("image/"):
            raise HTTPException(status_code=502, detail="Invalid image response")

        return Response(
            content=response.content,
            media_type=content_type,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    except httpx.HTTPError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to fetch cover: {error}",
        )