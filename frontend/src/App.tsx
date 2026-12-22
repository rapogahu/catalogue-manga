import { useEffect, useRef, useState } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { documentDir, join } from "@tauri-apps/api/path";
import {
  getMangaList,
  getLibrary,
  getMangaGenres,
  addMangaToLibrary,
  removeMangaFromLibrary,
  setMangaFavorite,
  SOURCE_ID,
  getMangaDetails,
  getMangaChapters,
  getExtensions,
  startDownload,
  type DownloadFormat,
  type Chapter,
  type Manga,
  type LibraryManga,
  type MangaGenre,
  type MangaExtension
} from "./api";
import "./App.css";
import TemporaryLogo from "./assets/temporary logo.svg";
import CloseIcon from "./assets/close.svg";
import KittyLogo from "./assets/kitty.svg";
import FullWindow from "./assets/full_window.svg";
import WrapLogo from "./assets/wrap.svg";
import WindowLogo from "./assets/window.svg";

import {
  selectDownloadFolder,
  // startMangaDownload,
  getDownloadStatus,
} from "./utils/download";

type Tab = "New" | "Hot";
type Page = "Browse" | "My collection" | "Statistics";
type CollectionTab = "All" | "Downloaded";

const appWindow = getCurrentWindow();

function App() {
  const [activeTab, setActiveTab] = useState<Tab>("New");
  const [collectionTab, setCollectionTab] =
    useState<CollectionTab>("All");

  const [activePage, setActivePage] = useState<Page>("Browse");
  const [search, setSearch] = useState("");

  const [mangaList, setMangaList] = useState<Manga[]>([]);
  const [libraryItems, setLibraryItems] = useState<LibraryManga[]>([]);

  const [loading, setLoading] = useState(true);
  const [libraryLoading, setLibraryLoading] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [libraryError, setLibraryError] = useState<string | null>(null);

  const [addingIds, setAddingIds] = useState<string[]>([]);
  const [removingIds, setRemovingIds] = useState<number[]>([]);

  const [showFilters, setShowFilters] = useState(false);
  const [availableGenres, setAvailableGenres] = useState<MangaGenre[]>([]);
  const [selectedGenres, setSelectedGenres] = useState<string[]>([]);
  const [genresLoading, setGenresLoading] = useState(false);
  const [genreSearch, setGenreSearch] = useState("");

  const catalogueCache = useRef(new Map<string, Manga[]>());
  const libraryLoaded = useRef(false);

  const [isMaximized, setIsMaximized] = useState(false);

  const PAGE_SIZE = 100;

  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);

  const loadMoreRef = useRef<HTMLDivElement | null>(null);
  const loadingMoreRef = useRef(false);

  const [downloadStates, setDownloadStates] = useState<
    Record<string, string>
  >({});

  const [selectedManga, setSelectedManga] = useState<Manga | null>(null);
  const [selectedSourceId, setSelectedSourceId] = useState(SOURCE_ID);
  const [extensions, setExtensions] = useState<MangaExtension[]>([]);
  const [activeSourceId, setActiveSourceId] = useState(SOURCE_ID);
  const [isSourcesPanelOpen, setIsSourcesPanelOpen] = useState(false);
  const [expandedExtensionId, setExpandedExtensionId] = useState<number | null>(null);

  const availableSources = extensions
    .filter((extension) => extension.is_enabled)
    .flatMap((extension) =>
      extension.sources.filter((source) => source.is_enabled)
    );

  const activeSource = availableSources.find(
    (source) => source.id === activeSourceId
  );

  const activeExtension = extensions.find((extension) =>
    extension.sources.some((source) => source.id === activeSourceId)
  );

  const selectedSource = extensions
  .flatMap((extension) =>
    extension.sources.map((source) => ({
      ...source,
      extensionName: extension.name,
    }))
  )
  .find((source) => source.id === selectedSourceId);

  const activeSourceLabel = activeSource && activeExtension
    ? `${activeExtension.name} · ${activeSource.language_code.toUpperCase()}`
    : "MangaDex · RU";

  const [downloadModalOpen, setDownloadModalOpen] = useState(false);
  const [downloadModalManga, setDownloadModalManga] =
    useState<Manga | null>(null);

  const [downloadModalLibraryId, setDownloadModalLibraryId] =
    useState<number | null>(null);

  const [downloadModalKey, setDownloadModalKey] = useState("");

  const [downloadModalChapters, setDownloadModalChapters] =
    useState<Chapter[]>([]);

  const [selectedDownloadChapterIds, setSelectedDownloadChapterIds] =
    useState<string[]>([]);

  const [downloadFormat, setDownloadFormat] =
    useState<DownloadFormat>("pdf");

  const [downloadOutputDir, setDownloadOutputDir] = useState("");

  const [downloadModalLoading, setDownloadModalLoading] = useState(false);
  const [downloadSubmitting, setDownloadSubmitting] = useState(false);
  const [downloadProgress, setDownloadProgress] = useState<
    Awaited<ReturnType<typeof getDownloadStatus>> | null
  >(null);
  const [downloadModalError, setDownloadModalError] =
    useState<string | null>(null);

  useEffect(() => {
    const selectedExtension = extensions.find((extension) =>
      extension.sources.some((source) => source.id === activeSourceId)
    );

    if (selectedExtension) {
      setExpandedExtensionId(selectedExtension.id);
    }
  }, [extensions, activeSourceId]);

  const [mangaDetails, setMangaDetails] = useState<Manga | null>(null);
  const [chapters, setChapters] = useState<Chapter[]>([]);

  const [detailsLoading, setDetailsLoading] = useState(false);
  const [detailsError, setDetailsError] = useState<string | null>(null);

  function openManga(manga: Manga | LibraryManga) {
    const isLibraryManga = "external_id" in manga;

    const externalId = isLibraryManga
      ? manga.external_id
      : manga.id;

    const sourceId = isLibraryManga
      ? manga.source_id
      : activeSourceId;

    const normalizedManga: Manga = {
      id: externalId,
      title: manga.title,
      description: manga.description,
      cover_url: manga.cover_url,
      status: isLibraryManga ? null : manga.status,
      authors: manga.authors,
      genres: manga.genres,
      year: isLibraryManga ? null : manga.year,
      country: isLibraryManga ? null : manga.country,
    };

    setSelectedManga(normalizedManga);
    setSelectedSourceId(sourceId);
    setMangaDetails(null);
    setChapters([]);
    setDetailsError(null);
  }

  useEffect(() => {
    let cancelled = false;

    async function loadGenres() {
      setGenresLoading(true);

      try {
        const genres = await getMangaGenres(activeSourceId);

        if (!cancelled) {
          setAvailableGenres(genres);
        }
      } catch (err) {
        console.error("Не удалось загрузить жанры:", err);
      } finally {
        if (!cancelled) {
          setGenresLoading(false);
        }
      }
    }

    void loadGenres();

    return () => {
      cancelled = true;
    };
  }, [activeSourceId]);

  useEffect(() => {
    async function loadExtensions() {
      try {
        const result = await getExtensions();
        setExtensions(result);
      } catch (err) {
        console.error("Не удалось загрузить источники:", err);
      }
    }

    void loadExtensions();
  }, []);

  useEffect(() => {
    if (!selectedManga) return;

    let cancelled = false;

    async function loadDetails() {
      setDetailsLoading(true);
      setDetailsError(null);

      try {
        const [details, mangaChapters] = await Promise.all([
          getMangaDetails(selectedManga!.id, selectedSourceId),
          getMangaChapters(selectedSourceId, selectedManga!.id),
        ]);

        if (cancelled) return;

        setMangaDetails(details);
        setChapters(mangaChapters);
      } catch (err) {
        if (!cancelled) {
          setDetailsError(
            err instanceof Error ? err.message : "Не удалось загрузить мангу"
          );
        }
      } finally {
        if (!cancelled) setDetailsLoading(false);
      }
    }

    void loadDetails();

    return () => {
      cancelled = true;
    };
  }, [selectedManga, selectedSourceId]);


  // -------------------------
  // Кнопки приложения справа сверху дефолтные
  // -------------------------

  useEffect(() => {
    let disposed = false;
    let unlisten: (() => void) | undefined;

    appWindow.isMaximized().then((value) => {
      if (!disposed) setIsMaximized(value);
    });

    appWindow.onResized(async () => {
      const value = await appWindow.isMaximized();
      if (!disposed) setIsMaximized(value);
    }).then((stopListening) => {
      if (disposed) {
        stopListening();
      } else {
        unlisten = stopListening;
      }
    });

    return () => {
      disposed = true;
      unlisten?.();
    };
  }, []);

  // -------------------------
  // Загрузка каталога
  // -------------------------

  useEffect(() => {
    if (activePage !== "Browse") return;

    const cacheKey = JSON.stringify([
      activeSourceId,
      activeTab,
      search.trim(),
      [...selectedGenres].sort(),
    ]);
    const cached = catalogueCache.current.get(cacheKey);

    // Если уже загружали эти данные, то берем из памяти, иначе жесть грузит долго
    if (cached) {
      setMangaList(cached);
      setPage(Math.ceil(cached.length / PAGE_SIZE) || 1);
      setHasMore(cached.length > 0 && cached.length % PAGE_SIZE === 0);
      setLoading(false);
      setError(null);
      return;
    }

    const controller = new AbortController();

    async function loadManga() {
      setLoading(true);
      setError(null);

      try {
        const result = await getMangaList(
          activeTab,
          search,
          1,
          selectedGenres,
          activeSourceId
        );

        if (!controller.signal.aborted) {
          catalogueCache.current.set(cacheKey, result);
          setMangaList(result);
          setPage(1);
          setHasMore(result.length === PAGE_SIZE);
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Не удалось загрузить каталог"
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    const timeout = window.setTimeout(loadManga, 300);

    return () => {
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [activeTab, search, activePage, selectedGenres, activeSourceId]);

  // -------------------------
  // Подгрузка следующих страниц
  // -------------------------

  useEffect(() => {
    const target = loadMoreRef.current;

    if (!target || activePage !== "Browse") return;
    if (loading || loadingMore || !hasMore) return;

    const observer = new IntersectionObserver(
      async (entries) => {
        if (!entries[0].isIntersecting) return;
        if (loadingMoreRef.current) return;

        loadingMoreRef.current = true;
        setLoadingMore(true);

        const nextPage = page + 1;
        const cacheKey = JSON.stringify([
          activeTab,
          search.trim(),
          [...selectedGenres].sort(),
        ]);

        try {
          const result = await getMangaList(
            activeTab,
            search,
            nextPage,
            selectedGenres,
            activeSourceId
          );

          setMangaList((current) => {
            const existingIds = new Set(current.map((item) => item.id));
            const newItems = result.filter(
              (item) => !existingIds.has(item.id)
            );

            const updated = [...current, ...newItems];
            catalogueCache.current.set(cacheKey, updated);

            return updated;
          });

          setPage(nextPage);
          setHasMore(result.length === PAGE_SIZE);
        } catch (err) {
          setError(
            err instanceof Error
              ? err.message
              : "Не удалось загрузить следующую страницу"
          );
        } finally {
          loadingMoreRef.current = false;
          setLoadingMore(false);
        }
      },
      {
        root: document.querySelector(".main"),
        rootMargin: "600px",
        threshold: 0,
      }
    );

    observer.observe(target);

    return () => observer.disconnect();
  }, [
    activePage,
    activeTab,
    search,
    page,
    loading,
    loadingMore,
    hasMore,
    selectedGenres,
    activeSourceId
  ]);

  useEffect(() => {
  console.log("[DOWNLOAD STATE]", {
    loading: downloadModalLoading,
    chaptersCount: downloadModalChapters.length,
    selectedCount: selectedDownloadChapterIds.length,
    error: downloadModalError,
    modalOpen: downloadModalOpen,
  });
}, [
  downloadModalLoading,
  downloadModalChapters,
  selectedDownloadChapterIds,
  downloadModalError,
  downloadModalOpen,
]);


  // -------------------------
  // Загрузка библиотеки
  // -------------------------

  useEffect(() => {
    if (libraryLoaded.current) return;

    let cancelled = false;

    async function loadInitialLibrary() {
      setLibraryLoading(true);
      setLibraryError(null);

      try {
        const result = await getLibrary();

        if (!cancelled) {
          setLibraryItems(result);
          libraryLoaded.current = true;
        }
      } catch (err) {
        if (!cancelled) {
          setLibraryError(
            err instanceof Error
              ? err.message
              : "Не удалось загрузить библиотеку"
          );
        }
      } finally {
        if (!cancelled) {
          setLibraryLoading(false);
        }
      }
    }

    void loadInitialLibrary();

    return () => {
      cancelled = true;
    };
  }, []);


  // -------------------------
  // Добавление в библиотеку
  // -------------------------



  // -------------------------
  // Добавление в избранное из Browse
  // -------------------------



async function handleAddToFavorites(manga: Manga) {
  if (addingIds.includes(manga.id)) return;

  setAddingIds((current) => [...current, manga.id]);

  try {
    const currentLibrary = await getLibrary();

    const existing = currentLibrary.find(
      (item) => item.external_id === manga.id
    );

    if (existing) {
      await removeMangaFromLibrary(existing.id);

      setLibraryItems((current) =>
        current.filter((item) => item.id !== existing.id)
      );
    } else {
      await addMangaToLibrary(activeSourceId, manga);

      // Получаем актуальную библиотеку и ищем внутренний ID.
      const updatedLibrary = await getLibrary();

      const addedManga = updatedLibrary.find(
        (item) => item.external_id === manga.id
      );

      if (!addedManga) {
        throw new Error(
          "Произведение добавлено, но не найдено в библиотеке"
        );
      }

      // Добавляем в избранное по внутреннему ID.
      await setMangaFavorite(addedManga.id, true);

      setLibraryItems(
        updatedLibrary.map((item) =>
          item.id === addedManga.id
            ? { ...item, is_favorite: true }
            : item
        )
      );
    }
  } catch (err) {
    setError(
      err instanceof Error
        ? err.message
        : "Не удалось изменить библиотеку"
    );
  } finally {
    setAddingIds((current) =>
      current.filter((id) => id !== manga.id)
    );
  }
}


  // -------------------------
  // Удаление из библиотеки
  // -------------------------

  async function handleRemoveManga(manga: LibraryManga) {
    if (removingIds.includes(manga.id)) return;

    setRemovingIds((current) => [...current, manga.id]);

    try {
      await removeMangaFromLibrary(manga.id);

      setLibraryItems((current) =>
        current.filter((item) => item.id !== manga.id)
      );
    } catch (err) {
      setLibraryError(
        err instanceof Error
          ? err.message
          : "Не удалось удалить произведение"
      );
    } finally {
      setRemovingIds((current) =>
        current.filter((id) => id !== manga.id)
      );
    }
  }

  // -------------------------
  // Скачивание
  // -------------------------


async function openDownloadModal(
  manga: Manga,
  sourceId: number,
) {
  const downloadKey = `catalogue-${sourceId}-${manga.id}`;

  if (downloadStates[downloadKey] === "running") return;

  setDownloadModalLoading(true);
  setDownloadModalError(null);
  setDownloadModalManga(manga);
  setDownloadModalKey(downloadKey);
  setDownloadModalOpen(true);
  setDownloadModalChapters([]);
  setSelectedDownloadChapterIds([]);
  setDownloadModalLibraryId(null);
  setDownloadFormat("pdf");

  try {
    setDownloadOutputDir("");
    let currentLibrary = await getLibrary();

    let libraryManga = currentLibrary.find(
      (item) =>
        item.external_id === manga.id &&
        item.source_id === sourceId
    );

    if (!libraryManga) {
      const result = await addMangaToLibrary(sourceId, manga);

      currentLibrary = await getLibrary();

      libraryManga = currentLibrary.find(
        (item) => item.id === result.manga_id
      );

      if (!libraryManga) {
        throw new Error("Не удалось добавить мангу в библиотеку");
      }

      setLibraryItems(currentLibrary);
    }

    setDownloadModalLibraryId(libraryManga.id);

    const mangaChapters = await getMangaChapters(
      sourceId,
      manga.id,
    );

    if (mangaChapters.length === 0) {
      throw new Error("У этой манги пока нет доступных глав");
    }

    setDownloadModalChapters(mangaChapters);
    setSelectedDownloadChapterIds(
      mangaChapters.map((chapter) => chapter.id)
    );

  } catch (err) {
    console.error("[DOWNLOAD] Ошибка:", err);

    let errorMessage: string;

    if (err instanceof Error) {
      errorMessage = err.message;
    } else if (typeof err === "string") {
      errorMessage = err;
    } else {
      try {
        errorMessage = JSON.stringify(err);
      } catch {
        errorMessage = String(err);
      }
    }

    setDownloadModalError(errorMessage);
  } finally {
    setDownloadModalLoading(false);
  }
}


async function handleLibraryDownload(manga: LibraryManga) {
  try {
    const details = await getMangaDetails(
      manga.external_id,
      manga.source_id,
    );

    await openDownloadModal(details, manga.source_id);

    } catch (err) {
    const message =
      err instanceof Error ? err.message : String(err);

    console.error("Ошибка подготовки скачивания:", err);
    setDownloadModalError(message);
    setDownloadModalOpen(true);
  }
}


function closeDownloadModal() {
  if (downloadSubmitting) return;

  setDownloadModalOpen(false);
  setDownloadModalManga(null);
  setDownloadModalChapters([]);
  setSelectedDownloadChapterIds([]);
  setDownloadModalError(null);
}


function toggleDownloadChapter(chapterId: string) {
  setSelectedDownloadChapterIds((current) =>
    current.includes(chapterId)
      ? current.filter((id) => id !== chapterId)
      : [...current, chapterId]
  );
}


async function changeDownloadFolder() {
  const selected = await selectDownloadFolder();

  if (selected) {
    setDownloadOutputDir(selected);
  }
}


async function submitDownload() {
  if (
    !downloadModalLibraryId ||
    !downloadOutputDir ||
    selectedDownloadChapterIds.length === 0
  ) {
    return;
  }

  const downloadKey = downloadModalKey;

  try {
    setDownloadSubmitting(true);
    setDownloadProgress(null);
    setDownloadModalError(null);

    setDownloadStates((current) => ({
      ...current,
      [downloadKey]: "running",
    }));

    const result = await startDownload(
      downloadModalLibraryId,
      selectedDownloadChapterIds,
      downloadOutputDir,
      downloadFormat,
    );

    let status = "running";

    while (status === "running") {
      await new Promise((resolve) => window.setTimeout(resolve, 1000));

      const job = await getDownloadStatus(result.job_id);

      setDownloadProgress(job);
      status = job.status;
    }

    if (status === "failed") {
      throw new Error("Не удалось скачать мангу");
    }

    const updatedLibrary = await getLibrary();
    setLibraryItems(updatedLibrary);

    setDownloadStates((current) => ({
      ...current,
      [downloadKey]: status,
    }));

    setDownloadModalOpen(false);

  } catch (err) {
    const message =
      err instanceof Error
        ? err.message
        : "Не удалось скачать мангу";

    setDownloadStates((current) => ({
      ...current,
      [downloadKey]: "error",
    }));

    setDownloadModalError(message);

  } finally {
    setDownloadSubmitting(false);
  }
}

  // -------------------------
  // Проверка наличия в библиотеке
  // -------------------------

  const libraryExternalIds = new Set(
    libraryItems.map((item) => item.external_id)
  );

  // -------------------------
  // Фильтрация коллекции
  // -------------------------

  const filteredLibrary = libraryItems
    .filter((manga) =>
      collectionTab === "All" || manga.is_downloaded
    )
    .filter((manga) =>
      manga.title.toLowerCase().includes(search.trim().toLowerCase())
    );


    const toggleGenre = (genreId: string) => {
      setSelectedGenres((current) =>
        current.includes(genreId)
          ? current.filter((id) => id !== genreId)
          : [...current, genreId]
      );

      catalogueCache.current.clear();
      setPage(1);
      setHasMore(true);
    };

    const resetGenres = () => {
      setSelectedGenres([]);
      setGenreSearch("");
      catalogueCache.current.clear();
      setPage(1);
      setHasMore(true);
    };

    const filteredGenres = availableGenres.filter((genre) =>
      genre.name.toLowerCase().includes(genreSearch.toLowerCase())
    );

  // -------------------------
  // Интерфейс
  // -------------------------

  return (
    <div className="layout">
      <div className="window-titlebar">
        <div className="window-title">
          <img src={KittyLogo} alt="" className="kitty-logo" />
        </div>
        <div
          className="window-drag-region"
          onMouseDown={(event) => {
            if (event.button === 0) {
              void appWindow.startDragging();
            }
          }}
        />

        <div className="window-controls">
          <button
            className="window-control"
            title="Свернуть"
            onClick={() => void appWindow.minimize()}
          >
            <img src={WrapLogo} alt="" className="window-control-icon" />
          </button>

          <button
            className="window-control"
            title={isMaximized ? "Восстановить" : "Развернуть"}
            onClick={async () => {
              try {
                await appWindow.toggleMaximize();
                setIsMaximized(await appWindow.isMaximized());
              } catch (error) {
                console.error("Не удалось изменить размер окна:", error);
              }
            }}
          >
              <img
                src={isMaximized ? FullWindow : WindowLogo}
                alt=""
                className="window-control-icon"
              />
          </button>

          <button
            className="window-control close"
            title="Закрыть"
            onClick={() => {
              void appWindow.close().catch(console.error);
            }}
          >
            <img src={CloseIcon} alt="" className="window-control-icon" />
          </button>
        </div>
      </div>
      <aside className="sidebar">
        <img
          src={TemporaryLogo}
          alt="CatalogueManga"
          className="sidebar-logo"
        />
        <nav className="sidebar-nav">
          <div
            className={`nav-item browse-nav-item ${activePage === "Browse" ? "active" : ""}`}
          >
            <button
              className="browse-nav-main"
              onClick={() => setActivePage("Browse")}
            >
              <span className="nav-icon">⌕</span>
              <span className="nav-label">
                <strong>Browse</strong>
                <small>{activeSourceLabel}</small>
              </span>
            </button>

            <button
              className={`nav-arrow-button ${isSourcesPanelOpen ? "expanded" : ""}`}
              onClick={() => setIsSourcesPanelOpen((value) => !value)}
              aria-label="Открыть источники"
            >
              ›
            </button>
          </div>

          <button
            className={`nav-item ${activePage === "My collection" ? "active" : ""}`}
            onClick={() => {
              setActivePage("My collection");
              setIsSourcesPanelOpen(false);
            }}
          >
            <span className="nav-icon">♡</span>
            <span className="nav-label">
              <strong>My collection</strong>
            </span>
          </button>

          <button
            className={`nav-item ${activePage === "Statistics" ? "active" : ""}`}
            onClick={() => {
              setActivePage("Statistics");
              setIsSourcesPanelOpen(false);
            }}
          >
            <span className="nav-icon">☷</span>
            <span className="nav-label">
              <strong>Statistics</strong>
            </span>
          </button>
        </nav>

        <button className="settings-button" title="Settings">
          ⚙
        </button>
      </aside>

      {isSourcesPanelOpen && (
        <>
          <div
            className="sources-backdrop"
            onClick={() => setIsSourcesPanelOpen(false)}
          />

          <aside className="sources-panel">
            <div className="sources-panel-header">
              <h2>Источники</h2>
              <button
                className="sources-close-button"
                onClick={() => setIsSourcesPanelOpen(false)}
                aria-label="Закрыть источники"
              >
                ×
              </button>
            </div>

            <div className="sources-list">
              {extensions
                .filter((extension) => extension.is_enabled)
                .map((extension) => {
                  const isExpanded = expandedExtensionId === extension.id;

                  const sources = extension.sources.filter(
                    (source) => source.is_enabled
                  );

                  return (
                    <div
                      className={`source-extension ${isExpanded ? "expanded" : ""}`}
                      key={extension.id}
                    >
                      <button
                        className="source-extension-header"
                        onClick={() =>
                          setExpandedExtensionId(
                            isExpanded ? null : extension.id
                          )
                        }
                      >
                        <span className="source-extension-icon">
                          {extension.name.charAt(0).toUpperCase()}
                        </span>

                        <span className="source-extension-name">
                          {extension.name}
                        </span>

                        <span className="source-extension-arrow">
                          {isExpanded ? "⌃" : "⌄"}
                        </span>
                      </button>

                      {isExpanded && (
                        <div className="source-languages">
                          {sources.map((source) => (
                            <button
                              key={source.id}
                              className={`source-language ${
                                activeSourceId === source.id ? "selected" : ""
                              }`}
                              onClick={() => {
                                setActiveSourceId(source.id);
                                setSelectedGenres([]);
                                setPage(1);
                                setHasMore(true);
                                setMangaList([]);
                                setActivePage("Browse");
                                setIsSourcesPanelOpen(false);
                              }}
                            >
                              {source.language_code.toUpperCase()}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
            </div>
          </aside>
        </>
      )}


      <main className="main">
        {selectedManga ? (
          <section className="manga-details">
            <button
              className="back-button"
              onClick={() => setSelectedManga(null)}
              aria-label="Назад"
            >
              ←
            </button>

            {detailsLoading && (
              <p className="empty-message">
                Загружаем информацию о манге...
              </p>
            )}

            {detailsError && (
              <p className="empty-message">
                Ошибка загрузки: {detailsError}
              </p>
            )}

            {mangaDetails && (
              <div className="manga-details-layout">
                <aside className="manga-details-sidebar">
                  <div className="manga-details-cover">
                    {mangaDetails.cover_url ? (
                      <img
                        src={`http://127.0.0.1:8000/covers/?url=${encodeURIComponent(mangaDetails.cover_url)}`}
                        alt={mangaDetails.title}
                      />
                    ) : (
                      <div className="cover-placeholder">
                        Обложка недоступна
                      </div>
                    )}

                    <button
                      className="details-favorite-button"
                      onClick={() => handleAddToFavorites(mangaDetails)}
                      title="Добавить в избранное"
                    >
                      ♥
                    </button>
                  </div>

                  <button
                    className="details-download-button"
                    onClick={() =>
                      void openDownloadModal(mangaDetails, selectedSourceId)
                    }
                    disabled={
                      downloadStates[`catalogue-${selectedSourceId}-${mangaDetails.id}`] === "running"
                    }
                  >
                    ↓
                    {downloadStates[`catalogue-${selectedSourceId}-${mangaDetails.id}`] === "running"
                      ? "Загрузка..."
                      : "Загрузить на устройство"}
                  </button>

                  <div className="manga-metadata">
                    <div className="metadata-item">
                      <strong>Количество глав</strong>
                      <span>{chapters.length}</span>
                    </div>

                    <div className="metadata-item">
                      <strong>Статус</strong>
                      <span>{mangaDetails.status || "Не указан"}</span>
                    </div>

                    <div className="metadata-item">
                      <strong>Тип</strong>
                      <span>Манга</span>
                    </div>

                    <div className="metadata-item">
                      <strong>Автор</strong>
                      <span>
                        {mangaDetails.authors.length > 0
                          ? mangaDetails.authors.join(", ")
                          : "Не указан"}
                      </span>
                    </div>

                    <div className="metadata-item">
                      <strong>Год выпуска</strong>
                      <span>{mangaDetails.year ?? "Не указан"}</span>
                    </div>

                    <div className="metadata-item">
                      <strong>Страна оригинала</strong>
                      <span>{mangaDetails.country ?? "Не указана"}</span>
                    </div>
                  </div>
                </aside>

                <div className="manga-details-content">
                  <div className="manga-details-title">
                    <h1>{mangaDetails.title}</h1>
                  </div>

                  <section className="manga-description-card">
                    <p className="manga-description">
                      {mangaDetails.description || "Описание отсутствует."}
                    </p>

                    {mangaDetails.genres.length > 0 && (
                      <div className="manga-tags">
                        {mangaDetails.genres.map((genre) => (
                          <span className="manga-tag" key={genre}>
                            {genre}
                          </span>
                        ))}
                      </div>
                    )}

                    <div className="manga-source-tags">
                      <span>{selectedSource?.extensionName ?? "MangaDex"}</span>
                      <span>{selectedSource?.language_code.toUpperCase() ?? "RU"}</span>
                    </div>
                  </section>

                  <section className="chapters-section">
                    <h2>Главы</h2>

                    {chapters.length === 0 ? (
                      <p className="empty-message">
                        Главы не найдены.
                      </p>
                    ) : (
                      <div className="chapters-list">
                        {chapters.map((chapter) => (
                          <div className="chapter-item" key={chapter.id}>
                            <span className="chapter-name">
                              {chapter.number
                                ? `Глава ${chapter.number}`
                                : "Глава"}
                              {chapter.title ? ` — ${chapter.title}` : ""}
                            </span>

                            {chapter.upload_date && (
                              <time>
                                {new Date(
                                  chapter.upload_date
                                ).toLocaleDateString("ru-RU")}
                              </time>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </section>
                </div>
              </div>
            )}
          </section>
        ) : activePage === "Statistics" ? (
          <section className="empty-page">
            <h2>Statistics</h2>
            <p>Здесь появится статистика библиотеки.</p>
          </section>
        ) : (
          <>
            <header className="toolbar">
              <div className="tabs">
                {activePage === "Browse" ? (
                  <>
                    <button
                      className={`tab ${activeTab === "New" ? "selected" : ""}`}
                      onClick={() => setActiveTab("New")}
                    >
                      <span>♧</span> New
                    </button>

                    <button
                      className={`tab ${activeTab === "Hot" ? "selected" : ""}`}
                      onClick={() => setActiveTab("Hot")}
                    >
                      <span>☆</span> Hot
                    </button>
                  </>
                ) : (
                  <>
                    <button
                      className={`tab ${collectionTab === "All" ? "selected" : ""}`}
                      onClick={() => setCollectionTab("All")}
                    >
                      Все тайтлы
                    </button>

                    <button
                      className={`tab ${collectionTab === "Downloaded" ? "selected" : ""}`}
                      onClick={() => setCollectionTab("Downloaded")}
                    >
                      Загруженные
                    </button>
                  </>
                )}
              </div>

              <label className="search">
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Поиск по названию"
                />
                <span>⌕</span>
              </label>

              <div className="toolbar-actions">
                <button className="toolbar-button">
                  ↕ <span>Сначала недавние</span>
                </button>

                <button
                  className={`toolbar-button filter-button ${showFilters ? "selected" : ""}`}
                  onClick={() => setShowFilters((value) => !value)}
                >
                  Фильтры <span>⌄</span>
                </button>
              </div>
            </header>
            {showFilters && (
              <div className="filter-panel">
                <div className="filter-panel-header">
                  <strong>Жанры</strong>

                  <button
                    className="filter-reset"
                    onClick={resetGenres}
                    disabled={selectedGenres.length === 0}
                  >
                    Сбросить
                  </button>
                </div>

                <input
                  className="genre-search"
                  type="text"
                  placeholder="Найти жанр..."
                  value={genreSearch}
                  onChange={(event) => setGenreSearch(event.target.value)}
                />

                {genresLoading ? (
                  <span>Загружаем жанры...</span>
                ) : (
                  <div className="genre-list">
                    {filteredGenres.map((genre) => (
                      <label key={genre.id} className="genre-option">
                        <input
                          type="checkbox"
                          checked={selectedGenres.includes(genre.id)}
                          onChange={() => toggleGenre(genre.id)}
                        />
                        <span>{genre.name}</span>
                      </label>
                    ))}

                    {filteredGenres.length === 0 && (
                      <span>Жанры не найдены</span>
                    )}
                  </div>
                )}

                <div className="filter-panel-footer">
                  Выбрано жанров: {selectedGenres.length}
                </div>
              </div>
            )}

            <section className="catalog">
              {/* BROWSE */}

              {activePage === "Browse" && (
                <>
                  {loading && (
                    <p className="empty-message">
                      Загружаем каталог...
                    </p>
                  )}

                  {error && (
                    <p className="empty-message">
                      Ошибка загрузки: {error}
                    </p>
                  )}

                  {!loading && mangaList.length > 0 && (
                    <div className="manga-grid">
                      {mangaList.map((manga) => {
                        const isAdded = libraryExternalIds.has(manga.id);
                        const isAdding = addingIds.includes(manga.id);

                        return (
                          <article className="manga-card" key={manga.id}>
                            <div className="cover">
                              {manga.cover_url ? (
                                <img
                                  src={`http://127.0.0.1:8000/covers/?url=${encodeURIComponent(manga.cover_url)}`}
                                  alt={manga.title}
                                  loading="lazy"
                                  onClick={() => openManga(manga)}
                                  style={{ cursor: "pointer" }}
                                />
                              ) : (
                                <div
                                  className="cover-placeholder"
                                  onClick={() => openManga(manga)}
                                  style={{ cursor: "pointer" }}
                                >
                                  Обложка недоступна
                                </div>
                              )}


                              <div className="cover-actions">
                                {/* Избранное */}
                                <button
                                  className="cover-action favorite-button"
                                  onClick={() => handleAddToFavorites(manga)}
                                  disabled={isAdding}
                                  title={
                                    isAdded
                                      ? "Удалить из библиотеки"
                                      : "Добавить в избранное"
                                  }
                                >
                                  {isAdding ? "…" : isAdded ? "♥" : "♡"}
                                </button>

                                {/* Скачивание */}
                                <button
                                  className="cover-action download-button"
                                  title={
                                    downloadStates[`catalogue-${manga.id}`] === "running"
                                      ? "Загрузка..."
                                      : "Скачать на устройство"
                                  }
                                  disabled={
                                    downloadStates[`catalogue-${manga.id}`] === "running"
                                  }
                                  onClick={() =>
                                    void openDownloadModal(manga, activeSourceId)
                                  }
                                >
                                  {downloadStates[`catalogue-${manga.id}`] === "running"
                                    ? "…"
                                    : "↓"}
                                </button>
                              </div>

                            </div>

                            <div className="card-info">
                              <strong
                                title={manga.title}
                                onClick={() => openManga(manga)}
                                style={{ cursor: "pointer" }}
                              >
                                {manga.title}
                              </strong>
                              <span>Манга</span>
                            </div>
                          </article>
                        );
                      })}
                    </div>
                  )}

                  {!loading && !error && mangaList.length === 0 && (
                    <p className="empty-message">
                      Ничего не найдено.
                    </p>
                  )}
                </>
              )}

              <div
                ref={loadMoreRef}
                className="catalogue-loader"
              >
                {loadingMore && "Загружаем тайтлы…"}
              </div>

              {/* MY COLLECTION */}

              {activePage === "My collection" && (
                <>
                  {libraryLoading && (
                    <p className="empty-message">
                      Загружаем библиотеку...
                    </p>
                  )}

                  {libraryError && (
                    <p className="empty-message">
                      Ошибка библиотеки: {libraryError}
                    </p>
                  )}

                  {!libraryLoading && !libraryError && (
                    <div className="manga-grid">
                      {filteredLibrary.map((manga) => (
                        <article className="manga-card" key={manga.id}>
                          <div className="cover">
                            {manga.cover_url ? (
                              <img
                                src={`http://127.0.0.1:8000/covers/?url=${encodeURIComponent(manga.cover_url)}`}
                                alt={manga.title}
                                loading="lazy"
                                onClick={() => openManga(manga)}
                                style={{ cursor: "pointer" }}
                              />
                            ) : (
                                <div
                                  className="cover-placeholder"
                                  onClick={() => openManga(manga)}
                                  style={{ cursor: "pointer" }}
                                >
                                  Обложка недоступна
                                </div>
                            )}


                              <div className="cover-actions">
                                {/* Избранное */}
                                <button
                                  className="cover-action favorite-button"
                                  onClick={() => handleRemoveManga(manga)}
                                  disabled={removingIds.includes(manga.id)}
                                  title="Убрать из коллекции"
                                >
                                  {removingIds.includes(manga.id) ? "…" : "♥"}
                                </button>

                                {/* Скачивание */}
                                <button
                                  className="cover-action download-button"
                                  title={
                                    downloadStates[`library-${manga.id}`] === "running"
                                      ? "Загрузка..."
                                      : "Скачать на устройство"
                                  }
                                  disabled={
                                    downloadStates[`library-${manga.id}`] === "running"
                                  }
                                  onClick={() => void handleLibraryDownload(manga)}
                                >
                                  {downloadStates[`library-${manga.id}`] === "running"
                                    ? "…"
                                    : "↓"}
                                </button>
                              </div>


                          </div>

                          <div className="card-info">
                            <strong
                              title={manga.title}
                              onClick={() => openManga(manga)}
                              style={{ cursor: "pointer" }}
                            >
                              {manga.title}
                            </strong>
                            <span>
                              {manga.is_downloaded
                                ? "Загружено"
                                : "В коллекции"}
                            </span>
                          </div>
                        </article>
                      ))}
                    </div>
                  )}

                  {!libraryLoading &&
                    !libraryError &&
                    filteredLibrary.length === 0 && (
                      <p className="empty-message">
                        {collectionTab === "Downloaded"
                          ? "Загруженных произведений пока нет."
                          : "В коллекции пока ничего нет."}
                      </p>
                    )}
                </>
              )}
            </section>

          </>
        )}
      </main>
            {downloadModalOpen && (
        <div
          className="download-modal-backdrop"
          onClick={closeDownloadModal}
        >
          <div
            className="download-modal"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="download-modal-header">
              <h2>Загрузка манги</h2>

              <button
                className="download-modal-close"
                onClick={closeDownloadModal}
                disabled={downloadSubmitting}
              >
                ×
              </button>
            </div>

            {downloadModalManga && (
              <div className="download-modal-manga">
                <strong>{downloadModalManga.title}</strong>
                <span>
                  {downloadModalChapters.length} глав доступно
                </span>
              </div>
            )}

            {downloadModalLoading ? (
              <div className="download-modal-loading">
                Загружаем список глав...
              </div>
            ) : (
              <>
                <div className="download-chapters-header">
                  <strong>
                    Главы ({selectedDownloadChapterIds.length}/
                    {downloadModalChapters.length})
                  </strong>

                  <button
                    onClick={() =>
                      setSelectedDownloadChapterIds(
                        selectedDownloadChapterIds.length ===
                          downloadModalChapters.length
                          ? []
                          : downloadModalChapters.map(
                              (chapter) => chapter.id
                            )
                      )
                    }
                  >
                    {selectedDownloadChapterIds.length ===
                    downloadModalChapters.length
                      ? "Снять выделение"
                      : "Выбрать все"}
                  </button>
                </div>

                <div className="download-chapters-list">
                  {downloadModalChapters.map((chapter, index) => (
                    <label
                      className="download-chapter-item"
                      key={chapter.id}
                    >
                      <input
                        type="checkbox"
                        checked={selectedDownloadChapterIds.includes(
                          chapter.id
                        )}
                        onChange={() =>
                          toggleDownloadChapter(chapter.id)
                        }
                      />

                      <span>
                        {chapter.number
                          ? `Глава ${chapter.number}`
                          : `Глава ${index + 1}`}
                        {chapter.title
                          ? ` — ${chapter.title}`
                          : ""}
                      </span>
                    </label>
                  ))}
                </div>

                <div className="download-format-section">
                  <strong>Формат файла</strong>

                  <div className="download-format-options">
                    <button
                      className={
                        downloadFormat === "pdf" ? "selected" : ""
                      }
                      onClick={() => setDownloadFormat("pdf")}
                    >
                      PDF
                    </button>

                    <button
                      className={
                        downloadFormat === "epub" ? "selected" : ""
                      }
                      onClick={() => setDownloadFormat("epub")}
                    >
                      EPUB
                    </button>
                  </div>
                </div>

                <div className="download-folder-section">
                  <strong>Папка сохранения</strong>

                  <div className="download-folder-path">
                    <span title={downloadOutputDir}>
                      {downloadOutputDir || "Загрузка пути..."}
                    </span>

                    <button
                      onClick={() => void changeDownloadFolder()}
                    >
                      Изменить
                    </button>
                  </div>
                </div>
              </>
            )}

            {downloadSubmitting && downloadProgress && (() => {
              const currentChapterProgress =
                downloadProgress.current_chapter_total_pages > 0
                  ? downloadProgress.current_chapter_downloaded_pages /
                    downloadProgress.current_chapter_total_pages
                  : 0;

              const progress = downloadProgress.total_chapters > 0
                ? Math.min(
                    100,
                    Math.round(
                      (
                        downloadProgress.processed_chapters +
                        currentChapterProgress
                      ) /
                      downloadProgress.total_chapters *
                      100
                    )
                  )
                : 0;

              const stageTexts: Record<string, string> = {
                preparing: "Подготовка загрузки...",
                loading_pages: "Получение списка страниц...",
                downloading: "Загрузка страниц...",
                creating_file: "Формирование файла...",
                completed: "Загрузка завершена",
                failed: "Ошибка загрузки",
              };

              const stageText =
                stageTexts[downloadProgress.stage] ?? "Загрузка...";

              return (
                <div className="download-progress">
                  <div className="download-progress-top">
                    <strong>{stageText}</strong>
                    <strong>{progress}%</strong>
                  </div>

                  <div className="download-progress-track">
                    <div
                      className="download-progress-fill"
                      style={{ width: `${progress}%` }}
                    />
                  </div>

                  <div className="download-progress-details">
                    {downloadProgress.current_chapter ? (
                      <span>
                        {downloadProgress.current_chapter}
                      </span>
                    ) : (
                      <span>
                        {downloadProgress.stage === "creating_file"
                          ? "Собираем готовый файл"
                          : "Подготовка"}
                      </span>
                    )}

                    <span>
                      Главы: {downloadProgress.processed_chapters}/
                      {downloadProgress.total_chapters}
                    </span>
                  </div>

                  {downloadProgress.current_chapter_total_pages > 0 && (
                    <div className="download-progress-pages">
                      Страницы текущей главы:{" "}
                      {downloadProgress.current_chapter_downloaded_pages}/
                      {downloadProgress.current_chapter_total_pages}
                    </div>
                  )}

                  <div className="download-progress-pages">
                    Всего загружено страниц: {downloadProgress.downloaded_pages}
                  </div>
                </div>
              );
            })()}

            {downloadModalError && (
              <div className="download-modal-error">
                {downloadModalError}
              </div>
            )}

            <div className="download-modal-footer">
              <button
                className="download-cancel-button"
                onClick={closeDownloadModal}
                disabled={downloadSubmitting}
              >
                Отмена
              </button>

              <button
                className="download-submit-button"
                onClick={() => void submitDownload()}
                disabled={
                  downloadModalLoading ||
                  downloadSubmitting ||
                  selectedDownloadChapterIds.length === 0 ||
                  !downloadOutputDir ||
                  !downloadModalLibraryId
                }
              >
                {downloadSubmitting
                  ? "Загрузка..."
                  : `Загрузить (${selectedDownloadChapterIds.length})`}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
