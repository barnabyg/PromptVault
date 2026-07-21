from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile

import database


MAX_IMAGE_BYTES = 20 * 1024 * 1024
CONTENT_TYPE_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
ACCEPTED_CONTENT_TYPES = tuple(CONTENT_TYPE_EXTENSIONS)


def store_image(prompt_id: int, upload: UploadFile) -> str:
    if upload.content_type not in CONTENT_TYPE_EXTENSIONS:
        raise HTTPException(400, "Unsupported image type. Use JPEG, PNG, or WebP.")

    data = upload.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(400, "Image exceeds 20 MB limit.")

    extension = CONTENT_TYPE_EXTENSIONS[upload.content_type]
    filename = f"prompt_{prompt_id}_{uuid4().hex}{extension}"
    (database.IMAGES_DIR / filename).write_bytes(data)
    return filename


def delete_image(image_path: str | None):
    if image_path:
        safe_name = Path(image_path).name
        (database.IMAGES_DIR / safe_name).unlink(missing_ok=True)
