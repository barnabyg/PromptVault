from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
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

@app.get("/")
def index():
    return FileResponse(TEMPLATE)
