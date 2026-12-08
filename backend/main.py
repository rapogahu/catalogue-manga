import sys
from pathlib import Path
from contextlib import asynccontextmanager

PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.extensions.manager import ExtensionManager
from routers.extensions import router as extensions_router
from routers.catalogue import router as catalogue_router
from routers.library import router as library_router
from routers.covers import router as covers_router
from backend.routers.downloads import router as downloads_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    manager = ExtensionManager()
    manager.load_all()
    app.state.extension_manager = manager
    yield


app = FastAPI(
    title="CatalogueManga API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:1420",
        "http://tauri.localhost",
        "https://tauri.localhost",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(extensions_router)
app.include_router(catalogue_router)
app.include_router(library_router)
app.include_router(covers_router)
app.include_router(downloads_router)


@app.get("/health")
def health():
    return {"status": "ok"}
