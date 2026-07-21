import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_DIR = PROJECT_ROOT / "promptvault"
sys.path.insert(0, str(APP_DIR))

import database
from routers import categories


class CategoryOrderTest(unittest.TestCase):
    def test_reorders_all_categories_in_one_transaction(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            data_directory = Path(temporary_directory) / "data"
            database_path = data_directory / "promptvault.db"
            with (
                patch.object(database, "DB_PATH", database_path),
                patch.object(database, "IMAGES_DIR", data_directory / "images"),
            ):
                database.init_db()
                with database.get_db() as connection:
                    connection.execute(
                        "INSERT INTO categories (id, name, sort_order) VALUES (1, 'A', 0)"
                    )
                    connection.execute(
                        "INSERT INTO categories (id, name, sort_order) VALUES (2, 'B', 1)"
                    )

                categories.reorder_categories(
                    categories.CategoryOrder(category_ids=[2, 1])
                )

                with database.get_db() as connection:
                    ordered_ids = [
                        row["id"]
                        for row in connection.execute(
                            "SELECT id FROM categories ORDER BY sort_order"
                        )
                    ]

            self.assertEqual(ordered_ids, [2, 1])

    def test_deleting_category_uncategorises_its_prompts(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            data_directory = Path(temporary_directory) / "data"
            database_path = data_directory / "promptvault.db"
            with (
                patch.object(database, "DB_PATH", database_path),
                patch.object(database, "IMAGES_DIR", data_directory / "images"),
            ):
                database.init_db()
                with database.get_db() as connection:
                    connection.execute(
                        "INSERT INTO categories (id, name) VALUES (3, 'Delete me')"
                    )
                    connection.execute(
                        "INSERT INTO prompts (id, text) VALUES (4, 'keep me')"
                    )
                    connection.execute(
                        "INSERT INTO prompt_categories (prompt_id, category_id) VALUES (4, 3)"
                    )

                categories.delete_category(3)

                with database.get_db() as connection:
                    prompt_exists = connection.execute(
                        "SELECT 1 FROM prompts WHERE id=4"
                    ).fetchone()
                    assignment_count = connection.execute(
                        "SELECT COUNT(*) FROM prompt_categories WHERE prompt_id=4"
                    ).fetchone()[0]

            self.assertIsNotNone(prompt_exists)
            self.assertEqual(assignment_count, 0)

    def test_counts_do_not_double_count_a_prompt_in_all_total(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            data_directory = Path(temporary_directory) / "data"
            database_path = data_directory / "promptvault.db"
            with (
                patch.object(database, "DB_PATH", database_path),
                patch.object(database, "IMAGES_DIR", data_directory / "images"),
            ):
                database.init_db()
                with database.get_db() as connection:
                    connection.execute(
                        "INSERT INTO categories (id, name) VALUES (1, 'A')"
                    )
                    connection.execute(
                        "INSERT INTO categories (id, name) VALUES (2, 'B')"
                    )
                    connection.execute(
                        "INSERT INTO prompts (id, text) VALUES (1, 'shared')"
                    )
                    connection.executemany(
                        """INSERT INTO prompt_categories (prompt_id, category_id)
                           VALUES (1, ?)""",
                        [(1,), (2,)],
                    )

                result = categories.list_categories()

            self.assertEqual(result["total_prompt_count"], 1)
            self.assertEqual(
                [category["prompt_count"] for category in result["categories"]],
                [1, 1],
            )


if __name__ == "__main__":
    unittest.main()
