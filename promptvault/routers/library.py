import io
import json
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Literal
from uuid import uuid4
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError, field_validator

import database
from image_store import MAX_IMAGE_BYTES


router = APIRouter(prefix="/api/library", tags=["library"])

MANIFEST_NAME = "library.json"
FORMAT_NAME = "promptvault-library"
FORMAT_VERSION = 1
VALID_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_ARCHIVE_BYTES = 2 * 1024 * 1024 * 1024
MAX_EXPANDED_BYTES = 20 * 1024 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 100_001
MAX_MANIFEST_BYTES = 5 * 1024 * 1024


class LibraryCategory(BaseModel):
    id: int = Field(gt=0)
    name: str
    color: str
    sort_order: int

    @field_validator("name")
    @classmethod
    def category_name_must_not_be_blank(cls, value: str) -> str:
        clean_name = value.strip()
        if not clean_name:
            raise ValueError("Category name must not be blank.")
        return clean_name


class LibraryPrompt(BaseModel):
    id: int = Field(gt=0)
    text: str
    image: str | None
    created_at: str
    updated_at: str
    category_ids: list[int]

    @field_validator("text")
    @classmethod
    def prompt_text_must_not_be_blank(cls, value: str) -> str:
        clean_text = value.strip()
        if not clean_text:
            raise ValueError("Prompt text must not be blank.")
        return clean_text


class LibraryManifest(BaseModel):
    format: Literal["promptvault-library"]
    version: Literal[1]
    exported_at: str
    categories: list[LibraryCategory]
    prompts: list[LibraryPrompt]


def _invalid_manifest(error: Exception | None = None):
    exception = HTTPException(
        400, "Import file contains an invalid PromptVault manifest."
    )
    if error is None:
        raise exception
    raise exception from error


def _corrupt_archive_member(error: Exception):
    raise HTTPException(
        400, "Import file contains a corrupt archive member."
    ) from error


def _verify_archive_member(archive: ZipFile, member_name: str) -> None:
    try:
        with archive.open(member_name) as member:
            while member.read(1024 * 1024):
                pass
    except (BadZipFile, RuntimeError, NotImplementedError, OSError) as error:
        _corrupt_archive_member(error)


def _read_manifest(archive: ZipFile) -> dict:
    try:
        raw_manifest = json.loads(archive.read(MANIFEST_NAME))
    except (BadZipFile, RuntimeError, NotImplementedError, OSError) as error:
        _corrupt_archive_member(error)
    except (KeyError, UnicodeDecodeError, json.JSONDecodeError) as error:
        _invalid_manifest(error)

    if not isinstance(raw_manifest, dict):
        _invalid_manifest()
    if (
        raw_manifest.get("format") != FORMAT_NAME
        or raw_manifest.get("version") != FORMAT_VERSION
    ):
        raise HTTPException(400, "Unsupported PromptVault export format or version.")

    try:
        manifest = LibraryManifest.model_validate(raw_manifest)
    except ValidationError as error:
        _invalid_manifest(error)

    category_ids = [category.id for category in manifest.categories]
    prompt_ids = [prompt.id for prompt in manifest.prompts]
    image_members = [prompt.image for prompt in manifest.prompts if prompt.image]
    if (
        len(category_ids) != len(set(category_ids))
        or len(prompt_ids) != len(set(prompt_ids))
        or len(image_members) != len(set(image_members))
    ):
        _invalid_manifest()

    known_category_ids = set(category_ids)
    archive_names = archive.namelist()
    for prompt in manifest.prompts:
        if (
            len(prompt.category_ids) != len(set(prompt.category_ids))
            or not set(prompt.category_ids) <= known_category_ids
        ):
            _invalid_manifest()
        if prompt.image:
            image_path = PurePosixPath(prompt.image)
            if (
                len(image_path.parts) != 2
                or image_path.parts[0] != "images"
                or image_path.suffix.lower() not in VALID_IMAGE_EXTENSIONS
                or archive_names.count(prompt.image) != 1
                or archive.getinfo(prompt.image).file_size > MAX_IMAGE_BYTES
            ):
                _invalid_manifest()
            _verify_archive_member(archive, prompt.image)

    return manifest.model_dump()


def _build_manifest(conn) -> dict:
    categories = [
        dict(row)
        for row in conn.execute(
            """SELECT id, name, color, sort_order
               FROM categories
               ORDER BY sort_order, name COLLATE NOCASE, id"""
        )
    ]
    category_ids_by_prompt: dict[int, list[int]] = {}
    for row in conn.execute(
        """SELECT prompt_id, category_id
           FROM prompt_categories
           ORDER BY prompt_id, category_id"""
    ):
        category_ids_by_prompt.setdefault(row["prompt_id"], []).append(
            row["category_id"]
        )

    prompts = []
    for row in conn.execute(
        """SELECT id, text, image_path, created_at, updated_at
           FROM prompts
           ORDER BY id"""
    ):
        image = f"images/{Path(row['image_path']).name}" if row["image_path"] else None
        prompts.append(
            {
                "id": row["id"],
                "text": row["text"],
                "image": image,
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "category_ids": category_ids_by_prompt.get(row["id"], []),
            }
        )

    return {
        "format": FORMAT_NAME,
        "version": FORMAT_VERSION,
        "exported_at": datetime.now(UTC).isoformat(),
        "categories": categories,
        "prompts": prompts,
    }


@router.get("/export/stats")
def export_stats():
    with database.get_db() as conn:
        return {
            "prompt_count": conn.execute("SELECT COUNT(*) FROM prompts").fetchone()[0],
            "category_count": conn.execute(
                "SELECT COUNT(*) FROM categories"
            ).fetchone()[0],
        }


@router.get("/export")
def export_library():
    with database.get_db() as conn:
        manifest = _build_manifest(conn)

    output = io.BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            MANIFEST_NAME,
            json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        )
        for prompt in manifest["prompts"]:
            if prompt["image"]:
                image_path = database.IMAGES_DIR / Path(prompt["image"]).name
                archive.write(image_path, prompt["image"])

    filename = f"promptvault-{datetime.now().date().isoformat()}.zip"
    return Response(
        content=output.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-PromptVault-Prompt-Count": str(len(manifest["prompts"])),
            "X-PromptVault-Category-Count": str(len(manifest["categories"])),
        },
    )


def _store_imported_image(prompt_id: int, member_name: str, data: bytes) -> str:
    extension = Path(member_name).suffix.lower()
    if extension == ".jpeg":
        extension = ".jpg"
    filename = f"prompt_{prompt_id}_{uuid4().hex}{extension}"
    (database.IMAGES_DIR / filename).write_bytes(data)
    return filename


@router.post("/import")
def import_library(library: UploadFile = File(...)):
    stored_images: list[str] = []
    library.file.seek(0, 2)
    archive_size = library.file.tell()
    library.file.seek(0)
    if archive_size > MAX_ARCHIVE_BYTES:
        raise HTTPException(413, "Import file is too large.")

    try:
        archive = ZipFile(library.file)
    except BadZipFile as error:
        raise HTTPException(
            400, "Import file must be a valid PromptVault export."
        ) from error

    with archive:
        archive_members = archive.infolist()
        if (
            len(archive_members) > MAX_ARCHIVE_MEMBERS
            or sum(member.file_size for member in archive_members)
            > MAX_EXPANDED_BYTES
        ):
            raise HTTPException(413, "Import archive expands beyond safe limits.")
        try:
            manifest_size = archive.getinfo(MANIFEST_NAME).file_size
        except KeyError as error:
            _invalid_manifest(error)
        if manifest_size > MAX_MANIFEST_BYTES:
            raise HTTPException(413, "Import manifest is too large.")

        manifest = _read_manifest(archive)
        categories_imported = 0
        categories_matched = 0
        prompts_imported = 0
        prompts_matched = 0
        images_imported = 0
        images_skipped = 0
        assignments_imported = 0
        assignments_matched = 0

        try:
            with database.get_db() as conn:
                category_ids: dict[int, int] = {}
                existing_categories: dict[str, int] = {}
                for row in conn.execute(
                    "SELECT id, name FROM categories ORDER BY id"
                ):
                    existing_categories.setdefault(
                        row["name"].strip().casefold(), row["id"]
                    )

                for category in manifest["categories"]:
                    category_key = category["name"].strip().casefold()
                    if category_key in existing_categories:
                        category_id = existing_categories[category_key]
                        categories_matched += 1
                    else:
                        cursor = conn.execute(
                            """INSERT INTO categories (name, color, sort_order)
                               VALUES (?, ?, ?)""",
                            (
                                category["name"].strip(),
                                category["color"],
                                category["sort_order"],
                            ),
                        )
                        category_id = cursor.lastrowid
                        existing_categories[category_key] = category_id
                        categories_imported += 1
                    category_ids[category["id"]] = category_id

                for prompt in manifest["prompts"]:
                    clean_text = prompt["text"].strip()
                    existing = conn.execute(
                        """SELECT id, image_path FROM prompts
                           WHERE text = ? ORDER BY id LIMIT 1""",
                        (clean_text,),
                    ).fetchone()
                    if existing:
                        prompt_id = existing["id"]
                        image_path = existing["image_path"]
                        prompts_matched += 1
                    else:
                        cursor = conn.execute(
                            """INSERT INTO prompts
                               (text, created_at, updated_at)
                               VALUES (?, ?, ?)""",
                            (
                                clean_text,
                                prompt["created_at"],
                                prompt["updated_at"],
                            ),
                        )
                        prompt_id = cursor.lastrowid
                        image_path = None
                        prompts_imported += 1

                    for category_id in prompt["category_ids"]:
                        cursor = conn.execute(
                            """INSERT OR IGNORE INTO prompt_categories
                               (prompt_id, category_id) VALUES (?, ?)""",
                            (prompt_id, category_ids[category_id]),
                        )
                        if cursor.rowcount:
                            assignments_imported += 1
                        else:
                            assignments_matched += 1

                    if prompt["image"] and image_path is None:
                        image_data = archive.read(prompt["image"])
                        stored_image = _store_imported_image(
                            prompt_id, prompt["image"], image_data
                        )
                        stored_images.append(stored_image)
                        conn.execute(
                            "UPDATE prompts SET image_path=? WHERE id=?",
                            (stored_image, prompt_id),
                        )
                        images_imported += 1
                    elif prompt["image"]:
                        images_skipped += 1
        except Exception:
            for stored_image in stored_images:
                (database.IMAGES_DIR / stored_image).unlink(missing_ok=True)
            raise

    return {
        "categories": {
            "imported": categories_imported,
            "matched": categories_matched,
        },
        "prompts": {"imported": prompts_imported, "matched": prompts_matched},
        "images": {"imported": images_imported, "skipped": images_skipped},
        "assignments": {
            "imported": assignments_imported,
            "matched": assignments_matched,
        },
    }
