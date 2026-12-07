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
            "language_code": "TEXT"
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
            ON CONFLICT(package_id) DO NOTHING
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
        cursor = connection.execute(
            """
            INSERT INTO sources (
                extension_id, source_key, name, base_url, language_code
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(extension_id, source_key) DO NOTHING
            """,
            (extension_id, source_key, name, base_url, language_code)
        )

        return cursor.lastrowid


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