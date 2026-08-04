# PromptVault

PromptVault is a small, self-hosted library for keeping image-generation prompts together with their sample images. It runs entirely on your machine: the FastAPI backend stores metadata in SQLite, images on the local filesystem, and serves a lightweight Alpine.js interface with no frontend build step.

## Features

- Create, edit, copy, search, sort, and delete prompts.
- Attach an optional JPEG, PNG, or WebP sample image (up to 20 MB).
- Assign a prompt to any number of colour-coded categories.
- Filter by category or browse uncategorised prompts.
- Reorder, rename, recolour, and delete categories.
- Export the complete library to one portable file and merge it back without duplicates.
- Browse larger collections with incremental loading.
- Keep the application and its data local, with no account or cloud service required.

## Requirements

- Python 3.11 or newer
- Node.js 18 or newer, only if you want to run the frontend tests

## Quick start

### Windows

From PowerShell in the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\run.bat
```

### macOS or Linux

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cd promptvault
python -m uvicorn main:app --host 127.0.0.1 --port 43127 --reload
```

Open [http://127.0.0.1:43127](http://127.0.0.1:43127). The database and image directory are created automatically on first start.

PromptVault is designed as a single-user local application and has no authentication. Keep it bound to `127.0.0.1`; do not expose it directly to an untrusted network.

## Using PromptVault

1. Create categories from the sidebar, if you want to organise your collection first.
2. Select **Add Prompt**, enter the prompt text, choose zero or more categories, and optionally attach an image.
3. Use the card controls to copy or edit the prompt, replace its image, or delete it.
4. Search within the active category, or switch to **All** to search the complete vault.
5. Use **Export** to download prompts, categories, assignments, and images as one ZIP file. PromptVault reports the total prompts and categories before starting the download. Use **Import** to merge an exported file into the current vault.

Deleting a category removes only that category and its assignments; it does not delete the prompts. Deleting a prompt also deletes its stored sample image.

Imports match categories by their trimmed, case-insensitive names and prompts by their trimmed, exact text. Matching records are preserved; missing category assignments and images are added without overwriting existing metadata or images. Importing the same export repeatedly therefore does not create duplicates.

## Data and backups

Runtime data is stored in `promptvault/data/`:

```text
promptvault/data/
|-- promptvault.db    # Prompt and category metadata
`-- images/           # Uploaded sample images
```

This directory is excluded from Git. The in-app export is the easiest portable backup. To create an exact filesystem-level backup or restore a complete data directory, see [Data and backups](docs/data-and-backups.md).

## API

With the application running, interactive API documentation is available at:

- [Swagger UI](http://127.0.0.1:43127/docs)
- [ReDoc](http://127.0.0.1:43127/redoc)

The API covers prompt, category, and library export/import operations under `/api`, while uploaded images are served from `/images`.

## Tests

Run the backend tests from the repository root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On macOS or Linux, use `.venv/bin/python` instead. Run the dependency-free frontend tests with:

```bash
node --test tests/frontend.test.js
```

## Project layout

```text
promptvault/
|-- main.py              # FastAPI application and static mounts
|-- database.py          # SQLite setup and schema migration
|-- image_store.py       # Image validation, storage, and deletion
|-- routers/             # Prompt and category API routes
|-- static/              # CSS, Alpine.js, and application JavaScript
`-- templates/index.html # Single-page interface
tests/                   # Python and JavaScript tests
docs/                    # Supporting project documentation
PRD-PromptVault.md       # Product requirements and design background
```

For development workflow and conventions, see [Contributing](CONTRIBUTING.md).

## Current scope

PromptVault intentionally targets one person on one machine. Authentication, multi-user collaboration, prompt version history, bulk import, and direct image-generator integrations are outside the current scope.
