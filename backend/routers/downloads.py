
import asyncio
import re
import uuid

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
    output_dir: str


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


async def run_download(
    job_id: str,
    manga: dict,
    extension,
    source_key: str,
    output_dir: Path,
):
    job = DOWNLOAD_JOBS[job_id]

    temporary_pdf = None

    try:
        remote_chapters = await extension.get_chapters(
            source_id=source_key,
            manga_id=manga["external_id"],
        )

        if not remote_chapters:
            raise RuntimeError("У манги пока нет доступных глав")

        job["total_chapters"] = len(remote_chapters)

        manga_folder = output_dir / safe_name(manga["title"])
        manga_folder.mkdir(parents=True, exist_ok=True)

        filename = f"{safe_name(manga['title'])}.pdf"
        destination = manga_folder / filename

        temporary_pdf = manga_folder / f".{job_id}.tmp.pdf"

        pdf = canvas.Canvas(str(temporary_pdf), pagesize=A4)

        successful_chapters = []
        failed_chapters = []

        async with httpx.AsyncClient(
            timeout=60,
            follow_redirects=True,
            headers={"User-Agent": "CatalogueManga/1.0"},
        ) as client:

            for chapter_index, chapter in enumerate(remote_chapters, start=1):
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

                try:
                    pages = await extension.get_pages(
                        source_id=source_key,
                        chapter_id=chapter.id,
                    )

                    if not pages:
                        raise RuntimeError("В главе нет страниц")

                    job["total_pages"] += len(pages)

                    # Сохраняем страницы в порядке, заданном расширением
                    # Сохраняем страницы в правильном порядке
                    pages = sorted(pages, key=lambda page: page.number)

                    # Временная папка для страниц текущей главы
                    with tempfile.TemporaryDirectory(
                        prefix=f".chapter-{chapter_index}-",
                        dir=manga_folder,
                    ) as temp_dir:

                        downloaded_files = await download_chapter_pages(
                            client=client,
                            pages=pages,
                            temp_dir=Path(temp_dir),
                            job=job,
                        )

                        # Добавляем все скачанные страницы в PDF
                        for image_path in downloaded_files:
                            add_image_to_pdf(
                                pdf,
                                image_path.read_bytes(),
                            )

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
            raise RuntimeError("Не удалось скачать ни одной главы")

        pdf.save()

        # Готовый PDF заменяет предыдущую версию только после успешной сборки
        temporary_pdf.replace(destination)

        # Один PDF относится ко всем главам, которые попали в него
        for chapter_id in successful_chapters:
            register_chapter_download(
                chapter_id=chapter_id,
                file_path=str(destination),
            )

        job["file_path"] = str(destination)
        job["failed_chapters"] = failed_chapters
        job["status"] = (
            "completed_with_errors"
            if failed_chapters
            else "completed"
        )

    except Exception as error:
        job["status"] = "failed"
        job["error"] = str(error)

    finally:
        if temporary_pdf and temporary_pdf.exists():
            temporary_pdf.unlink()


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

    if manga["source_id"] is None:
        raise HTTPException(400, "У манги не указан источник")

    output_dir = Path(data.output_dir).expanduser()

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
    }

    asyncio.create_task(
        run_download(
            job_id=job_id,
            manga=manga,
            extension=extension,
            source_key=source_key,
            output_dir=output_dir,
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
