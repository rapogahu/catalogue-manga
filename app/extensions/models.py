
from pydantic import BaseModel, Field


class SourceInfo(BaseModel):
    id: str
    name: str
    lang: str
    base_url: str


class Manga(BaseModel):
    id: str
    title: str
    description: str | None = None
    cover_url: str | None = None
    status: str | None = None
    year: int | None = None
    country: str | None = None
    authors: list[str] = Field(default_factory=list)
    genres: list[str] = Field(default_factory=list)


class Chapter(BaseModel):
    id: str
    manga_id: str
    number: str | None = None
    title: str | None = None
    language: str
    scanlator: str | None = None
    upload_date: str | None = None
    url: str | None = None


class Page(BaseModel):
    number: int
    url: str
