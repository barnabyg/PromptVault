import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_DIR = PROJECT_ROOT / "promptvault"
sys.path.insert(0, str(APP_DIR))

import database


class DatabaseMigrationTest(unittest.TestCase):
    def initialise_at(self, data_directory: Path):
        database_path = data_directory / "promptvault.db"
        images_directory = data_directory / "images"
        with (
            patch.object(database, "DB_PATH", database_path),
            patch.object(database, "IMAGES_DIR", images_directory),
        ):
            database.init_db()
        return database_path

    def test_preserves_legacy_single_category_assignment(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            data_directory = Path(temporary_directory) / "data"
            data_directory.mkdir()
            database_path = data_directory / "promptvault.db"
            with closing(sqlite3.connect(database_path)) as connection:
                connection.executescript("""
                    CREATE TABLE categories (
                        id INTEGER PRIMARY KEY,
                        name TEXT NOT NULL,
                        color TEXT NOT NULL DEFAULT '#6366f1',
                        sort_order INTEGER NOT NULL DEFAULT 0,
                        UNIQUE(name COLLATE NOCASE)
                    );
                    CREATE TABLE prompts (
                        id INTEGER PRIMARY KEY,
                        text TEXT NOT NULL,
                        category_id INTEGER REFERENCES categories(id),
                        image_path TEXT,
                        created_at DATETIME NOT NULL DEFAULT (datetime('now')),
                        updated_at DATETIME NOT NULL DEFAULT (datetime('now'))
                    );
                    INSERT INTO categories (id, name) VALUES (7, 'Legacy');
                    INSERT INTO prompts (id, text, category_id)
                    VALUES (11, 'kept', 7);
                """)
                connection.commit()

            self.initialise_at(data_directory)

            with closing(sqlite3.connect(database_path)) as connection:
                assignments = connection.execute(
                    "SELECT category_id FROM prompt_categories WHERE prompt_id=11"
                ).fetchall()
                legacy_category_id = connection.execute(
                    "SELECT category_id FROM prompts WHERE id=11"
                ).fetchone()[0]
                junction_exists = connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='prompt_categories'"
                ).fetchone()

            self.assertEqual(assignments, [(7,)])
            self.assertIsNone(legacy_category_id)
            self.assertIsNotNone(junction_exists)

    def test_removed_assignment_is_not_restored_on_next_start(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            data_directory = Path(temporary_directory) / "data"
            database_path = data_directory / "promptvault.db"
            data_directory.mkdir()
            with closing(sqlite3.connect(database_path)) as connection:
                connection.executescript("""
                    CREATE TABLE categories (
                        id INTEGER PRIMARY KEY,
                        name TEXT NOT NULL UNIQUE,
                        color TEXT NOT NULL DEFAULT '#6366f1',
                        sort_order INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE TABLE prompts (
                        id INTEGER PRIMARY KEY,
                        text TEXT NOT NULL,
                        category_id INTEGER REFERENCES categories(id),
                        image_path TEXT,
                        created_at DATETIME NOT NULL DEFAULT (datetime('now')),
                        updated_at DATETIME NOT NULL DEFAULT (datetime('now'))
                    );
                    INSERT INTO categories (id, name) VALUES (1, 'Legacy');
                    INSERT INTO prompts (id, text, category_id)
                    VALUES (1, 'prompt', 1);
                """)
                connection.commit()

            self.initialise_at(data_directory)
            with closing(sqlite3.connect(database_path)) as connection:
                connection.execute(
                    "DELETE FROM prompt_categories WHERE prompt_id=1"
                )
                connection.commit()

            self.initialise_at(data_directory)
            with closing(sqlite3.connect(database_path)) as connection:
                assignment_count = connection.execute(
                    "SELECT COUNT(*) FROM prompt_categories WHERE prompt_id=1"
                ).fetchone()[0]

            self.assertEqual(assignment_count, 0)

    def test_preserves_multiple_category_assignments(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            data_directory = Path(temporary_directory) / "data"
            data_directory.mkdir()
            database_path = data_directory / "promptvault.db"
            with closing(sqlite3.connect(database_path)) as connection:
                connection.executescript("""
                    CREATE TABLE categories (
                        id INTEGER PRIMARY KEY,
                        name TEXT NOT NULL,
                        color TEXT NOT NULL DEFAULT '#6366f1',
                        sort_order INTEGER NOT NULL DEFAULT 0,
                        UNIQUE(name COLLATE NOCASE)
                    );
                    CREATE TABLE prompts (
                        id INTEGER PRIMARY KEY,
                        text TEXT NOT NULL,
                        image_path TEXT,
                        created_at DATETIME NOT NULL DEFAULT (datetime('now')),
                        updated_at DATETIME NOT NULL DEFAULT (datetime('now'))
                    );
                    CREATE TABLE prompt_categories (
                        prompt_id INTEGER NOT NULL REFERENCES prompts(id),
                        category_id INTEGER NOT NULL REFERENCES categories(id),
                        PRIMARY KEY (prompt_id, category_id)
                    );
                    INSERT INTO categories (id, name, sort_order)
                    VALUES (1, 'Later', 20), (2, 'First', 10);
                    INSERT INTO prompts (id, text) VALUES (5, 'migrate me');
                    INSERT INTO prompt_categories (prompt_id, category_id)
                    VALUES (5, 1), (5, 2);
                """)
                connection.commit()

            self.initialise_at(data_directory)

            with closing(sqlite3.connect(database_path)) as connection:
                category_ids = connection.execute(
                    """SELECT category_id FROM prompt_categories
                       WHERE prompt_id=5 ORDER BY category_id"""
                ).fetchall()
                junction_exists = connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='prompt_categories'"
                ).fetchone()

            self.assertEqual(category_ids, [(1,), (2,)])
            self.assertIsNotNone(junction_exists)

    def test_connection_context_rolls_back_failed_work(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            data_directory = Path(temporary_directory) / "data"
            database_path = self.initialise_at(data_directory)

            with (
                patch.object(database, "DB_PATH", database_path),
                self.assertRaises(RuntimeError),
            ):
                with database.get_db() as connection:
                    connection.execute(
                        "INSERT INTO categories (name) VALUES ('rollback')"
                    )
                    raise RuntimeError("force rollback")

            with closing(sqlite3.connect(database_path)) as connection:
                count = connection.execute(
                    "SELECT COUNT(*) FROM categories WHERE name='rollback'"
                ).fetchone()[0]
            self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
