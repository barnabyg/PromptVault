import asyncio
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers


PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_DIR = PROJECT_ROOT / "promptvault"
sys.path.insert(0, str(APP_DIR))

import database
from routers import prompts


class PromptMutationTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.data_directory = Path(self.temporary_directory.name) / "data"
        self.database_path = self.data_directory / "promptvault.db"
        self.images_directory = self.data_directory / "images"
        self.path_patches = (
            patch.object(database, "DB_PATH", self.database_path),
            patch.object(database, "IMAGES_DIR", self.images_directory),
        )
        for path_patch in self.path_patches:
            path_patch.start()
            self.addCleanup(path_patch.stop)
        database.init_db()

        with database.get_db() as connection:
            connection.execute(
                "INSERT INTO prompts (id, text, image_path) VALUES (1, 'original', 'old.png')"
            )
        (self.images_directory / "old.png").write_bytes(b"old image")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_blank_update_is_rejected_without_changing_prompt(self):
        with self.assertRaises(HTTPException) as raised:
            prompts.update_prompt(1, prompts.PromptUpdate(text="   "))

        self.assertEqual(raised.exception.status_code, 400)
        with closing(sqlite3.connect(self.database_path)) as connection:
            text = connection.execute(
                "SELECT text FROM prompts WHERE id=1"
            ).fetchone()[0]
        self.assertEqual(text, "original")

    def test_invalid_replacement_preserves_existing_image(self):
        upload = UploadFile(
            BytesIO(b"not an image"),
            filename="bad.txt",
            headers=Headers({"content-type": "text/plain"}),
        )

        with self.assertRaises(HTTPException) as raised:
            asyncio.run(prompts.update_image(1, upload))

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual((self.images_directory / "old.png").read_bytes(), b"old image")
        with closing(sqlite3.connect(self.database_path)) as connection:
            image_path = connection.execute(
                "SELECT image_path FROM prompts WHERE id=1"
            ).fetchone()[0]
        self.assertEqual(image_path, "old.png")

    def test_category_ids_assigns_multiple_categories(self):
        with database.get_db() as connection:
            connection.execute(
                "INSERT INTO categories (id, name) VALUES (7, 'First')"
            )
            connection.execute(
                "INSERT INTO categories (id, name) VALUES (8, 'Second')"
            )

        prompt = asyncio.run(
            prompts.create_prompt(
                text="legacy request",
                category_id=None,
                category_ids=[7, 8],
                image=None,
            )
        )

        self.assertEqual([category["id"] for category in prompt["categories"]], [7, 8])
        self.assertEqual(prompt["category_id"], 7)

    def test_category_ids_updates_multiple_categories(self):
        with database.get_db() as connection:
            connection.execute(
                "INSERT INTO categories (id, name) VALUES (8, 'First edit')"
            )
            connection.execute(
                "INSERT INTO categories (id, name) VALUES (9, 'Second edit')"
            )

        prompt = prompts.update_prompt(
            1,
            prompts.PromptUpdate(category_ids=[8, 9]),
        )

        self.assertEqual([category["id"] for category in prompt["categories"]], [8, 9])
        self.assertEqual(prompt["category_id"], 8)

    def test_prompt_response_includes_category_label_for_both_ui_versions(self):
        with database.get_db() as connection:
            connection.execute(
                """INSERT INTO categories (id, name, color, sort_order)
                   VALUES (9, 'Visible', '#123456', 0)"""
            )
            connection.execute(
                """INSERT INTO categories (id, name, color, sort_order)
                   VALUES (10, 'Also visible', '#654321', 1)"""
            )
            connection.execute(
                "INSERT INTO prompt_categories (prompt_id, category_id) VALUES (1, 9)"
            )
            connection.execute(
                "INSERT INTO prompt_categories (prompt_id, category_id) VALUES (1, 10)"
            )

        prompt = prompts.get_prompt(1)

        self.assertEqual(prompt["category"]["name"], "Visible")
        self.assertEqual(
            [category["name"] for category in prompt["categories"]],
            ["Visible", "Also visible"],
        )
        self.assertEqual(prompt["category"], prompt["categories"][0])

    def test_singular_category_id_remains_supported(self):
        with database.get_db() as connection:
            connection.execute(
                "INSERT INTO categories (id, name) VALUES (12, 'Compatible')"
            )

        prompt = prompts.update_prompt(1, prompts.PromptUpdate(category_id=12))

        self.assertEqual([category["id"] for category in prompt["categories"]], [12])

    def test_prompt_can_be_found_through_either_assigned_category(self):
        with database.get_db() as connection:
            connection.execute(
                "INSERT INTO categories (id, name) VALUES (13, 'First filter')"
            )
            connection.execute(
                "INSERT INTO categories (id, name) VALUES (14, 'Second filter')"
            )
            connection.executemany(
                "INSERT INTO prompt_categories (prompt_id, category_id) VALUES (1, ?)",
                [(13,), (14,)],
            )

        first = prompts.list_prompts(category_id=13, page=1, per_page=24)
        second = prompts.list_prompts(category_id=14, page=1, per_page=24)

        self.assertEqual([prompt["id"] for prompt in first["prompts"]], [1])
        self.assertEqual([prompt["id"] for prompt in second["prompts"]], [1])


if __name__ == "__main__":
    unittest.main()
