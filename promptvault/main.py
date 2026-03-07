from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
from database import init_db, IMAGES_DIR
from routers import categories, prompts

app = FastAPI(title="PromptVault")

# Initialise DB on startup
@app.on_event("startup")
def startup():
    init_db()

# Mount stored images
app.mount("/images", StaticFiles(directory=str(IMAGES_DIR)), name="images")

# Mount static assets (JS/CSS)
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Routers
app.include_router(categories.router)
app.include_router(prompts.router)

# Serve the SPA for all non-API routes
TEMPLATE = Path(__file__).parent / "templates" / "index.html"

@app.get("/")
def index():
    return FileResponse(TEMPLATE)
