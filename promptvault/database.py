import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "promptvault.db"
IMAGES_DIR = Path(__file__).parent / "data" / "images"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    conn = get_db()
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

        CREATE TABLE IF NOT EXISTS prompt_categories (
            prompt_id   INTEGER NOT NULL REFERENCES prompts(id) ON DELETE CASCADE,
            category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
            PRIMARY KEY (prompt_id, category_id)
        );

        CREATE INDEX IF NOT EXISTS idx_pc_prompt   ON prompt_categories(prompt_id);
        CREATE INDEX IF NOT EXISTS idx_pc_category ON prompt_categories(category_id);
        CREATE INDEX IF NOT EXISTS idx_prompts_created ON prompts(created_at DESC);
    """)
    conn.commit()
    conn.close()
