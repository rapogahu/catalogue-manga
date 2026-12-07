from fastapi import FastAPI
from app.database import init_db
from contextlib import asynccontextmanager
from fastapi import FastAPI
from pydantic import BaseModel, Field
from app.database import init_db, create_manga, get_all_manga


class MangaCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    cover_path: str | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Manga Library API",
    description="Local manga library backend",
    version="0.1.0",
    lifespan=lifespan
)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/manga")
def add_manga(manga: MangaCreate):
    manga_id = create_manga(
        title=manga.title,
        description=manga.description,
        cover_path=manga.cover_path
    )

    return {
        "id": manga_id,
        "message": "Manga added successfully"
    }


@app.get("/manga")
def list_manga():
    return get_all_manga()