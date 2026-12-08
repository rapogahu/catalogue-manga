from abc import ABC, abstractmethod

from app.extensions.models import (
    SourceInfo,
    Manga,
    Chapter,
    Page,
)


class BaseExtension(ABC):

    @abstractmethod
    def get_sources(self) -> list[SourceInfo]:
        """Return all sources provided by extension."""
        pass

    @abstractmethod
    async def get_popular(
        self,
        source_id: str,
        page: int = 1,
    ) -> list[Manga]:
        pass

    @abstractmethod
    async def get_latest(
        self,
        source_id: str,
        page: int = 1,
    ) -> list[Manga]:
        pass

    @abstractmethod
    async def search(
        self,
        source_id: str,
        query: str,
        page: int = 1,
        filters: dict | None = None,
    ) -> list[Manga]:
        pass

    @abstractmethod
    async def get_details(
        self,
        source_id: str,
        manga_id: str,
    ) -> Manga:
        pass

    @abstractmethod
    async def get_chapters(
        self,
        source_id: str,
        manga_id: str,
    ) -> list[Chapter]:
        pass

    @abstractmethod
    async def get_pages(
        self,
        source_id: str,
        chapter_id: str,
    ) -> list[Page]:
        pass
