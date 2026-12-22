from decimal import Decimal, InvalidOperation
import asyncio
import re
import uuid

import zipfile
from xml.sax.saxutils import escape

from io import BytesIO
from pathlib import Path

import httpx

from PIL import Image
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import tempfile

from app.database import (
    get_connection,
    add_chapter,
    register_chapter_download,
)


router = APIRouter(prefix="/downloads", tags=["Downloads"])

DOWNLOAD_JOBS = {}
MAX_PARALLEL_DOWNLOADS = 6


class DownloadRequest(BaseModel):
    manga_id: int
    chapter_ids: list[str]
    output_dir: str
    format: str = "pdf"


def safe_name(value: str) -> str:
    """Убирает символы, недопустимые в имени файла."""
    value = re.sub(r'[<>:"/\\|?*]', "_", value)
    return value.strip(" .") or "Untitled"


def get_extension_for_source(request: Request, source_id: int):
    """Находит расширение и ключ источника по ID источника в БД."""
    with get_connection() as connection:
        source = connection.execute(
            "SELECT * FROM sources WHERE id = ?",
            (source_id,),
        ).fetchone()

    if source is None:
        raise HTTPException(404, "Источник не найден")

    if not source["is_enabled"]:
        raise HTTPException(400, "Источник отключен")

    manager = request.app.state.extension_manager

    loaded_extension = next(
        (
            item
            for item in manager.loaded.values()
            if item.database_id == source["extension_id"]
        ),
        None,
    )

    if loaded_extension is None:
        raise HTTPException(503, "Расширение не загружено")

    return loaded_extension.instance, source["source_key"]


async def download_page(client: httpx.AsyncClient, url: str) -> bytes:
    """Скачивает одну страницу с несколькими попытками."""
    last_error = None

    for attempt in range(3):
        try:
            response = await client.get(url)
            response.raise_for_status()

            # Проверяем, что ответ действительно является изображением.
            with Image.open(BytesIO(response.content)) as image:
                image.verify()

            return response.content

        except Exception as error:
            last_error = error
            if attempt < 2:
                await asyncio.sleep(1)

    raise RuntimeError(f"Не удалось скачать страницу: {last_error}")



async def download_chapter_pages(client, pages, temp_dir, job):
    """
    Скачивает страницы главы параллельно,
    но возвращает файлы в исходном порядке.
    """
    semaphore = asyncio.Semaphore(MAX_PARALLEL_DOWNLOADS)

    async def download_one(page):
        async with semaphore:
            image_data = await download_page(client, page.url)

            image_path = temp_dir / f"{page.number:06d}.img"
            image_path.write_bytes(image_data)

            job["downloaded_pages"] += 1
            job["current_chapter_downloaded_pages"] += 1
            job["current_page"] = max(
                job["current_page"],
                page.number,
            )

            return image_path

    tasks = [
        download_one(page)
        for page in pages
    ]

    results = await asyncio.gather(
        *tasks,
        return_exceptions=True,
    )

    errors = [
        result
        for result in results
        if isinstance(result, Exception)
    ]

    if errors:
        raise RuntimeError(
            f"Не удалось скачать {len(errors)} страниц. "
            f"Первая ошибка: {errors[0]}"
        )

    # gather сохраняет порядок результатов
    # поэтому порядок страниц не нарушится
    return results


def add_image_to_pdf(pdf: canvas.Canvas, image_data: bytes):
    """Добавляет изображение на отдельную страницу PDF."""
    with Image.open(BytesIO(image_data)) as image:
        image.load()
        image = image.convert("RGB")

        image_width, image_height = image.size

        page_size = A4 if image_height >= image_width else landscape(A4)
        page_width, page_height = page_size

        pdf.setPageSize(page_size)

        # Сохраняем пропорции изображения и вписываем его в страницу.
        scale = min(
            page_width / image_width,
            page_height / image_height,
        )

        draw_width = image_width * scale
        draw_height = image_height * scale

        x = (page_width - draw_width) / 2
        y = (page_height - draw_height) / 2

        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=95)
        buffer.seek(0)

        pdf.drawImage(
            ImageReader(buffer),
            x,
            y,
            width=draw_width,
            height=draw_height,
        )

        pdf.showPage()


def image_to_jpeg(image_data: bytes) -> bytes:
    """Преобразует изображение в JPEG для EPUB."""
    with Image.open(BytesIO(image_data)) as image:
        image = image.convert("RGB")

        output = BytesIO()
        image.save(output, format="JPEG", quality=90)

        return output.getvalue()


def create_epub(
    output_path: Path,
    manga_title: str,
    chapters: list[dict],
):
    """
    chapters:
    [
        {
            "title": "Chapter 1",
            "images": [
                ("images/chapter1_page1.jpg", image_bytes),
                ("images/chapter1_page2.jpg", image_bytes),
            ],
        }
    ]
    """

    with zipfile.ZipFile(output_path, "w") as epub:
        # EPUB требует, чтобы mimetype был первым файлом
        # и хранился без сжатия.
        epub.writestr(
            "mimetype",
            "application/epub+zip",
            compress_type=zipfile.ZIP_STORED,
        )

        epub.writestr(
            "META-INF/container.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
            <container version="1.0"
                xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
                <rootfiles>
                    <rootfile
                        full-path="OEBPS/content.opf"
                        media-type="application/oebps-package+xml"/>
                </rootfiles>
            </container>""",
        )

        manifest = []
        spine = []
        nav_items = []

        for chapter_index, chapter in enumerate(chapters, start=1):
            chapter_id = f"chapter{chapter_index}"
            chapter_title = escape(chapter["title"])

            image_tags = []

            for image_index, (image_path, image_data) in enumerate(
                chapter["images"],
                start=1,
            ):
                image_id = f"image{chapter_index}_{image_index}"

                epub.writestr(
                    f"OEBPS/{image_path}",
                    image_data,
                )

                manifest.append(
                    f'<item id="{image_id}" '
                    f'href="{escape(image_path)}" '
                    f'media-type="image/jpeg"/>'
                )

                image_tags.append(
                    f'<div class="page">'
                    f'<img src="../{escape(image_path)}" alt="'
                    f'Page {image_index}"/>'
                    f'</div>'
                )

            chapter_file = f"text/{chapter_id}.xhtml"

            chapter_xhtml = f"""<?xml version="1.0" encoding="UTF-8"?>
            <html xmlns="http://www.w3.org/1999/xhtml">
            <head>
                <title>{chapter_title}</title>
                <meta charset="UTF-8"/>
                <style>
                    body {{ margin: 0; padding: 0; }}
                    .page {{ margin: 0; padding: 0; }}
                    img {{ display: block; width: 100%; height: auto; }}
                </style>
            </head>
            <body>
                {''.join(image_tags)}
            </body>
            </html>"""

            epub.writestr(
                f"OEBPS/{chapter_file}",
                chapter_xhtml,
            )

            manifest.append(
                f'<item id="{chapter_id}" '
                f'href="{chapter_file}" '
                f'media-type="application/xhtml+xml"/>'
            )

            spine.append(f'<itemref idref="{chapter_id}"/>')

            nav_items.append(
                f'<li><a href="{chapter_file}">'
                f'{chapter_title}</a></li>'
            )

        epub.writestr(
            "OEBPS/nav.xhtml",
            f"""<?xml version="1.0" encoding="UTF-8"?>
            <html xmlns="http://www.w3.org/1999/xhtml"
                xmlns:epub="http://www.idpf.org/2007/ops">
            <head><title>Содержание</title></head>
            <body>
                <nav epub:type="toc">
                    <h1>Содержание</h1>
                    <ol>{''.join(nav_items)}</ol>
                </nav>
            </body>
            </html>""",
        )

        manifest.append(
            '<item id="nav" href="nav.xhtml" '
            'media-type="application/xhtml+xml" properties="nav"/>'
        )

        epub.writestr(
            "OEBPS/content.opf",
            f"""<?xml version="1.0" encoding="UTF-8"?>
            <package xmlns="http://www.idpf.org/2007/opf"
                version="3.0" unique-identifier="book-id">
                <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
                    <dc:identifier id="book-id">{escape(str(output_path.stem))}</dc:identifier>
                    <dc:title>{escape(manga_title)}</dc:title>
                    <dc:language>und</dc:language>
                </metadata>
                <manifest>
                    {''.join(manifest)}
                </manifest>
                <spine>
                    {''.join(spine)}
                </spine>
            </package>""",
        )


async def run_download(
    job_id,
    manga,
    extension,
    source_key,
    output_dir,
    chapter_ids,
    output_format,
):
    job = DOWNLOAD_JOBS[job_id]
    temporary_output = None

    try:
        # Получаем главы из источника
        remote_chapters = await extension.get_chapters(
            source_id=source_key,
            manga_id=manga["external_id"],
        )

        if not remote_chapters:
            raise ValueError("У манги нет доступных глав")

        selected_ids = set(chapter_ids)

        remote_chapters = [
            chapter
            for chapter in remote_chapters
            if chapter.id in selected_ids
        ]

        if len(remote_chapters) != len(selected_ids):
            raise ValueError(
                "Некоторые выбранные главы больше недоступны. "
                "Обновите список глав и попробуйте снова."
            )

        if not remote_chapters:
            raise ValueError("Не выбраны главы")

        def chapter_sort_key(chapter):
            try:
                return (0, Decimal(str(chapter.number)))
            except (InvalidOperation, TypeError, ValueError):
                return (1, Decimal("0"))


        remote_chapters.sort(key=chapter_sort_key)

        job["total_chapters"] = len(remote_chapters)

        # Создаём папку манги
        manga_folder = output_dir / safe_name(manga["title"])
        manga_folder.mkdir(parents=True, exist_ok=True)

        filename = f"{safe_name(manga['title'])}.{output_format}"
        destination = manga_folder / filename

        temporary_output = manga_folder / f".{job_id}.tmp.{output_format}"

        # PDF создаём только при выборе PDF
        pdf = None

        if output_format == "pdf":
            pdf = canvas.Canvas(
                str(temporary_output),
                pagesize=A4,
            )

        successful_chapters = []
        failed_chapters = []

        # Здесь будут храниться изображения для EPUB
        epub_chapters = []

        async with httpx.AsyncClient(
            timeout=60,
            follow_redirects=True,
            headers={"User-Agent": "CatalogueManga/1.0"},
        ) as client:

            # Общая временная папка на всю загрузку.
            # Она удалится только после сборки итогового файла.
            with tempfile.TemporaryDirectory(
                prefix=f".download-{job_id}-",
                dir=manga_folder,
            ) as temp_root:

                temp_root = Path(temp_root)

                for chapter_index, chapter in enumerate(
                    remote_chapters,
                    start=1,
                ):
                    chapter_name = (
                        chapter.title
                        or (
                            f"Chapter {chapter.number}"
                            if chapter.number is not None
                            else f"Chapter {chapter_index}"
                        )
                    )

                    job["current_chapter"] = chapter_name
                    job["current_page"] = 0
                    job["current_chapter_downloaded_pages"] = 0
                    job["current_chapter_total_pages"] = 0
                    job["stage"] = "loading_pages"

                    try:
                        pages = await extension.get_pages(
                            source_id=source_key,
                            chapter_id=chapter.id,
                        )

                        if not pages:
                            raise RuntimeError("В главе нет страниц")

                        pages = sorted(
                            pages,
                            key=lambda page: page.number,
                        )

                        job["total_pages"] += len(pages)
                        job["current_chapter_total_pages"] = len(pages)
                        job["stage"] = "downloading"

                        # Отдельная папка для каждой главы
                        chapter_temp_dir = (
                            temp_root / f"chapter-{chapter_index:04d}"
                        )
                        chapter_temp_dir.mkdir(parents=True)

                        downloaded_files = await download_chapter_pages(
                            client=client,
                            pages=pages,
                            temp_dir=chapter_temp_dir,
                            job=job,
                        )

                        if output_format == "pdf":
                            for image_path in downloaded_files:
                                add_image_to_pdf(
                                    pdf,
                                    image_path.read_bytes(),
                                )

                        elif output_format == "epub":
                            epub_images = []

                            for page_index, image_path in enumerate(
                                downloaded_files,
                                start=1,
                            ):
                                image_data = image_to_jpeg(
                                    image_path.read_bytes()
                                )

                                image_path_in_epub = (
                                    f"images/chapter{chapter_index:04d}"
                                    f"_page{page_index:04d}.jpg"
                                )

                                epub_images.append((
                                    image_path_in_epub,
                                    image_data,
                                ))

                            epub_chapters.append({
                                "title": chapter_name,
                                "images": epub_images,
                            })

                        else:
                            raise ValueError(
                                "Неподдерживаемый формат файла"
                            )

                        # Сохраняем информацию о скачанной главе
                        local_chapter_id = add_chapter(
                            manga_id=manga["id"],
                            external_id=chapter.id,
                            language_code=chapter.language,
                            chapter_number=chapter.number,
                            title=chapter.title,
                            scanlator=chapter.scanlator,
                            external_url=chapter.url,
                            upload_date=chapter.upload_date,
                        )

                        successful_chapters.append(local_chapter_id)

                    except Exception as error:
                        failed_chapters.append({
                            "chapter": chapter_name,
                            "error": str(error),
                        })

                    job["processed_chapters"] = chapter_index

                if not successful_chapters:
                    raise RuntimeError(
                        "Не удалось скачать ни одной главы"
                    )

                job["stage"] = "creating_file"
                job["current_chapter"] = None

                # Собираем итоговый файл
                if output_format == "pdf":
                    pdf.save()

                elif output_format == "epub":
                    create_epub(
                        output_path=temporary_output,
                        manga_title=manga["title"],
                        chapters=epub_chapters,
                    )

            # Временные изображения уже удалены.
            # Теперь перемещаем готовый файл на место назначения.
            temporary_output.replace(destination)

        # Регистрируем скачивание глав в базе данных
        for chapter_id in successful_chapters:
            register_chapter_download(
                chapter_id=chapter_id,
                file_path=str(destination),
            )

        job["file_path"] = str(destination)
        job["failed_chapters"] = failed_chapters

        job["stage"] = "completed"

        job["status"] = (
            "completed_with_errors"
            if failed_chapters
            else "completed"
        )

    except Exception as error:
        job["status"] = "failed"
        job["error"] = str(error)
        job["stage"] = "failed"

    finally:
        if temporary_output and temporary_output.exists():
            temporary_output.unlink()


@router.post("")
async def start_download(
    data: DownloadRequest,
    request: Request,
):
    with get_connection() as connection:
        manga_row = connection.execute(
            "SELECT * FROM manga WHERE id = ?",
            (data.manga_id,),
        ).fetchone()

    if manga_row is None:
        raise HTTPException(404, "Манга не найдена")

    manga = dict(manga_row)

    if not data.chapter_ids:
        raise HTTPException(400, "Не выбраны главы")

    if data.format not in ("pdf", "epub"):
        raise HTTPException(400, "Неподдерживаемый формат")

    if manga["source_id"] is None:
        raise HTTPException(400, "У манги не указан источник")

    output_dir = Path(data.output_dir).expanduser()

    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise HTTPException(
            status_code=400,
            detail=f"Не удалось создать папку загрузки: {error}",
        )

    if not output_dir.exists() or not output_dir.is_dir():
        raise HTTPException(400, "Выбранная папка не существует")

    output_dir = output_dir.resolve()

    extension, source_key = get_extension_for_source(
        request,
        manga["source_id"],
    )

    job_id = str(uuid.uuid4())

    DOWNLOAD_JOBS[job_id] = {
        "job_id": job_id,
        "manga_id": data.manga_id,
        "status": "running",
        "current_chapter": None,
        "current_page": 0,
        "downloaded_pages": 0,
        "total_pages": 0,
        "processed_chapters": 0,
        "total_chapters": 0,
        "file_path": None,
        "failed_chapters": [],
        "error": None,
        "stage": "preparing",
        "current_chapter_downloaded_pages": 0,
        "current_chapter_total_pages": 0
    }

    asyncio.create_task(
        run_download(
            job_id,
            manga,
            extension,
            source_key,
            output_dir,
            data.chapter_ids,
            data.format,
        )
    )

    return {
        "success": True,
        "job_id": job_id,
        "status": "running",
    }


@router.get("/{job_id}")
async def get_download_status(job_id: str):
    job = DOWNLOAD_JOBS.get(job_id)

    if job is None:
        raise HTTPException(404, "Загрузка не найдена")

    return job
