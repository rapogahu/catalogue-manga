import { useEffect, useRef, useState } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import {
  getMangaList,
  getLibrary,
  addMangaToLibrary,
  removeMangaFromLibrary,
  setMangaFavorite,
  SOURCE_ID,
  type Manga,
  type LibraryManga,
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
  startMangaDownload,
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


  const [downloadErrors, setDownloadErrors] = useState<
    Record<string, string>
  >({});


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

    const cacheKey = JSON.stringify([activeTab, search.trim()]);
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
        const result = await getMangaList(activeTab, search, 1);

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
  }, [activeTab, search, activePage]);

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
        const cacheKey = JSON.stringify([activeTab, search.trim()]);

        try {
          const result = await getMangaList(
            activeTab,
            search,
            nextPage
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
      // Добавляем произведение.
      await addMangaToLibrary(SOURCE_ID, manga);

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

  async function handleDownload(
    mangaId: number,
    downloadKey: string,
  ) {
    if (downloadStates[downloadKey] === "running") return;

    try {
      const outputDir = await selectDownloadFolder();

      // Пользователь закрыл окно выбора папки.
      if (!outputDir) return;

      setDownloadStates((current) => ({
        ...current,
        [downloadKey]: "running",
      }));

      const result = await startMangaDownload(mangaId, outputDir);

      // Следим за состоянием фоновой загрузки.
      let status = "running";

      while (status === "running") {
        await new Promise((resolve) => window.setTimeout(resolve, 1000));

        const job = await getDownloadStatus(result.job_id);
        status = job.status;
      }

      if (status === "failed") {
        throw new Error("Не удалось скачать мангу");
      }

      // Обновляем библиотеку после завершения загрузки.
      const updatedLibrary = await getLibrary();
      setLibraryItems(updatedLibrary);

      setDownloadStates((current) => ({
        ...current,
        [downloadKey]: status,
      }));

    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Не удалось скачать мангу";

      setDownloadStates((current) => ({
        ...current,
        [downloadKey]: "error",
      }));

      setDownloadErrors((current) => ({
        ...current,
        [downloadKey]: message,
      }));
    }
  }



  async function handleCatalogueDownload(manga: Manga) {
    const downloadKey = `catalogue-${manga.id}`;

    try {
      // Ищем произведение в библиотеке
      let currentLibrary = await getLibrary();

      let libraryManga = currentLibrary.find(
        (item) => item.external_id === manga.id
      );

      // Если его ещё нет — добавляем.
      if (!libraryManga) {
        await addMangaToLibrary(SOURCE_ID, manga);

        currentLibrary = await getLibrary();

        libraryManga = currentLibrary.find(
          (item) => item.external_id === manga.id
        );

        if (!libraryManga) {
          throw new Error("Не удалось добавить мангу в библиотеку");
        }

        setLibraryItems(currentLibrary);
      }

      await handleDownload(libraryManga.id, downloadKey);

    } catch (err) {
        setDownloadErrors((current) => ({
          ...current,
          [downloadKey]:
            err instanceof Error
              ? err.message
              : "Не удалось подготовить мангу к скачиванию",
        }));

        setDownloadStates((current) => ({
          ...current,
          [downloadKey]: "error",
        }));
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
          <button
            className={`nav-item ${activePage === "Browse" ? "active" : ""}`}
            onClick={() => setActivePage("Browse")}
          >
            <span className="nav-icon">⌕</span>
            <span className="nav-label">
              <strong>Browse</strong>
              <small>MangaDex • RU</small>
            </span>
            <span className="nav-arrow">›</span>
          </button>

          <button
            className={`nav-item ${activePage === "My collection" ? "active" : ""}`}
            onClick={() => setActivePage("My collection")}
          >
            <span className="nav-icon">♡</span>
            <span className="nav-label">
              <strong>My collection</strong>
            </span>
          </button>

          <button
            className={`nav-item ${activePage === "Statistics" ? "active" : ""}`}
            onClick={() => setActivePage("Statistics")}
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

      <main className="main">
        {activePage === "Statistics" ? (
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
                <strong>Фильтры</strong>
                <span>
                  Жанры, статус и год выпуска добавим следующим этапом.
                </span>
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
                                  src={
                                    manga.cover_url
                                      ? `http://127.0.0.1:8000/covers/?url=${encodeURIComponent(manga.cover_url)}`
                                      : undefined
                                  }
                                  alt={manga.title}
                                  loading="lazy"
                                />
                              ) : (
                                <div className="cover-placeholder">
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
                                  onClick={() => void handleCatalogueDownload(manga)}
                                >
                                  {downloadStates[`catalogue-${manga.id}`] === "running"
                                    ? "…"
                                    : "↓"}
                                </button>
                              </div>

                            </div>

                            <div className="card-info">
                              <strong title={manga.title}>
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
                                src={
                                  manga.cover_url
                                    ? `http://127.0.0.1:8000/covers/?url=${encodeURIComponent(manga.cover_url)}`
                                    : undefined
                                }
                                alt={manga.title}
                                loading="lazy"
                              />
                            ) : (
                              <div className="cover-placeholder">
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
                                  onClick={() =>
                                    void handleDownload(manga.id, `library-${manga.id}`)
                                  }
                                >
                                  {downloadStates[`library-${manga.id}`] === "running"
                                    ? "…"
                                    : "↓"}
                                </button>
                              </div>


                          </div>

                          <div className="card-info">
                            <strong title={manga.title}>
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
    </div>
  );
}

export default App;
