import httpx
from app.extensions.base import BaseExtension
from app.extensions.models import (
    SourceInfo,
    Manga,
    Chapter,
    Page,
)


API_BASE_URL = "https://api.mangadex.org"
DEFAULT_LIMIT = 100
CONTENT_RATINGS = [
    "safe",
    "suggestive",
]


LANGUAGE_COUNTRIES = {
    "ja": "Япония",
    "ko": "Южная Корея",
    "zh": "Китай",
    "zh-cn": "Китай",
    "zh-hk": "Гонконг",
    "zh-mo": "Макао",
    "zh-tw": "Тайвань",
    "en": "Не определена",
    "ru": "Россия",
    "uk": "Украина",
    "fr": "Франция",
    "de": "Германия",
    "es": "Испания",
    "it": "Италия",
    "pt-br": "Бразилия",
    "pt-pt": "Португалия",
    "th": "Таиланд",
    "vi": "Вьетнам",
    "id": "Индонезия",
    "ms": "Малайзия",
    "ar": "Не определена",
    "pl": "Польша",
    "tr": "Турция",
}


class MangaDexExtension(BaseExtension):
    def __init__(self):
        self.headers = {
            "User-Agent": "CatalogueManga/0.1.0",
            "Accept": "application/json",
        }


    def get_sources(self) -> list[SourceInfo]:
        languages = [
            ("ru", "Русский"),
            ("en", "English"),
            ("ja", "日本語"),
            ("ko", "한국어"),
            ("zh", "中文"),
            ("zh-hk", "繁體中文 HK"),
            ("zh-tw", "繁體中文 TW"),
            ("es", "Español"),
            ("fr", "Français"),
            ("de", "Deutsch"),
            ("pt-br", "Português BR"),
            ("it", "Italiano"),
            ("uk", "Українська"),
            ("pl", "Polski"),
        ]

        return [
            SourceInfo(
                id=f"mangadex_{language.replace('-', '_')}",
                name=f"MangaDex ({display_name})",
                lang=language,
                base_url="https://mangadex.org",
            )
            for language, display_name in languages
        ]


    def _get_language(self, source_id: str) -> str:
        sources = {
            source.id: source.lang
            for source in self.get_sources()
        }

        if source_id not in sources:
            raise ValueError(f"Unknown MangaDex source: {source_id}")

        return sources[source_id]

    async def _request(self, endpoint: str, params=None):
        async with httpx.AsyncClient(
            headers=self.headers,
            timeout=30.0,
        ) as client:
            response = await client.get(
                f"{API_BASE_URL}{endpoint}",
                params=params,
            )
            response.raise_for_status()
            return response.json()


    def _manga_to_model(
        self,
        item: dict,
        language: str,
    ) -> Manga:

        attributes = item["attributes"]

        # Название
        titles = attributes.get("title") or {}

        title = (
            titles.get(language)
            or titles.get("en")
            or next(iter(titles.values()), "Unknown title")
        )

        # Описание
        descriptions = attributes.get("description") or {}

        description = (
            descriptions.get(language)
            or descriptions.get("en")
            or next(iter(descriptions.values()), None)
        )

        # Связанные сущности
        relationships = item.get("relationships", [])

        cover_url = None
        authors = []

        for relationship in relationships:

            relation_type = relationship.get("type")
            relation_attributes = relationship.get("attributes") or {}

            if relation_type == "cover_art":
                filename = relation_attributes.get("fileName")

                if filename:
                    cover_url = (
                        f"https://uploads.mangadex.org/covers/"
                        f"{item['id']}/{filename}.512.jpg"
                    )

            elif relation_type in ("author", "artist"):
                author_name = relation_attributes.get("name")

                if author_name and author_name not in authors:
                    authors.append(author_name)

        # Жанры
        genres = []

        for tag in attributes.get("tags", []):
            tag_attributes = tag.get("attributes", {})
            tag_group = tag_attributes.get("group")

            if tag_group == "genre":
                tag_name = (
                    tag_attributes.get("name", {}).get(language)
                    or tag_attributes.get("name", {}).get("en")
                )

                if tag_name:
                    genres.append(tag_name)

        original_language = attributes.get("originalLanguage")

        country = LANGUAGE_COUNTRIES.get(
            original_language,
            "Не указана",
        )

        year = attributes.get("year")

        return Manga(
            id=item["id"],
            title=title,
            description=description,
            cover_url=cover_url,
            status=attributes.get("status"),
            authors=authors,
            genres=genres,
            year=year,
            country=country
        )

    async def _get_manga_list(
        self,
        source_id: str,
        page: int,
        order: dict,
        title: str | None = None,
        filters: dict | None = None,
    ) -> list[Manga]:

        language = self._get_language(source_id)

        page = max(1, page)

        params = [
            ("limit", DEFAULT_LIMIT),
            ("offset", (page - 1) * DEFAULT_LIMIT),
            ("availableTranslatedLanguage[]", language),
            ("includes[]", "cover_art"),
            ("includes[]", "author"),
            ("includes[]", "artist"),
            ("contentRating[]", "safe"),
            ("contentRating[]", "suggestive"),
        ]

        for key, value in order.items():
            params.append((f"order[{key}]", value))

        if title:
            params.append(("title", title))

        if filters:
            for key in ("status", "originalLanguage"):
                values = filters.get(key)

                if isinstance(values, str):
                    values = [values]

                if isinstance(values, list):
                    for value in values:
                        params.append((f"{key}[]", value))

            genres = filters.get("genres", [])

            for genre_id in genres:
                params.append(("includedTags[]", genre_id))
                values = filters.get(key)

                if isinstance(values, str):
                    values = [values]

                if isinstance(values, list):
                    for value in values:
                        params.append((f"{key}[]", value))

        data = await self._request("/manga", params=params)

        return [
            self._manga_to_model(item, language)
            for item in data.get("data", [])
        ]


    async def get_genres(self, source_id: str) -> list[dict]:
        language = self._get_language(source_id)
        data = await self._request("/manga/tag")

        genres = []

        for tag in data.get("data", []):
            attributes = tag.get("attributes", {})

            if attributes.get("group") != "genre":
                continue

            names = attributes.get("name", {})
            name = (
                names.get(language)
                or names.get("en")
                or next(iter(names.values()), None)
            )

            if name:
                genres.append({
                    "id": tag["id"],
                    "name": name,
                })

        return sorted(genres, key=lambda item: item["name"].lower())


    async def get_popular(
        self,
        source_id: str,
        page: int = 1,
        filters: dict | None = None,
    ) -> list[Manga]:

        return await self._get_manga_list(
            source_id=source_id,
            page=page,
            order={
                "followedCount": "desc",
            },
            filters=filters
        )

    async def get_latest(
        self,
        source_id: str,
        page: int = 1,
        filters: dict | None = None,
    ) -> list[Manga]:

        return await self._get_manga_list(
            source_id=source_id,
            page=page,
            order={
                "latestUploadedChapter": "desc",
            },
            filters=filters
        )


    async def search(
        self,
        source_id: str,
        query: str,
        page: int = 1,
        filters: dict | None = None,
    ) -> list[Manga]:

        return await self._get_manga_list(
            source_id=source_id,
            page=page,
            order={
                "relevance": "desc",
            },
            title=query,
            filters=filters,
        )

    async def get_details(
        self,
        source_id: str,
        manga_id: str,
    ) -> Manga:

        language = self._get_language(source_id)

        params = [
            ("includes[]", "cover_art"),
            ("includes[]", "author"),
            ("includes[]", "artist"),
        ]

        data = await self._request(
            f"/manga/{manga_id}",
            params=params,
        )

        return self._manga_to_model(
            data["data"],
            language,
        )


    async def get_chapters(
        self,
        source_id: str,
        manga_id: str,
    ) -> list[Chapter]:

        language = self._get_language(source_id)

        limit = 100
        offset = 0
        chapters = []

        while True:
            params = [
                ("limit", limit),
                ("offset", offset),
                ("translatedLanguage[]", language),
                ("order[chapter]", "desc"),
                ("includes[]", "scanlation_group"),
            ]

            data = await self._request(
                f"/manga/{manga_id}/feed",
                params=params,
            )

            items = data.get("data", [])
            total = data.get("total", 0)

            print(
                f"[MangaDex] manga_id={manga_id}, "
                f"language={language}, "
                f"offset={offset}, "
                f"received={len(items)}, "
                f"total={total}"
            )

            for item in items:
                attributes = item["attributes"]

                scanlator = None

                for relationship in item.get("relationships", []):
                    if relationship.get("type") == "scanlation_group":
                        scanlator = (
                            relationship.get("attributes", {}).get("name")
                        )
                        if scanlator:
                            break

                chapters.append(
                    Chapter(
                        id=item["id"],
                        manga_id=manga_id,
                        number=attributes.get("chapter"),
                        title=attributes.get("title"),
                        language=attributes.get("translatedLanguage"),
                        scanlator=scanlator,
                        upload_date=attributes.get("publishAt"),
                        url=f"https://mangadex.org/chapter/{item['id']}",
                    )
                )

            offset += len(items)

            if not items or offset >= total:
                break

        return chapters


    async def get_pages(
        self,
        source_id: str,
        chapter_id: str,
    ) -> list[Page]:

        self._get_language(source_id)

        data = await self._request(
            f"/at-home/server/{chapter_id}"
        )

        base_url = data["baseUrl"]
        chapter_data = data["chapter"]

        pages = []

        for index, filename in enumerate(
            chapter_data["data"],
            start=1,
        ):
            pages.append(
                Page(
                    number=index,
                    url=(
                        f"{base_url}/data/"
                        f"{chapter_data['hash']}/{filename}"
                    ),
                )
            )

        return pages
