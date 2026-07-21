from contextlib import asynccontextmanager
from hashlib import sha256
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pathlib import Path
from database import init_db, IMAGES_DIR
from image_store import ACCEPTED_CONTENT_TYPES, MAX_IMAGE_BYTES
from routers import categories, library, prompts


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="PromptVault", lifespan=lifespan)

# The images directory is created by init_db during startup. Disable the
# import-time directory check so the application can boot from a clean install.
app.mount(
    "/images",
    StaticFiles(directory=str(IMAGES_DIR), check_dir=False),
    name="images",
)

# Mount static assets (JS/CSS)
STATIC_DIR = Path(__file__).parent / "static"
RUNTIME_ASSETS = (
    "app.css",
    "vendor/alpine-3.14.9.min.js",
    "api.js",
    "state.js",
    "categories.js",
    "prompts.js",
    "modal.js",
    "library.js",
    "app.js",
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Routers
app.include_router(categories.router)
app.include_router(prompts.router)
app.include_router(library.router)


@app.get("/api/config")
def config():
    return {
        "accepted_image_types": ACCEPTED_CONTENT_TYPES,
        "max_image_bytes": MAX_IMAGE_BYTES,
    }

# Serve the SPA for all non-API routes
TEMPLATE = Path(__file__).parent / "templates" / "index.html"


def asset_version():
    digest = sha256()
    for relative_path in RUNTIME_ASSETS:
        digest.update(relative_path.encode())
        digest.update((STATIC_DIR / relative_path).read_bytes())
    return digest.hexdigest()[:12]


@app.get("/")
def index():
    html = TEMPLATE.read_text(encoding="utf-8").replace(
        "{{ asset_version }}",
        asset_version(),
    )
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})
