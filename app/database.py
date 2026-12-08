import json
import sqlite3
from pathlib import Path
from contextlib import contextmanager

BASE_DIR = Path(__file__).resolve().parent.parent

DB_PATH = BASE_DIR / "data" / "manga_library.db"


@contextmanager
def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS extensions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                package_id TEXT NOT NULL UNIQUE,
                version TEXT,
                is_enabled INTEGER NOT NULL DEFAULT 1,
                installed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                extension_id INTEGER NOT NULL,
                source_key TEXT NOT NULL,
                name TEXT NOT NULL,
                base_url TEXT NOT NULL,
                language_code TEXT NOT NULL,
                is_enabled INTEGER NOT NULL DEFAULT 1,

                FOREIGN KEY (extension_id)
                    REFERENCES extensions(id)
                    ON DELETE CASCADE,

                UNIQUE (extension_id, source_key)
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS manga (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                source_id INTEGER,
                external_id TEXT NOT NULL,

                title TEXT NOT NULL,
                description TEXT,

                cover_url TEXT,
                cover_cache_path TEXT,

                language_code TEXT NOT NULL,

                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (source_id)
                    REFERENCES sources(id)
                    ON DELETE CASCADE,

                UNIQUE (source_id, external_id)
            )
        """)

        columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(manga)"
            ).fetchall()
        }

        new_columns = {
            "source_id": "INTEGER REFERENCES sources(id) ON DELETE CASCADE",
            "external_id": "TEXT",
            "cover_url": "TEXT",
            "cover_cache_path": "TEXT",
            "language_code": "TEXT",
            "authors_json": "TEXT NOT NULL DEFAULT '[]'",
            "genres_json": "TEXT NOT NULL DEFAULT '[]'"
        }

        for column_name, column_type in new_columns.items():
            if column_name not in columns:
                connection.execute(
                    f"ALTER TABLE manga ADD COLUMN {column_name} {column_type}"
                )

        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_manga_source_external
            ON manga(source_id, external_id)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS chapters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                manga_id INTEGER NOT NULL,
                external_id TEXT NOT NULL,

                chapter_number TEXT,
                title TEXT,

                language_code TEXT NOT NULL,
                scanlator TEXT,

                external_url TEXT,
                upload_date TIMESTAMP,

                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (manga_id)
                    REFERENCES manga(id)
                    ON DELETE CASCADE,

                UNIQUE (manga_id, external_id)
            )
        """)

                # Произведения, добавленные пользователем в библиотеку
        connection.execute("""
            CREATE TABLE IF NOT EXISTS library_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                manga_id INTEGER NOT NULL UNIQUE,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                is_favorite INTEGER NOT NULL DEFAULT 0,

                FOREIGN KEY (manga_id)
                    REFERENCES manga(id)
                    ON DELETE CASCADE
            )
        """)


        # инфо о главах, сохраненных на диск
        connection.execute("""
            CREATE TABLE IF NOT EXISTS chapter_downloads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                chapter_id INTEGER NOT NULL UNIQUE,
                file_path TEXT NOT NULL,
                downloaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (chapter_id)
                    REFERENCES chapters(id)
                    ON DELETE CASCADE
            )
        """)


def create_manga(title, description=None, cover_path=None):
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO manga (title, description, cover_path)
            VALUES (?, ?, ?)
            """,
            (title, description, cover_path)
        )

        manga_id = cursor.lastrowid

        return manga_id


def get_all_manga():
    with get_connection() as connection:
        cursor = connection.execute(
            "SELECT * FROM manga ORDER BY id"
        )

        rows = cursor.fetchall()

        return [dict(row) for row in rows]


def add_extension(name, package_id, version=None):
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO extensions (name, package_id, version)
            VALUES (?, ?, ?)
            ON CONFLICT(package_id) DO UPDATE SET
                name = excluded.name,
                version = excluded.version
            """,
            (name, package_id, version)
        )

        row = connection.execute(
            """
            SELECT id FROM extensions
            WHERE package_id = ?
            """,
            (package_id,)
        ).fetchone()

        return row["id"]


def add_source(
    extension_id,
    source_key,
    name,
    base_url,
    language_code
):
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO sources (
                extension_id,
                source_key,
                name,
                base_url,
                language_code
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(extension_id, source_key) DO UPDATE SET
                name = excluded.name,
                base_url = excluded.base_url,
                language_code = excluded.language_code
            """,
            (
                extension_id,
                source_key,
                name,
                base_url,
                language_code
            )
        )

        row = connection.execute(
            """
            SELECT id FROM sources
            WHERE extension_id = ? AND source_key = ?
            """,
            (extension_id, source_key)
        ).fetchone()

        return row["id"]


def get_all_sources():
    with get_connection() as connection:
        cursor = connection.execute(
            """
            SELECT
                sources.id,
                sources.name,
                sources.base_url,
                sources.language_code,
                sources.is_enabled,
                extensions.name AS extension_name
            FROM sources
            JOIN extensions
                ON sources.extension_id = extensions.id
            ORDER BY sources.name
            """
        )

        return [dict(row) for row in cursor.fetchall()]


def get_all_extensions():
    with get_connection() as connection:
        cursor = connection.execute(
            """
            SELECT *
            FROM extensions
            ORDER BY name
            """
        )

        return [dict(row) for row in cursor.fetchall()]



def get_extensions_with_sources():
    with get_connection() as connection:
        extensions = connection.execute(
            """
            SELECT
                id,
                name,
                package_id,
                version,
                is_enabled,
                installed_at
            FROM extensions
            ORDER BY name
            """
        ).fetchall()

        sources = connection.execute(
            """
            SELECT
                id,
                extension_id,
                source_key,
                name,
                base_url,
                language_code,
                is_enabled
            FROM sources
            ORDER BY name
            """
        ).fetchall()

        result = []

        sources_by_extension = {}

        for source in sources:
            source = dict(source)
            extension_id = source["extension_id"]

            sources_by_extension.setdefault(extension_id, []).append(
                source
            )

        for extension in extensions:
            extension = dict(extension)

            extension["sources"] = sources_by_extension.get(
                extension["id"], []
            )

            result.append(extension)

        return result


def get_extension_by_package_id(package_id):
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT *
            FROM extensions
            WHERE package_id = ?
            """,
            (package_id,)
        ).fetchone()

        return dict(row) if row else None


def get_source(source_id):
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT
                sources.*,
                extensions.name AS extension_name
            FROM sources
            JOIN extensions
                ON sources.extension_id = extensions.id
            WHERE sources.id = ?
            """,
            (source_id,)
        ).fetchone()

        return dict(row) if row else None


def set_source_enabled(source_id, enabled):
    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE sources
            SET is_enabled = ?
            WHERE id = ?
            """,
            (int(enabled), source_id)
        )

        return cursor.rowcount > 0


def set_extension_enabled(extension_id, enabled):
    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE extensions
            SET is_enabled = ?
            WHERE id = ?
            """,
            (int(enabled), extension_id)
        )

        return cursor.rowcount > 0


def get_available_sources():
    with get_connection() as connection:
        cursor = connection.execute(
            """
            SELECT
                sources.id,
                sources.extension_id,
                sources.source_key,
                sources.name,
                sources.base_url,
                sources.language_code,
                extensions.name AS extension_name
            FROM sources
            JOIN extensions
                ON sources.extension_id = extensions.id
            WHERE
                sources.is_enabled = 1
                AND extensions.is_enabled = 1
            ORDER BY sources.name
            """
        )

        return [dict(row) for row in cursor.fetchall()]


def add_chapter(manga_id, external_id, language_code, chapter_number=None, title=None, scanlator=None, external_url=None, upload_date=None):
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO chapters (
                manga_id,
                external_id,
                chapter_number,
                title,
                language_code,
                scanlator,
                external_url,
                upload_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(manga_id, external_id) DO NOTHING
            """,
            (
                manga_id,
                external_id,
                chapter_number,
                title,
                language_code,
                scanlator,
                external_url,
                upload_date
            )
        )

        row = connection.execute(
            """
            SELECT id FROM chapters
            WHERE manga_id = ? AND external_id = ?
            """,
            (manga_id, external_id)
        ).fetchone()

        return row["id"]


def get_manga_chapters(manga_id):
    with get_connection() as connection:
        cursor = connection.execute(
            """
            SELECT *
            FROM chapters
            WHERE manga_id = ?
            ORDER BY chapter_number
            """,
            (manga_id,)
        )

        return [dict(row) for row in cursor.fetchall()]


def add_manga_to_library(source_id, manga, language_code):
    """
    Добавляет произведение в локальную библиотеку.

    Если произведение уже есть в базе, обновляет его метаданные.
    Повторное добавление в библиотеку безопасно.
    """

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO manga (
                source_id,
                external_id,
                title,
                description,
                cover_url,
                language_code,
                authors_json,
                genres_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(source_id, external_id) DO UPDATE SET
                title = excluded.title,
                description = excluded.description,
                cover_url = excluded.cover_url,
                authors_json = excluded.authors_json,
                genres_json = excluded.genres_json
            """,
            (
                source_id,
                manga["id"],
                manga["title"],
                manga.get("description"),
                manga.get("cover_url"),
                language_code,
                json.dumps(manga.get("authors", []), ensure_ascii=False),
                json.dumps(manga.get("genres", []), ensure_ascii=False),
            )
        )

        row = connection.execute(
            """
            SELECT id
            FROM manga
            WHERE source_id = ? AND external_id = ?
            """,
            (source_id, manga["id"])
        ).fetchone()

        manga_id = row["id"]

        connection.execute(
            """
            INSERT INTO library_items (manga_id)
            VALUES (?)
            ON CONFLICT(manga_id) DO NOTHING
            """,
            (manga_id,)
        )

        return manga_id


def get_library_manga(downloaded_only=False):
    """
    Возвращает произведения из личной библиотеки.

    downloaded_only=True:
    только произведения, у которых есть скачанные главы.
    """

    with get_connection() as connection:
        cursor = connection.execute(
            """
            SELECT
                manga.id,
                manga.source_id,
                manga.external_id,
                manga.title,
                manga.description,
                manga.cover_url,
                manga.cover_cache_path,
                manga.language_code,
                manga.authors_json,
                manga.genres_json,
                library_items.is_favorite,
                library_items.added_at,

                EXISTS (
                    SELECT 1
                    FROM chapters
                    JOIN chapter_downloads
                        ON chapters.id = chapter_downloads.chapter_id
                    WHERE chapters.manga_id = manga.id
                ) AS is_downloaded

            FROM library_items

            JOIN manga
                ON manga.id = library_items.manga_id

            WHERE (
                ? = 0
                OR EXISTS (
                    SELECT 1
                    FROM chapters
                    JOIN chapter_downloads
                        ON chapters.id = chapter_downloads.chapter_id
                    WHERE chapters.manga_id = manga.id
                )
            )

            ORDER BY library_items.added_at DESC
            """,
            (int(downloaded_only),)
        )

        result = []

        for row in cursor.fetchall():
            item = dict(row)

            item["authors"] = json.loads(
                item.pop("authors_json") or "[]"
            )

            item["genres"] = json.loads(
                item.pop("genres_json") or "[]"
            )

            item["is_favorite"] = bool(item["is_favorite"])
            item["is_downloaded"] = bool(item["is_downloaded"])

            result.append(item)

        return result


def remove_manga_from_library(manga_id):
    """
    Убирает произведение из библиотеки.

    Саму запись manga и главы не удаляет.
    """

    with get_connection() as connection:
        cursor = connection.execute(
            """
            DELETE FROM library_items
            WHERE manga_id = ?
            """,
            (manga_id,)
        )

        return cursor.rowcount > 0


def set_manga_favorite(manga_id, is_favorite):
    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE library_items
            SET is_favorite = ?
            WHERE manga_id = ?
            """,
            (int(is_favorite), manga_id)
        )

        return cursor.rowcount > 0


def register_chapter_download(chapter_id, file_path):
    """
    Регистрирует главу как скачанную.

    Вызывается загрузчиком после успешного сохранения файла.
    """

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO chapter_downloads (
                chapter_id,
                file_path
            )
            VALUES (?, ?)

            ON CONFLICT(chapter_id) DO UPDATE SET
                file_path = excluded.file_path,
                downloaded_at = CURRENT_TIMESTAMP
            """,
            (chapter_id, str(file_path))
        )