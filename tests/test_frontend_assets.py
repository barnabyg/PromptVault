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

    def test_runtime_assets_share_one_cache_busting_version(self):
        index = INDEX_PATH.read_text(encoding="utf-8")

        self.assertIn(
            'href="/static/app.css?v={{ asset_version }}"',
            index,
        )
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
            self.assertIn(
                f'src="/static/{relative_path}?v={{{{ asset_version }}}}"',
                index,
            )

    def test_library_import_and_export_controls_are_available(self):
        index = INDEX_PATH.read_text(encoding="utf-8")

        self.assertIn(
            '<a class="btn btn-ghost" href="/api/library/export" download',
            index,
        )
        self.assertIn('@click="reportExportStats()"', index)
        self.assertNotIn('x-ref="libraryExport"', index)
        self.assertNotIn('@click="exportLibrary()"', index)
        self.assertIn('@change="importLibrary($event)"', index)
        self.assertIn(
            'src="/static/library.js?v={{ asset_version }}"',
            index,
        )
        self.assertIn("<span>Export</span>", index)
        self.assertIn("<span>Import</span>", index)
        self.assertNotIn("x-text=\"libraryExporting", index)
        self.assertNotIn("x-text=\"libraryImporting", index)


if __name__ == "__main__":
    unittest.main()
