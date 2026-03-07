import os
from pathlib import Path
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from database import get_db, IMAGES_DIR

router = APIRouter(prefix="/api/prompts", tags=["prompts"])

MAX_IMAGE_BYTES = 20 * 1024 * 1024  # 20 MB
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
EXT_MAP = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def _save_image(prompt_id: int, file: UploadFile) -> str:
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(400, "Unsupported image type. Use JPEG, PNG, or WebP.")
    data = file.file.read()
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(400, "Image exceeds 20 MB limit.")
    ext = EXT_MAP[file.content_type]
    filename = f"prompt_{prompt_id}{ext}"
    path = IMAGES_DIR / filename
    path.write_bytes(data)
    return filename


def _delete_image(image_path: str | None):
    if image_path:
        target = IMAGES_DIR / image_path
        target.unlink(missing_ok=True)


def _row_to_dict(row) -> dict:
    d = dict(row)
    if d.get("image_path"):
        d["image_url"] = f"/images/{d['image_path']}"
    else:
        d["image_url"] = None
    return d


@router.get("")
def list_prompts(
    category_id: int | None = None,
    uncategorised: bool = False,
    search: str | None = None,
    sort: str = "newest",
    page: int = 1,
    per_page: int = 24,
):
    conn = get_db()
    conditions = []
    params: list = []

    if uncategorised:
        conditions.append("p.category_id IS NULL")
    elif category_id is not None:
        conditions.append("p.category_id = ?")
        params.append(category_id)

    if search:
        conditions.append("p.text LIKE ? COLLATE NOCASE")
        params.append(f"%{search}%")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    offset = (page - 1) * per_page

    total = conn.execute(
        f"SELECT COUNT(*) FROM prompts p {where}", params
    ).fetchone()[0]

    order = {
        "oldest": "p.created_at ASC",
        "alpha":  "p.text COLLATE NOCASE ASC",
    }.get(sort, "p.created_at DESC")

    rows = conn.execute(
        f"""
        SELECT p.id, p.text, p.category_id, p.image_path, p.created_at, p.updated_at,
               c.name AS category_name, c.color AS category_color
        FROM prompts p
        LEFT JOIN categories c ON c.id = p.category_id
        {where}
        ORDER BY {order}
        LIMIT ? OFFSET ?
        """,
        params + [per_page, offset],
    ).fetchall()
    conn.close()

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "prompts": [_row_to_dict(r) for r in rows],
    }


@router.post("", status_code=201)
async def create_prompt(
    text: str = Form(...),
    category_id: int | None = Form(None),
    image: UploadFile | None = File(None),
):
    if not text.strip():
        raise HTTPException(400, "Prompt text is required.")
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO prompts (text, category_id) VALUES (?, ?)",
        (text.strip(), category_id),
    )
    prompt_id = cur.lastrowid
    image_path = None
    if image and image.filename:
        image_path = _save_image(prompt_id, image)
        conn.execute("UPDATE prompts SET image_path=? WHERE id=?", (image_path, prompt_id))
    conn.commit()
    row = conn.execute(
        """SELECT p.*, c.name AS category_name, c.color AS category_color
           FROM prompts p LEFT JOIN categories c ON c.id=p.category_id
           WHERE p.id=?""",
        (prompt_id,),
    ).fetchone()
    conn.close()
    return _row_to_dict(row)


@router.get("/{prompt_id}")
def get_prompt(prompt_id: int):
    conn = get_db()
    row = conn.execute(
        """SELECT p.*, c.name AS category_name, c.color AS category_color
           FROM prompts p LEFT JOIN categories c ON c.id=p.category_id
           WHERE p.id=?""",
        (prompt_id,),
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(404, "Prompt not found.")
    return _row_to_dict(row)


class PromptUpdate(BaseModel):
    text: str | None = None
    category_id: int | None = None
    clear_category: bool = False


@router.put("/{prompt_id}")
def update_prompt(prompt_id: int, body: PromptUpdate):
    conn = get_db()
    row = conn.execute("SELECT * FROM prompts WHERE id=?", (prompt_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Prompt not found.")
    text = body.text.strip() if body.text is not None else row["text"]
    if body.clear_category:
        category_id = None
    elif body.category_id is not None:
        category_id = body.category_id
    else:
        category_id = row["category_id"]
    conn.execute(
        "UPDATE prompts SET text=?, category_id=?, updated_at=datetime('now') WHERE id=?",
        (text, category_id, prompt_id),
    )
    conn.commit()
    updated = conn.execute(
        """SELECT p.*, c.name AS category_name, c.color AS category_color
           FROM prompts p LEFT JOIN categories c ON c.id=p.category_id
           WHERE p.id=?""",
        (prompt_id,),
    ).fetchone()
    conn.close()
    return _row_to_dict(updated)


@router.put("/{prompt_id}/image")
async def update_image(prompt_id: int, image: UploadFile = File(...)):
    conn = get_db()
    row = conn.execute("SELECT * FROM prompts WHERE id=?", (prompt_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Prompt not found.")
    _delete_image(row["image_path"])
    image_path = _save_image(prompt_id, image)
    conn.execute(
        "UPDATE prompts SET image_path=?, updated_at=datetime('now') WHERE id=?",
        (image_path, prompt_id),
    )
    conn.commit()
    conn.close()
    return {"image_path": image_path, "image_url": f"/images/{image_path}"}


@router.delete("/{prompt_id}", status_code=204)
def delete_prompt(prompt_id: int):
    conn = get_db()
    row = conn.execute("SELECT * FROM prompts WHERE id=?", (prompt_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Prompt not found.")
    _delete_image(row["image_path"])
    conn.execute("DELETE FROM prompts WHERE id=?", (prompt_id,))
    conn.commit()
    conn.close()
