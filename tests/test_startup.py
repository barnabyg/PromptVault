import asyncio
import importlib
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


class StartupTest(unittest.TestCase):
    def test_startup_creates_data_directory_and_required_files(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            data_directory = Path(temporary_directory) / "data"
            database_path = data_directory / "promptvault.db"
            images_directory = data_directory / "images"

            with (
                patch.object(database, "DB_PATH", database_path),
                patch.object(database, "IMAGES_DIR", images_directory),
            ):
                imported_modules = (
                    "main",
                    "routers",
                    "routers.categories",
                    "routers.prompts",
                )
                previous_modules = {
                    name: sys.modules.pop(name)
                    for name in imported_modules
                    if name in sys.modules
                }

                try:
                    main = importlib.import_module("main")

                    self.assertFalse(data_directory.exists())

                    async def run_lifespan():
                        async with main.lifespan(main.app):
                            pass

                    asyncio.run(run_lifespan())

                    self.assertTrue(images_directory.is_dir())
                    self.assertTrue(database_path.is_file())

                    with closing(sqlite3.connect(database_path)) as connection:
                        tables = {
                            row[0]
                            for row in connection.execute(
                                "SELECT name FROM sqlite_master WHERE type = 'table'"
                            )
                        }

                    self.assertTrue(
                        {"categories", "prompts", "prompt_categories"} <= tables
                    )

                    with closing(sqlite3.connect(database_path)) as connection:
                        prompt_columns = {
                            row[1]
                            for row in connection.execute("PRAGMA table_info(prompts)")
                        }
                    self.assertNotIn("category_id", prompt_columns)
                finally:
                    for name in imported_modules:
                        sys.modules.pop(name, None)
                    sys.modules.update(previous_modules)


if __name__ == "__main__":
    unittest.main()
