import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = PROJECT_ROOT / "promptvault" / "static"
INDEX_PATH = PROJECT_ROOT / "promptvault" / "templates" / "index.html"


class FrontendAssetTest(unittest.TestCase):
    def test_all_runtime_scripts_are_local(self):
        index = INDEX_PATH.read_text(encoding="utf-8")
        self.assertNotIn("https://", index)
        for relative_path in (
            "vendor/alpine-3.14.9.min.js",
            "api.js",
            "state.js",
            "categories.js",
            "prompts.js",
            "modal.js",
            "library.js",
            "app.js",
        ):
            self.assertTrue((STATIC_DIR / relative_path).is_file(), relative_path)

    def test_library_import_and_export_controls_are_available(self):
        index = INDEX_PATH.read_text(encoding="utf-8")

        self.assertIn('href="/api/library/export"', index)
        self.assertIn('@change="importLibrary($event)"', index)
        self.assertIn('src="/static/library.js"', index)


if __name__ == "__main__":
    unittest.main()
