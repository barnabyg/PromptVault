import sqlite3
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel

from database import get_db
from image_store import delete_image, store_image


router = APIRouter(prefix="/api/prompts", tags=["prompts"])

PROMPT_SELECT = """
    SELECT p.id, p.text, p.image_path, p.created_at, p.updated_at
    FROM prompts p
"""


def _row_to_prompt(row) -> dict:
    return {
        "id": row["id"],
        "text": row["text"],
        "category_id": None,
        "image_path": row["image_path"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "image_url": f"/images/{row['image_path']}" if row["image_path"] else None,
        "category": None,
        "categories": [],
    }


def _attach_categories(conn, prompts: list[dict]) -> None:
    if not prompts:
        return

    prompts_by_id = {prompt["id"]: prompt for prompt in prompts}
    placeholders = ",".join("?" for _ in prompts_by_id)
    rows = conn.execute(
        f"""SELECT pc.prompt_id, c.id, c.name, c.color
            FROM prompt_categories pc
            JOIN categories c ON c.id = pc.category_id
            WHERE pc.prompt_id IN ({placeholders})
            ORDER BY c.sort_order, c.name COLLATE NOCASE, c.id""",
        list(prompts_by_id),
    ).fetchall()
    for row in rows:
        prompts_by_id[row["prompt_id"]]["categories"].append(
            {"id": row["id"], "name": row["name"], "color": row["color"]}
        )

    # Singular aliases keep already-open clients working during the migration.
    for prompt in prompts:
        if prompt["categories"]:
            prompt["category"] = prompt["categories"][0]
            prompt["category_id"] = prompt["category"]["id"]


def _fetch_prompt(conn, prompt_id: int) -> dict | None:
    row = conn.execute(
        f"{PROMPT_SELECT} WHERE p.id = ?",
        (prompt_id,),
    ).fetchone()
    if row is None:
        return None
    prompt = _row_to_prompt(row)
    _attach_categories(conn, [prompt])
    return prompt


def _set_categories(conn, prompt_id: int, category_ids: list[int]) -> None:
    conn.execute("DELETE FROM prompt_categories WHERE prompt_id=?", (prompt_id,))
    conn.executemany(
        "INSERT INTO prompt_categories (prompt_id, category_id) VALUES (?, ?)",
        [(prompt_id, category_id) for category_id in dict.fromkeys(category_ids)],
    )


def _invalid_category(error: sqlite3.IntegrityError):
    if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
        raise HTTPException(400, "Category does not exist.") from error
    raise error


@router.get("")
def list_prompts(
    category_id: int | None = None,
    uncategorised: bool = False,
    search: str | None = None,
    sort: Literal["newest", "oldest", "alpha"] = "newest",
    page: int = Query(1, ge=1),
    per_page: int = Query(24, ge=1, le=100),
):
    conditions = []
    params: list = []

    if uncategorised:
        conditions.append(
            "NOT EXISTS (SELECT 1 FROM prompt_categories pc "
            "WHERE pc.prompt_id = p.id)"
        )
    elif category_id is not None:
        conditions.append(
            "EXISTS (SELECT 1 FROM prompt_categories pc "
            "WHERE pc.prompt_id = p.id AND pc.category_id = ?)"
        )
        params.append(category_id)

    if search:
        conditions.append("p.text LIKE ? ESCAPE '\\' COLLATE NOCASE")
        escaped_search = (
            search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        params.append(f"%{escaped_search}%")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    offset = (page - 1) * per_page
    order = {
        "oldest": "p.created_at ASC, p.id ASC",
        "alpha": "p.text COLLATE NOCASE ASC, p.id ASC",
        "newest": "p.created_at DESC, p.id DESC",
    }[sort]

    with get_db() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM prompts p {where}", params
        ).fetchone()[0]
        rows = conn.execute(
            f"{PROMPT_SELECT} {where} ORDER BY {order} LIMIT ? OFFSET ?",
            params + [per_page, offset],
        ).fetchall()
        prompts = [_row_to_prompt(row) for row in rows]
        _attach_categories(conn, prompts)

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "prompts": prompts,
    }


@router.post("", status_code=201)
async def create_prompt(
    text: str = Form(...),
    category_id: int | None = Form(None),
    category_ids: list[int] = Form(default=[]),
    image: UploadFile | None = File(None),
):
    clean_text = text.strip()
    if not clean_text:
        raise HTTPException(400, "Prompt text is required.")

    stored_image = None
    selected_category_ids = list(dict.fromkeys(category_ids))
    if not selected_category_ids and category_id is not None:
        selected_category_ids = [category_id]
    try:
        with get_db() as conn:
            cursor = conn.execute(
                "INSERT INTO prompts (text) VALUES (?)",
                (clean_text,),
            )
            prompt_id = cursor.lastrowid
            _set_categories(conn, prompt_id, selected_category_ids)
            if image and image.filename:
                stored_image = store_image(prompt_id, image)
                conn.execute(
                    "UPDATE prompts SET image_path=? WHERE id=?",
                    (stored_image, prompt_id),
                )
            prompt = _fetch_prompt(conn, prompt_id)
    except sqlite3.IntegrityError as error:
        delete_image(stored_image)
        _invalid_category(error)
    except Exception:
        delete_image(stored_image)
        raise

    return prompt


@router.get("/{prompt_id}")
def get_prompt(prompt_id: int):
    with get_db() as conn:
        prompt = _fetch_prompt(conn, prompt_id)
    if prompt is None:
        raise HTTPException(404, "Prompt not found.")
    return prompt


class PromptUpdate(BaseModel):
    text: str | None = None
    category_id: int | None = None
    category_ids: list[int] | None = None


@router.put("/{prompt_id}")
def update_prompt(prompt_id: int, body: PromptUpdate):
    try:
        with get_db() as conn:
            current = conn.execute(
                "SELECT text FROM prompts WHERE id=?",
                (prompt_id,),
            ).fetchone()
            if current is None:
                raise HTTPException(404, "Prompt not found.")

            text = current["text"]
            if body.text is not None:
                text = body.text.strip()
                if not text:
                    raise HTTPException(400, "Prompt text is required.")

            conn.execute(
                """UPDATE prompts
                   SET text=?, updated_at=datetime('now')
                   WHERE id=?""",
                (text, prompt_id),
            )
            if "category_ids" in body.model_fields_set:
                _set_categories(conn, prompt_id, body.category_ids or [])
            elif "category_id" in body.model_fields_set:
                _set_categories(
                    conn,
                    prompt_id,
                    [body.category_id] if body.category_id is not None else [],
                )
            prompt = _fetch_prompt(conn, prompt_id)
    except sqlite3.IntegrityError as error:
        _invalid_category(error)

    return prompt


@router.put("/{prompt_id}/image")
async def update_image(prompt_id: int, image: UploadFile = File(...)):
    stored_image = None
    previous_image = None
    try:
        with get_db() as conn:
            row = conn.execute(
                "SELECT image_path FROM prompts WHERE id=?",
                (prompt_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(404, "Prompt not found.")

            previous_image = row["image_path"]
            stored_image = store_image(prompt_id, image)
            conn.execute(
                """UPDATE prompts
                   SET image_path=?, updated_at=datetime('now')
                   WHERE id=?""",
                (stored_image, prompt_id),
            )
    except Exception:
        delete_image(stored_image)
        raise

    delete_image(previous_image)
    return {"image_path": stored_image, "image_url": f"/images/{stored_image}"}


@router.delete("/{prompt_id}", status_code=204)
def delete_prompt(prompt_id: int):
    with get_db() as conn:
        row = conn.execute(
            "SELECT image_path FROM prompts WHERE id=?",
            (prompt_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Prompt not found.")
        image_path = row["image_path"]
        conn.execute("DELETE FROM prompts WHERE id=?", (prompt_id,))

    delete_image(image_path)
