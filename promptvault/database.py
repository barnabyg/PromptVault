import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "promptvault.db"
IMAGES_DIR = Path(__file__).parent / "data" / "images"


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _column_exists(conn, table_name: str, column_name: str) -> bool:
    return any(
        row["name"] == column_name
        for row in conn.execute(f"PRAGMA table_info({table_name})")
    )


def _migrate_to_multiple_categories(conn):
    """Create the junction table and preserve assignments from the old schema."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS prompt_categories (
            prompt_id   INTEGER NOT NULL
                        REFERENCES prompts(id) ON DELETE CASCADE,
            category_id INTEGER NOT NULL
                        REFERENCES categories(id) ON DELETE CASCADE,
            PRIMARY KEY (prompt_id, category_id)
        )
    """)

    # Upgraded databases can still have the short-lived single-category column.
    # Copy and clear the legacy value. Clearing is important: otherwise a category
    # deliberately removed through the junction table would reappear at restart.
    if _column_exists(conn, "prompts", "category_id"):
        conn.execute("""
            INSERT OR IGNORE INTO prompt_categories (prompt_id, category_id)
            SELECT id, category_id
            FROM prompts
            WHERE category_id IS NOT NULL
        """)
        conn.execute("UPDATE prompts SET category_id=NULL WHERE category_id IS NOT NULL")


def init_db():
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS categories (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                name       TEXT NOT NULL,
                color      TEXT NOT NULL DEFAULT '#6366f1',
                sort_order INTEGER NOT NULL DEFAULT 0,
                UNIQUE(name COLLATE NOCASE)
            );

            CREATE TABLE IF NOT EXISTS prompts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                text        TEXT NOT NULL,
                image_path  TEXT,
                created_at  DATETIME NOT NULL DEFAULT (datetime('now')),
                updated_at  DATETIME NOT NULL DEFAULT (datetime('now'))
            );
        """)
        _migrate_to_multiple_categories(conn)
        conn.executescript("""
            CREATE INDEX IF NOT EXISTS idx_prompt_categories_category
                ON prompt_categories(category_id, prompt_id);
            CREATE INDEX IF NOT EXISTS idx_prompt_categories_prompt
                ON prompt_categories(prompt_id, category_id);
            CREATE INDEX IF NOT EXISTS idx_prompts_created
                ON prompts(created_at DESC, id DESC);
        """)
