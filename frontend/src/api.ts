const API_URL = "http://127.0.0.1:8000";

// Пока используем ID русского источника MangaDex
// из текущей SQLite базы
export const SOURCE_ID = 5;


// Произведение, полученное из каталога источника
export type Manga = {
  id: string;
  title: string;
  description: string | null;
  cover_url: string | null;
  status: string | null;
  authors: string[];
  genres: string[];
  year: number | null;
  country: string | null;
};

export type MangaGenre = {
  id: string;
  name: string;
};


export type MangaSource = {
  id: number;
  source_key: string;
  name: string;
  language_code: string;
  is_enabled: number;
};

export type MangaExtension = {
  id: number;
  name: string;
  package_id: string;
  is_enabled: number;
  sources: MangaSource[];
};

export function getExtensions(): Promise<MangaExtension[]> {
  return request<MangaExtension[]>("/extensions/");
}


// Произведение, уже добавленное в локальную библиотеку.
export type LibraryManga = {
  id: number;
  source_id: number;
  external_id: string;
  title: string;
  description: string | null;
  cover_url: string | null;
  cover_cache_path: string | null;
  language_code: string;
  authors: string[];
  genres: string[];
  is_favorite: boolean;
  is_downloaded: boolean;
  added_at: string;
};

async function request<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const response = await fetch(`${API_URL}${endpoint}`, {
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });

  if (!response.ok) {
    const message = await response.text();
    throw new Error(
      `API error ${response.status}: ${message || response.statusText}`
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}

// ---------- CATALOGUE ----------


export function getMangaList(
  tab: "New" | "Hot",
  search: string,
  page = 1,
  genres: string[] = [],
  sourceId: number = SOURCE_ID
): Promise<Manga[]> {
  const params = new URLSearchParams({
    source_id: String(sourceId),
    page: String(page),
  });

  genres.forEach((genreId) => {
    params.append("genres", genreId);
  });

  if (search.trim()) {
    params.set("q", search.trim());

    return request<Manga[]>(
      `/catalogue/search?${params.toString()}`
    );
  }

  const endpoint = tab === "New" ? "latest" : "popular";

  return request<Manga[]>(
    `/catalogue/${endpoint}?${params.toString()}`
  );
}



export function getMangaGenres(
  sourceId: number = SOURCE_ID
): Promise<MangaGenre[]> {
  const params = new URLSearchParams({
    source_id: String(sourceId),
  });

  return request<MangaGenre[]>(`/catalogue/genres?${params}`);
}


// Получить подробную информацию о манге
export function getMangaDetails(
  mangaId: string,
  sourceId: number = SOURCE_ID
): Promise<Manga> {
  const params = new URLSearchParams({
    source_id: String(sourceId),
  });

  return request<Manga>(
    `/catalogue/manga/${encodeURIComponent(mangaId)}?${params}`
  );
}

// ---------- LIBRARY ----------

// Получить коллекцию.
// downloadedOnly = true только произведения с загруженными главами
export function getLibrary(
  downloadedOnly = false
): Promise<LibraryManga[]> {
  const params = new URLSearchParams();

  if (downloadedOnly) {
    params.set("downloaded_only", "true");
  }

  const query = params.toString();

  return request<LibraryManga[]>(
    `/library${query ? `?${query}` : ""}`
  );
}

// Добавить произведение из каталога в локальную библиотеку.
export function addMangaToLibrary(
  sourceId: number,
  manga: Manga
): Promise<{ success: boolean; manga_id: number }> {
  return request<{ success: boolean; manga_id: number }>("/library", {
    method: "POST",
    body: JSON.stringify({
      source_id: sourceId,
      manga,
    }),
  });
}

// Удалить произведение из локальной библиотеки
export function removeMangaFromLibrary(
  mangaId: number
): Promise<void> {
  return request<void>(`/library/${mangaId}`, {
    method: "DELETE",
  });
}

// Добавить или убрать произведение из избранного
export function setMangaFavorite(
  mangaId: number,
  isFavorite: boolean
): Promise<void> {
  return request<void>(`/library/${mangaId}/favorite`, {
    method: "PATCH",
    body: JSON.stringify({
      is_favorite: isFavorite,
    }),
  });
}

// Это для загрузок в локальное хранилище
export interface Chapter {
  id: string;
  manga_id: string;
  number: string | null;
  title: string | null;
  language: string;
  scanlator: string | null;
  upload_date: string | null;
  url: string | null;
}

export interface DownloadResult {
  chapter_id: string;
  success: boolean;
  pages?: number;
  path?: string;
  error?: string;
}

export interface DownloadJob {
  job_id: string;
  status:
    | "running"
    | "completed"
    | "completed_with_errors"
    | "failed";
  manga_id: number;

  stage:
    | "preparing"
    | "loading_pages"
    | "downloading"
    | "creating_file"
    | "completed"
    | "failed";

  current_chapter: string | null;
  current_page: number;

  downloaded_pages: number;
  total_pages: number;

  current_chapter_downloaded_pages: number;
  current_chapter_total_pages: number;

  processed_chapters: number;
  total_chapters: number;

  file_path: string | null;
  failed_chapters: Array<{
    chapter: string;
    error: string;
  }>;
  error: string | null;
}

export interface StartDownloadResponse {
  success: boolean;
  job_id: string;
  status: "running";
}

export function getMangaChapters(
  sourceId: number,
  externalMangaId: string
): Promise<Chapter[]> {
  const params = new URLSearchParams({
    source_id: String(sourceId),
  });

  return request<Chapter[]>(
    `/catalogue/manga/${encodeURIComponent(externalMangaId)}/chapters?${params}`
  );
}


export type DownloadFormat = "pdf" | "epub";

export function startDownload(
    mangaId: number,
    chapterIds: string[],
    outputDir: string,
    format: DownloadFormat,
  ): Promise<StartDownloadResponse> {
    return request<StartDownloadResponse>("/downloads", {
      method: "POST",
      body: JSON.stringify({
        manga_id: mangaId,
        chapter_ids: chapterIds,
        output_dir: outputDir,
        format,
      }),
    });
}
export function getDownloadStatus(
  jobId: string
): Promise<DownloadJob> {
  return request<DownloadJob>(
    `/downloads/${encodeURIComponent(jobId)}`
  );
}
