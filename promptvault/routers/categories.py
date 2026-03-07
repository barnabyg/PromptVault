from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from database import get_db

router = APIRouter(prefix="/api/categories", tags=["categories"])

PALETTE = [
    "#6366f1", "#ec4899", "#f59e0b", "#10b981",
    "#3b82f6", "#ef4444", "#8b5cf6", "#14b8a6",
    "#f97316", "#84cc16",
]


class CategoryCreate(BaseModel):
    name: str
    color: str | None = None
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    name: str | None = None
    color: str | None = None
    sort_order: int | None = None


@router.get("")
def list_categories():
    conn = get_db()
    rows = conn.execute("""
        SELECT c.id, c.name, c.color, c.sort_order,
               COUNT(p.id) AS prompt_count
        FROM categories c
        LEFT JOIN prompts p ON p.category_id = c.id
        GROUP BY c.id
        ORDER BY c.sort_order, c.name COLLATE NOCASE
    """).fetchall()
    # uncategorised count
    unc = conn.execute(
        "SELECT COUNT(*) FROM prompts WHERE category_id IS NULL"
    ).fetchone()[0]
    conn.close()
    return {
        "categories": [dict(r) for r in rows],
        "uncategorised_count": unc,
    }


@router.post("", status_code=201)
def create_category(body: CategoryCreate):
    conn = get_db()
    # auto-assign colour from palette based on current count
    if body.color is None:
        count = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
        color = PALETTE[count % len(PALETTE)]
    else:
        color = body.color
    try:
        cur = conn.execute(
            "INSERT INTO categories (name, color, sort_order) VALUES (?, ?, ?)",
            (body.name.strip(), color, body.sort_order),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, name, color, sort_order FROM categories WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        conn.close()
        return dict(row)
    except Exception as e:
        conn.close()
        if "UNIQUE" in str(e):
            raise HTTPException(400, f"Category '{body.name}' already exists.")
        raise


@router.put("/{cat_id}")
def update_category(cat_id: int, body: CategoryUpdate):
    conn = get_db()
    row = conn.execute("SELECT * FROM categories WHERE id = ?", (cat_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Category not found.")
    name = body.name.strip() if body.name is not None else row["name"]
    color = body.color if body.color is not None else row["color"]
    sort_order = body.sort_order if body.sort_order is not None else row["sort_order"]
    try:
        conn.execute(
            "UPDATE categories SET name=?, color=?, sort_order=? WHERE id=?",
            (name, color, sort_order, cat_id),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT id, name, color, sort_order FROM categories WHERE id=?", (cat_id,)
        ).fetchone()
        conn.close()
        return dict(updated)
    except Exception as e:
        conn.close()
        if "UNIQUE" in str(e):
            raise HTTPException(400, f"Category '{name}' already exists.")
        raise


@router.delete("/{cat_id}", status_code=204)
def delete_category(cat_id: int):
    conn = get_db()
    row = conn.execute("SELECT id FROM categories WHERE id=?", (cat_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Category not found.")
    conn.execute("UPDATE prompts SET category_id=NULL WHERE category_id=?", (cat_id,))
    conn.execute("DELETE FROM categories WHERE id=?", (cat_id,))
    conn.commit()
    conn.close()
