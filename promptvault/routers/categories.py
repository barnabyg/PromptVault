import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from database import get_db


router = APIRouter(prefix="/api/categories", tags=["categories"])

PALETTE = [
    "#6366f1",
    "#ec4899",
    "#f59e0b",
    "#10b981",
    "#3b82f6",
    "#ef4444",
    "#8b5cf6",
    "#14b8a6",
    "#f97316",
    "#84cc16",
]


class CategoryCreate(BaseModel):
    name: str
    color: str | None = None
    sort_order: int | None = None


class CategoryUpdate(BaseModel):
    name: str | None = None
    color: str | None = None
    sort_order: int | None = None


class CategoryOrder(BaseModel):
    category_ids: list[int]


def _clean_category_name(name: str) -> str:
    clean_name = name.strip()
    if not clean_name:
        raise HTTPException(400, "Category name is required.")
    return clean_name


def _raise_category_integrity_error(error: sqlite3.IntegrityError, name: str):
    if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
        raise HTTPException(400, f"Category '{name}' already exists.") from error
    raise error


@router.get("")
def list_categories():
    with get_db() as conn:
        rows = conn.execute("""
            SELECT c.id, c.name, c.color, c.sort_order,
                   COUNT(pc.prompt_id) AS prompt_count
            FROM categories c
            LEFT JOIN prompt_categories pc ON pc.category_id = c.id
            GROUP BY c.id
            ORDER BY c.sort_order, c.name COLLATE NOCASE
        """).fetchall()
        uncategorised_count = conn.execute(
            """SELECT COUNT(*) FROM prompts p
               WHERE NOT EXISTS (
                   SELECT 1 FROM prompt_categories pc WHERE pc.prompt_id = p.id
               )"""
        ).fetchone()[0]
        total_prompt_count = conn.execute("SELECT COUNT(*) FROM prompts").fetchone()[0]

    return {
        "categories": [dict(row) for row in rows],
        "uncategorised_count": uncategorised_count,
        "total_prompt_count": total_prompt_count,
    }


@router.post("", status_code=201)
def create_category(body: CategoryCreate):
    name = _clean_category_name(body.name)
    try:
        with get_db() as conn:
            color = body.color
            if color is None:
                count = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
                color = PALETTE[count % len(PALETTE)]
            sort_order = body.sort_order
            if sort_order is None:
                sort_order = conn.execute(
                    """SELECT COUNT(*) FROM categories
                       WHERE name COLLATE NOCASE < ?""",
                    (name,),
                ).fetchone()[0]
                conn.execute(
                    "UPDATE categories SET sort_order=sort_order+1 "
                    "WHERE sort_order >= ?",
                    (sort_order,),
                )

            cursor = conn.execute(
                "INSERT INTO categories (name, color, sort_order) VALUES (?, ?, ?)",
                (name, color, sort_order),
            )
            row = conn.execute(
                "SELECT id, name, color, sort_order FROM categories WHERE id=?",
                (cursor.lastrowid,),
            ).fetchone()
    except sqlite3.IntegrityError as error:
        _raise_category_integrity_error(error, name)

    return dict(row)


@router.put("/order", status_code=204)
def reorder_categories(body: CategoryOrder):
    if len(body.category_ids) != len(set(body.category_ids)):
        raise HTTPException(400, "Category order contains duplicate IDs.")

    with get_db() as conn:
        existing_ids = {
            row["id"] for row in conn.execute("SELECT id FROM categories")
        }
        if set(body.category_ids) != existing_ids:
            raise HTTPException(400, "Category order must include every category.")
        for sort_order, category_id in enumerate(body.category_ids):
            conn.execute(
                "UPDATE categories SET sort_order=? WHERE id=?",
                (sort_order, category_id),
            )


@router.put("/{cat_id}")
def update_category(cat_id: int, body: CategoryUpdate):
    requested_name = body.name
    try:
        with get_db() as conn:
            current = conn.execute(
                "SELECT * FROM categories WHERE id=?", (cat_id,)
            ).fetchone()
            if current is None:
                raise HTTPException(404, "Category not found.")

            name = (
                _clean_category_name(requested_name)
                if requested_name is not None
                else current["name"]
            )
            color = body.color if body.color is not None else current["color"]
            sort_order = (
                body.sort_order
                if body.sort_order is not None
                else current["sort_order"]
            )
            conn.execute(
                """UPDATE categories
                   SET name=?, color=?, sort_order=? WHERE id=?""",
                (name, color, sort_order, cat_id),
            )
            row = conn.execute(
                "SELECT id, name, color, sort_order FROM categories WHERE id=?",
                (cat_id,),
            ).fetchone()
    except sqlite3.IntegrityError as error:
        _raise_category_integrity_error(
            error,
            requested_name if requested_name is not None else str(cat_id),
        )

    return dict(row)


@router.delete("/{cat_id}", status_code=204)
def delete_category(cat_id: int):
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM categories WHERE id=?", (cat_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Category not found.")
        conn.execute("DELETE FROM categories WHERE id=?", (cat_id,))
