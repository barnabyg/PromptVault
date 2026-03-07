from collections import defaultdict
from pathlib import Path
from typing import List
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
    (IMAGES_DIR / filename).write_bytes(data)
    return filename


def _delete_image(image_path: str | None):
    if image_path:
        (IMAGES_DIR / image_path).unlink(missing_ok=True)


def _attach_categories(conn, prompts: list[dict]) -> list[dict]:
    """Fetch categories for a list of prompt dicts and attach them in-place."""
    if not prompts:
        return prompts
    ids = [p["id"] for p in prompts]
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT pc.prompt_id, c.id, c.name, c.color
            FROM prompt_categories pc
            JOIN categories c ON c.id = pc.category_id
            WHERE pc.prompt_id IN ({placeholders})
            ORDER BY c.sort_order, c.name COLLATE NOCASE""",
        ids,
    ).fetchall()
    cats_by_prompt: dict[int, list] = defaultdict(list)
    for r in rows:
        cats_by_prompt[r["prompt_id"]].append(
            {"id": r["id"], "name": r["name"], "color": r["color"]}
        )
    for p in prompts:
        p["categories"] = cats_by_prompt.get(p["id"], [])
    return prompts


def _row_to_dict(row) -> dict:
    d = dict(row)
    d["image_url"] = f"/images/{d['image_path']}" if d.get("image_path") else None
    return d


def _set_categories(conn, prompt_id: int, category_ids: list[int]):
    conn.execute("DELETE FROM prompt_categories WHERE prompt_id=?", (prompt_id,))
    for cat_id in category_ids:
        conn.execute(
            "INSERT OR IGNORE INTO prompt_categories (prompt_id, category_id) VALUES (?, ?)",
            (prompt_id, cat_id),
        )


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
        conditions.append("p.id NOT IN (SELECT prompt_id FROM prompt_categories)")
    elif category_id is not None:
        conditions.append(
            "p.id IN (SELECT prompt_id FROM prompt_categories WHERE category_id = ?)"
        )
        params.append(category_id)

    if search:
        conditions.append("p.text LIKE ? COLLATE NOCASE")
        params.append(f"%{search}%")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    offset = (page - 1) * per_page
    order = {
        "oldest": "p.created_at ASC",
        "alpha": "p.text COLLATE NOCASE ASC",
    }.get(sort, "p.created_at DESC")

    total = conn.execute(
        f"SELECT COUNT(*) FROM prompts p {where}", params
    ).fetchone()[0]

    rows = conn.execute(
        f"""SELECT p.id, p.text, p.image_path, p.created_at, p.updated_at
            FROM prompts p {where}
            ORDER BY {order} LIMIT ? OFFSET ?""",
        params + [per_page, offset],
    ).fetchall()

    prompts = [_row_to_dict(r) for r in rows]
    _attach_categories(conn, prompts)
    conn.close()

    return {"total": total, "page": page, "per_page": per_page, "prompts": prompts}


@router.post("", status_code=201)
async def create_prompt(
    text: str = Form(...),
    category_ids: List[int] = Form(default=[]),
    image: UploadFile | None = File(None),
):
    if not text.strip():
        raise HTTPException(400, "Prompt text is required.")
    conn = get_db()
    cur = conn.execute("INSERT INTO prompts (text) VALUES (?)", (text.strip(),))
    prompt_id = cur.lastrowid
    if category_ids:
        _set_categories(conn, prompt_id, category_ids)
    if image and image.filename:
        image_path = _save_image(prompt_id, image)
        conn.execute("UPDATE prompts SET image_path=? WHERE id=?", (image_path, prompt_id))
    conn.commit()
    row = conn.execute(
        "SELECT id, text, image_path, created_at, updated_at FROM prompts WHERE id=?",
        (prompt_id,),
    ).fetchone()
    prompt = _row_to_dict(row)
    _attach_categories(conn, [prompt])
    conn.close()
    return prompt


@router.get("/{prompt_id}")
def get_prompt(prompt_id: int):
    conn = get_db()
    row = conn.execute(
        "SELECT id, text, image_path, created_at, updated_at FROM prompts WHERE id=?",
        (prompt_id,),
    ).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Prompt not found.")
    prompt = _row_to_dict(row)
    _attach_categories(conn, [prompt])
    conn.close()
    return prompt


class PromptUpdate(BaseModel):
    text: str | None = None
    category_ids: list[int] | None = None  # None = don't change; [] = clear all


@router.put("/{prompt_id}")
def update_prompt(prompt_id: int, body: PromptUpdate):
    conn = get_db()
    row = conn.execute("SELECT * FROM prompts WHERE id=?", (prompt_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Prompt not found.")
    text = body.text.strip() if body.text is not None else row["text"]
    conn.execute(
        "UPDATE prompts SET text=?, updated_at=datetime('now') WHERE id=?",
        (text, prompt_id),
    )
    if body.category_ids is not None:
        _set_categories(conn, prompt_id, body.category_ids)
    conn.commit()
    updated = conn.execute(
        "SELECT id, text, image_path, created_at, updated_at FROM prompts WHERE id=?",
        (prompt_id,),
    ).fetchone()
    prompt = _row_to_dict(updated)
    _attach_categories(conn, [prompt])
    conn.close()
    return prompt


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
    # prompt_categories rows removed by ON DELETE CASCADE
    conn.execute("DELETE FROM prompts WHERE id=?", (prompt_id,))
    conn.commit()
    conn.close()
