
import { open } from "@tauri-apps/plugin-dialog";

const API_URL = "http://127.0.0.1:8000";

export async function selectDownloadFolder(): Promise<string | null> {
    const selected = await open({
        directory: true,
        multiple: false,
        title: "Выбери папку для сохранения манги",
    });

    if (typeof selected !== "string") {
        return null;
    }

    return selected;
}

export type DownloadFormat = "pdf" | "epub";

export async function startMangaDownload(
    mangaId: number,
    chapterIds: string[],
    outputDir: string,
    format: DownloadFormat,
    ) {
    const response = await fetch(`${API_URL}/downloads`, {
        method: "POST",
        headers: {
        "Content-Type": "application/json",
        },
        body: JSON.stringify({
        manga_id: mangaId,
        chapter_ids: chapterIds,
        output_dir: outputDir,
        format,
        }),
    });

    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "Не удалось начать загрузку");
    }

    return response.json();
}

export async function getDownloadStatus(jobId: string) {
    const response = await fetch(`${API_URL}/downloads/${jobId}`);

    if (!response.ok) {
        throw new Error("Не удалось получить статус загрузки");
    }

    return response.json();
}
