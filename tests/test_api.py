import asyncio
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_DIR = PROJECT_ROOT / "promptvault"
EXPORT_FIXTURES = PROJECT_ROOT / "tests" / "fixtures" / "exports"
sys.path.insert(0, str(APP_DIR))

import database
import main
from routers import library as library_router


class ApiResponse:
    def __init__(self, status_code, body, headers=None):
        self.status_code = status_code
        self.body = body
        self.headers = headers or {}

    def json(self):
        return json.loads(self.body)


class AsgiClient:
    def __init__(self, app):
        self.app = app

    def request(
        self, method, path, *, params=None, data=None, json_body=None, files=None
    ):
        query_string = urlencode(params or {}, doseq=True).encode("ascii")
        headers = []
        if files is not None:
            boundary = "promptvault-test-boundary"
            chunks = []
            for name, value in (data or {}).items():
                values = value if isinstance(value, list) else [value]
                for item in values:
                    chunks.extend(
                        (
                            f"--{boundary}\r\n".encode("ascii"),
                            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(
                                "ascii"
                            ),
                            str(item).encode("utf-8"),
                            b"\r\n",
                        )
                    )
            for name, (filename, content, content_type) in files.items():
                chunks.extend(
                    (
                        f"--{boundary}\r\n".encode("ascii"),
                        (
                            f'Content-Disposition: form-data; name="{name}"; '
                            f'filename="{filename}"\r\n'
                        ).encode("ascii"),
                        f"Content-Type: {content_type}\r\n\r\n".encode("ascii"),
                        content,
                        b"\r\n",
                    )
                )
            chunks.append(f"--{boundary}--\r\n".encode("ascii"))
            body = b"".join(chunks)
            headers.append(
                (
                    b"content-type",
                    f"multipart/form-data; boundary={boundary}".encode("ascii"),
                )
            )
        elif json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            headers.append((b"content-type", b"application/json"))
        else:
            body = urlencode(data or {}, doseq=True).encode("utf-8")
            if data is not None:
                headers.append(
                    (b"content-type", b"application/x-www-form-urlencoded")
                )

        async def invoke():
            messages = []
            request_sent = False

            async def receive():
                nonlocal request_sent
                if not request_sent:
                    request_sent = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return {"type": "http.disconnect"}

            async def send(message):
                messages.append(message)

            await self.app(
                {
                    "type": "http",
                    "asgi": {"version": "3.0"},
                    "http_version": "1.1",
                    "method": method,
                    "scheme": "http",
                    "path": path,
                    "raw_path": path.encode("ascii"),
                    "query_string": query_string,
                    "headers": headers,
                    "client": ("testclient", 50000),
                    "server": ("testserver", 80),
                },
                receive,
                send,
            )
            response_start = next(
                message
                for message in messages
                if message["type"] == "http.response.start"
            )
            status = response_start["status"]
            response_headers = {
                key.decode("latin-1"): value.decode("latin-1")
                for key, value in response_start.get("headers", [])
            }
            response_body = b"".join(
                message.get("body", b"")
                for message in messages
                if message["type"] == "http.response.body"
            )
            return ApiResponse(status, response_body, response_headers)

        return asyncio.run(invoke())

    def get(self, path, *, params=None):
        return self.request("GET", path, params=params)

    def post(self, path, *, data=None, json_body=None, files=None):
        return self.request(
            "POST", path, data=data, json_body=json_body, files=files
        )

    def put(self, path, *, json_body=None, files=None):
        return self.request("PUT", path, json_body=json_body, files=files)

    def delete(self, path):
        return self.request("DELETE", path)


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        data_directory = Path(self.temporary_directory.name) / "data"
        self.database_path = data_directory / "promptvault.db"
        self.images_directory = data_directory / "images"
        self.path_patches = (
            patch.object(database, "DB_PATH", self.database_path),
            patch.object(database, "IMAGES_DIR", self.images_directory),
        )
        for path_patch in self.path_patches:
            path_patch.start()

        database.init_db()
        self.client = AsgiClient(main.app)

    def tearDown(self):
        for path_patch in reversed(self.path_patches):
            path_patch.stop()
        self.temporary_directory.cleanup()


class CategoryApiTest(ApiTestCase):
    def test_new_categories_are_inserted_alphabetically(self):
        for name in ("Bravo", "Alpha", "Charlie"):
            response = self.client.post("/api/categories", json_body={"name": name})
            self.assertEqual(response.status_code, 201)

        categories = self.client.get("/api/categories").json()["categories"]

        self.assertEqual(
            [category["name"] for category in categories],
            ["Alpha", "Bravo", "Charlie"],
        )

    def test_category_names_are_normalised_and_unique_ignoring_case(self):
        created = self.client.post(
            "/api/categories", json_body={"name": "  Landscapes  "}
        )
        duplicate = self.client.post(
            "/api/categories", json_body={"name": "LANDSCAPES"}
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(
            created.json(),
            {
                "id": 1,
                "name": "Landscapes",
                "color": "#6366f1",
                "sort_order": 0,
            },
        )
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(
            duplicate.json()["detail"],
            "Category 'LANDSCAPES' already exists.",
        )

        blank = self.client.post(
            "/api/categories", json_body={"name": "   "}
        )
        self.assertEqual(blank.status_code, 400)
        self.assertEqual(blank.json()["detail"], "Category name is required.")

    def test_category_update_is_atomic_and_reports_missing_categories(self):
        first = self.client.post(
            "/api/categories", json_body={"name": "First"}
        ).json()
        second = self.client.post(
            "/api/categories", json_body={"name": "Second"}
        ).json()

        updated = self.client.put(
            f"/api/categories/{first['id']}",
            json_body={"name": "  Renamed  ", "color": "#123456"},
        )
        duplicate = self.client.put(
            f"/api/categories/{second['id']}",
            json_body={"name": "RENAMED", "color": "#ffffff"},
        )
        missing = self.client.put(
            "/api/categories/9999", json_body={"name": "Missing"}
        )
        categories = self.client.get("/api/categories").json()["categories"]

        self.assertEqual(updated.status_code, 200)
        self.assertEqual(
            updated.json(),
            {
                "id": first["id"],
                "name": "Renamed",
                "color": "#123456",
                "sort_order": first["sort_order"],
            },
        )
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(
            [(category["name"], category["color"]) for category in categories],
            [("Renamed", "#123456"), ("Second", second["color"])],
        )

    def test_invalid_reorder_is_rejected_without_changing_categories(self):
        first = self.client.post(
            "/api/categories", json_body={"name": "First"}
        ).json()
        second = self.client.post(
            "/api/categories", json_body={"name": "Second"}
        ).json()

        duplicate = self.client.put(
            "/api/categories/order",
            json_body={"category_ids": [first["id"], first["id"]]},
        )
        incomplete = self.client.put(
            "/api/categories/order",
            json_body={"category_ids": [second["id"]]},
        )
        categories = self.client.get("/api/categories").json()["categories"]

        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(
            duplicate.json()["detail"],
            "Category order contains duplicate IDs.",
        )
        self.assertEqual(incomplete.status_code, 400)
        self.assertEqual(
            incomplete.json()["detail"],
            "Category order must include every category.",
        )
        self.assertEqual(
            [category["id"] for category in categories],
            [first["id"], second["id"]],
        )


class ApplicationApiTest(ApiTestCase):
    def test_index_disables_caching_and_versions_all_runtime_assets_together(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        html = response.body.decode()
        self.assertNotIn("{{ asset_version }}", html)
        versions = re.findall(r"/static/[^\"?]+\?v=([^\"]+)", html)
        self.assertEqual(len(versions), 9)
        self.assertEqual(len(set(versions)), 1)

    def test_image_constraints_are_exposed_to_the_browser(self):
        response = self.client.get("/api/config")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "accepted_image_types": [
                    "image/jpeg",
                    "image/png",
                    "image/webp",
                ],
                "max_image_bytes": 20_971_520,
            },
        )


class LibraryApiTest(ApiTestCase):
    def test_import_remains_compatible_with_published_v1_export(self):
        fixture = (EXPORT_FIXTURES / "v1-library.zip").read_bytes()
        self.assertEqual(
            hashlib.sha256(fixture).hexdigest(),
            "beef7a807b41134b1512a8b9e97660a12af187c2dee79aa595db73dd221b0ba0",
        )

        imported = self.client.post(
            "/api/library/import",
            files={
                "library": (
                    "v1-library.zip",
                    fixture,
                    "application/zip",
                )
            },
        )

        self.assertEqual(imported.status_code, 200, imported.body.decode())
        self.assertEqual(
            imported.json(),
            {
                "categories": {"imported": 2, "matched": 0},
                "prompts": {"imported": 2, "matched": 0},
                "images": {"imported": 1, "skipped": 0},
                "assignments": {"imported": 3, "matched": 0},
            },
        )

        categories = self.client.get("/api/categories").json()["categories"]
        self.assertEqual(
            [
                (category["name"], category["color"], category["sort_order"])
                for category in categories
            ],
            [
                ("Legacy Art", "#123456", 2),
                ("Reference", "#abcdef", 5),
            ],
        )

        prompts = {
            prompt["text"]: prompt
            for prompt in self.client.get("/api/prompts").json()["prompts"]
        }
        self.assertEqual(
            set(prompts),
            {
                "A v1 prompt with an image",
                "A v1 prompt without an image",
            },
        )
        self.assertEqual(
            {
                category["name"]
                for category in prompts["A v1 prompt with an image"]["categories"]
            },
            {"Legacy Art", "Reference"},
        )
        self.assertEqual(
            {
                category["name"]
                for category in prompts["A v1 prompt without an image"][
                    "categories"
                ]
            },
            {"Reference"},
        )

        image_url = prompts["A v1 prompt with an image"]["image_url"]
        self.assertIsNotNone(image_url)

        reexported = self.client.get("/api/library/export")
        self.assertEqual(reexported.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(reexported.body)) as archive:
            manifest = json.loads(archive.read("library.json"))
            image_member = next(
                prompt["image"]
                for prompt in manifest["prompts"]
                if prompt["text"] == "A v1 prompt with an image"
            )
            self.assertEqual(
                archive.read(image_member),
                b"published v1 image bytes\n",
            )

    def test_export_stats_report_prompt_and_category_totals(self):
        first_category = self.client.post(
            "/api/categories", json_body={"name": "First"}
        ).json()
        self.client.post("/api/categories", json_body={"name": "Second"})
        self.client.post(
            "/api/prompts",
            data={"text": "One prompt", "category_ids": [first_category["id"]]},
        )

        stats = self.client.get("/api/library/export/stats")

        self.assertEqual(stats.status_code, 200)
        self.assertEqual(stats.json(), {"prompt_count": 1, "category_count": 2})

    def test_export_can_restore_complete_library_into_empty_vault(self):
        landscapes = self.client.post(
            "/api/categories",
            json_body={
                "name": "Landscapes",
                "color": "#123456",
                "sort_order": 4,
            },
        ).json()
        favourites = self.client.post(
            "/api/categories",
            json_body={"name": "Favourites", "sort_order": 2},
        ).json()
        created = self.client.post(
            "/api/prompts",
            data={
                "text": "A mountain at dawn",
                "category_ids": [landscapes["id"], favourites["id"]],
            },
            files={"image": ("mountain.png", b"image bytes", "image/png")},
        ).json()

        exported = self.client.get("/api/library/export")

        self.assertEqual(exported.status_code, 200)
        self.assertEqual(exported.headers["content-type"], "application/zip")
        self.assertEqual(exported.headers["x-promptvault-prompt-count"], "1")
        self.assertEqual(exported.headers["x-promptvault-category-count"], "2")
        with zipfile.ZipFile(io.BytesIO(exported.body)) as archive:
            manifest = json.loads(archive.read("library.json"))
            self.assertEqual(manifest["format"], "promptvault-library")
            self.assertEqual(manifest["version"], 1)
            self.assertEqual(
                archive.read(manifest["prompts"][0]["image"]),
                b"image bytes",
            )

        with database.get_db() as conn:
            conn.execute("DELETE FROM prompts")
            conn.execute("DELETE FROM categories")
        (self.images_directory / created["image_path"]).unlink()

        imported = self.client.post(
            "/api/library/import",
            files={
                "library": (
                    "promptvault-export.zip",
                    exported.body,
                    "application/zip",
                )
            },
        )

        self.assertEqual(imported.status_code, 200)
        self.assertEqual(
            imported.json(),
            {
                "categories": {"imported": 2, "matched": 0},
                "prompts": {"imported": 1, "matched": 0},
                "images": {"imported": 1, "skipped": 0},
                "assignments": {"imported": 2, "matched": 0},
            },
        )
        restored_categories = self.client.get("/api/categories").json()[
            "categories"
        ]
        restored_prompt = self.client.get("/api/prompts").json()["prompts"][0]
        self.assertEqual(
            [
                (category["name"], category["color"], category["sort_order"])
                for category in restored_categories
            ],
            [
                ("Favourites", favourites["color"], 2),
                ("Landscapes", "#123456", 4),
            ],
        )
        self.assertEqual(restored_prompt["text"], "A mountain at dawn")
        self.assertEqual(
            {category["name"] for category in restored_prompt["categories"]},
            {"Landscapes", "Favourites"},
        )
        self.assertEqual(
            (self.images_directory / restored_prompt["image_path"]).read_bytes(),
            b"image bytes",
        )

    def test_import_rejects_malformed_file_without_changing_library(self):
        category = self.client.post(
            "/api/categories", json_body={"name": "Keep me"}
        ).json()
        prompt = self.client.post(
            "/api/prompts",
            data={"text": "Keep this prompt", "category_ids": [category["id"]]},
        ).json()

        rejected = self.client.post(
            "/api/library/import",
            files={
                "library": (
                    "broken.zip",
                    b"this is not a zip archive",
                    "application/zip",
                )
            },
        )

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(
            rejected.json()["detail"],
            "Import file must be a valid PromptVault export.",
        )
        categories = self.client.get("/api/categories").json()["categories"]
        prompts = self.client.get("/api/prompts").json()["prompts"]
        self.assertEqual([item["id"] for item in categories], [category["id"]])
        self.assertEqual([item["id"] for item in prompts], [prompt["id"]])

    def test_import_rejects_archives_over_the_configured_size_limit(self):
        exported = self.client.get("/api/library/export").body

        with patch.object(
            library_router, "MAX_ARCHIVE_BYTES", len(exported) - 1
        ):
            rejected = self.client.post(
                "/api/library/import",
                files={
                    "library": (
                        "too-large.zip",
                        exported,
                        "application/zip",
                    )
                },
            )

        self.assertEqual(rejected.status_code, 413)
        self.assertEqual(rejected.json()["detail"], "Import file is too large.")

    def test_import_is_idempotent_and_merges_without_overwriting_matches(self):
        source_category = self.client.post(
            "/api/categories",
            json_body={"name": "Landscapes", "color": "#111111"},
        ).json()
        source_prompt = self.client.post(
            "/api/prompts",
            data={
                "text": "Same prompt",
                "category_ids": [source_category["id"]],
            },
            files={"image": ("source.png", b"source image", "image/png")},
        ).json()
        exported = self.client.get("/api/library/export").body

        with database.get_db() as conn:
            conn.execute("DELETE FROM prompts")
            conn.execute("DELETE FROM categories")
        (self.images_directory / source_prompt["image_path"]).unlink()

        target_category = self.client.post(
            "/api/categories",
            json_body={"name": "landscapes", "color": "#abcdef"},
        ).json()
        target_prompt = self.client.post(
            "/api/prompts",
            data={"text": "Same prompt"},
            files={"image": ("target.webp", b"target image", "image/webp")},
        ).json()

        results = []
        for _ in range(2):
            response = self.client.post(
                "/api/library/import",
                files={
                    "library": (
                        "promptvault-export.zip",
                        exported,
                        "application/zip",
                    )
                },
            )
            self.assertEqual(response.status_code, 200)
            results.append(response.json())

        first_result = {
            "categories": {"imported": 0, "matched": 1},
            "prompts": {"imported": 0, "matched": 1},
            "images": {"imported": 0, "skipped": 1},
            "assignments": {"imported": 1, "matched": 0},
        }
        second_result = {
            "categories": {"imported": 0, "matched": 1},
            "prompts": {"imported": 0, "matched": 1},
            "images": {"imported": 0, "skipped": 1},
            "assignments": {"imported": 0, "matched": 1},
        }
        self.assertEqual(results, [first_result, second_result])

        categories = self.client.get("/api/categories").json()["categories"]
        prompts = self.client.get("/api/prompts").json()["prompts"]
        self.assertEqual(len(categories), 1)
        self.assertEqual(categories[0]["id"], target_category["id"])
        self.assertEqual(categories[0]["color"], "#abcdef")
        self.assertEqual(len(prompts), 1)
        self.assertEqual(prompts[0]["id"], target_prompt["id"])
        self.assertEqual(
            [category["id"] for category in prompts[0]["categories"]],
            [target_category["id"]],
        )
        self.assertEqual(
            (self.images_directory / prompts[0]["image_path"]).read_bytes(),
            b"target image",
        )

    def test_import_matches_category_names_with_unicode_case_folding(self):
        source_category = self.client.post(
            "/api/categories", json_body={"name": "CAFÉ"}
        ).json()
        exported = self.client.get("/api/library/export").body
        self.client.delete(f"/api/categories/{source_category['id']}")
        target_category = self.client.post(
            "/api/categories", json_body={"name": "café", "color": "#abcdef"}
        ).json()

        imported = self.client.post(
            "/api/library/import",
            files={
                "library": (
                    "promptvault-export.zip",
                    exported,
                    "application/zip",
                )
            },
        )

        self.assertEqual(imported.status_code, 200)
        self.assertEqual(
            imported.json()["categories"], {"imported": 0, "matched": 1}
        )
        categories = self.client.get("/api/categories").json()["categories"]
        self.assertEqual(len(categories), 1)
        self.assertEqual(categories[0]["id"], target_category["id"])
        self.assertEqual(categories[0]["name"], "café")
        self.assertEqual(categories[0]["color"], "#abcdef")

    def test_import_merges_unicode_equivalent_categories_from_one_export(self):
        first_category = self.client.post(
            "/api/categories", json_body={"name": "Straße"}
        ).json()
        second_category = self.client.post(
            "/api/categories", json_body={"name": "STRASSE"}
        ).json()
        self.client.post(
            "/api/prompts",
            data={
                "text": "Assigned to equivalent categories",
                "category_ids": [first_category["id"], second_category["id"]],
            },
        )
        exported = self.client.get("/api/library/export").body
        with database.get_db() as conn:
            conn.execute("DELETE FROM prompts")
            conn.execute("DELETE FROM categories")

        imported = self.client.post(
            "/api/library/import",
            files={
                "library": (
                    "promptvault-export.zip",
                    exported,
                    "application/zip",
                )
            },
        )

        self.assertEqual(imported.status_code, 200)
        self.assertEqual(
            imported.json()["categories"], {"imported": 1, "matched": 1}
        )
        self.assertEqual(
            imported.json()["assignments"], {"imported": 1, "matched": 1}
        )
        categories = self.client.get("/api/categories").json()["categories"]
        prompt = self.client.get("/api/prompts").json()["prompts"][0]
        self.assertEqual([category["name"] for category in categories], ["Straße"])
        self.assertEqual(
            [category["id"] for category in prompt["categories"]],
            [categories[0]["id"]],
        )

    def test_import_rejects_an_unsupported_manifest_before_writing_data(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr(
                "library.json",
                json.dumps(
                    {
                        "format": "some-other-library",
                        "version": 99,
                        "categories": [
                            {
                                "id": 1,
                                "name": "Must not be imported",
                                "color": "#123456",
                                "sort_order": 0,
                            }
                        ],
                        "prompts": [],
                    }
                ),
            )

        rejected = self.client.post(
            "/api/library/import",
            files={
                "library": (
                    "unsupported.zip",
                    output.getvalue(),
                    "application/zip",
                )
            },
        )

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(
            rejected.json()["detail"],
            "Unsupported PromptVault export format or version.",
        )
        self.assertEqual(
            self.client.get("/api/categories").json()["categories"], []
        )

    def test_import_validates_manifest_relationships_before_writing_data(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr(
                "library.json",
                json.dumps(
                    {
                        "format": "promptvault-library",
                        "version": 1,
                        "exported_at": "2026-07-21T12:00:00+00:00",
                        "categories": [
                            {
                                "id": 10,
                                "name": "Would otherwise be inserted",
                                "color": "#123456",
                                "sort_order": 0,
                            }
                        ],
                        "prompts": [
                            {
                                "id": 20,
                                "text": "References a missing category",
                                "image": None,
                                "created_at": "2026-07-21 12:00:00",
                                "updated_at": "2026-07-21 12:00:00",
                                "category_ids": [999],
                            }
                        ],
                    }
                ),
            )

        rejected = self.client.post(
            "/api/library/import",
            files={
                "library": (
                    "invalid-manifest.zip",
                    output.getvalue(),
                    "application/zip",
                )
            },
        )

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(
            rejected.json()["detail"],
            "Import file contains an invalid PromptVault manifest.",
        )
        self.assertEqual(
            self.client.get("/api/categories").json()["categories"], []
        )

    def test_import_rejects_corrupt_image_members_before_writing_data(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.writestr(
                "library.json",
                json.dumps(
                    {
                        "format": "promptvault-library",
                        "version": 1,
                        "exported_at": "2026-07-21T12:00:00+00:00",
                        "categories": [
                            {
                                "id": 10,
                                "name": "Must not be imported",
                                "color": "#123456",
                                "sort_order": 0,
                            }
                        ],
                        "prompts": [
                            {
                                "id": 20,
                                "text": "Prompt with corrupt image",
                                "image": "images/prompt.png",
                                "created_at": "2026-07-21 12:00:00",
                                "updated_at": "2026-07-21 12:00:00",
                                "category_ids": [10],
                            }
                        ],
                    }
                ),
            )
            archive.writestr("images/prompt.png", b"image payload")
        corrupt_archive = output.getvalue().replace(
            b"image payload", b"IMAGE PAYLOAD", 1
        )

        rejected = self.client.post(
            "/api/library/import",
            files={
                "library": (
                    "corrupt-image.zip",
                    corrupt_archive,
                    "application/zip",
                )
            },
        )

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(
            rejected.json()["detail"],
            "Import file contains a corrupt archive member.",
        )
        self.assertEqual(
            self.client.get("/api/categories").json()["categories"], []
        )
        self.assertEqual(list(self.images_directory.iterdir()), [])


class PromptApiTest(ApiTestCase):
    def test_oversized_replacement_preserves_the_existing_image(self):
        created = self.client.post(
            "/api/prompts",
            data={"text": "keep image"},
            files={"image": ("original.jpg", b"original", "image/jpeg")},
        ).json()
        original_path = self.images_directory / created["image_path"]

        rejected = self.client.put(
            f"/api/prompts/{created['id']}/image",
            files={
                "image": (
                    "too-large.png",
                    b"x" * 20_971_521,
                    "image/png",
                )
            },
        )
        persisted = self.client.get(f"/api/prompts/{created['id']}").json()

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(rejected.json()["detail"], "Image exceeds 20 MB limit.")
        self.assertEqual(persisted["image_path"], created["image_path"])
        self.assertEqual(original_path.read_bytes(), b"original")
        self.assertEqual(list(self.images_directory.iterdir()), [original_path])

    def test_image_can_be_created_replaced_and_deleted_with_its_prompt(self):
        created_response = self.client.post(
            "/api/prompts",
            data={"text": "with image"},
            files={"image": ("first.png", b"first image", "image/png")},
        )
        created = created_response.json()
        original_path = self.images_directory / created["image_path"]

        self.assertEqual(created_response.status_code, 201)
        self.assertEqual(original_path.read_bytes(), b"first image")
        self.assertTrue(created["image_path"].endswith(".png"))

        replaced_response = self.client.put(
            f"/api/prompts/{created['id']}/image",
            files={"image": ("second.webp", b"second image", "image/webp")},
        )
        replaced = replaced_response.json()
        replacement_path = self.images_directory / replaced["image_path"]

        self.assertEqual(replaced_response.status_code, 200)
        self.assertFalse(original_path.exists())
        self.assertEqual(replacement_path.read_bytes(), b"second image")
        self.assertTrue(replaced["image_path"].endswith(".webp"))

        deleted = self.client.delete(f"/api/prompts/{created['id']}")

        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(replacement_path.exists())
        self.assertEqual(
            self.client.get(f"/api/prompts/{created['id']}").status_code,
            404,
        )

    def test_invalid_category_update_preserves_existing_assignments(self):
        category_id = self.client.post(
            "/api/categories", json_body={"name": "Keep"}
        ).json()["id"]
        prompt = self.client.post(
            "/api/prompts",
            data={"text": "unchanged", "category_ids": [category_id]},
        ).json()

        rejected = self.client.put(
            f"/api/prompts/{prompt['id']}",
            json_body={"text": "changed", "category_ids": [9999]},
        )
        persisted = self.client.get(f"/api/prompts/{prompt['id']}").json()

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(rejected.json()["detail"], "Category does not exist.")
        self.assertEqual(persisted["text"], "unchanged")
        self.assertEqual(
            [category["id"] for category in persisted["categories"]],
            [category_id],
        )

    def test_list_combines_category_search_sort_and_pagination(self):
        category_id = self.client.post(
            "/api/categories", json_body={"name": "Selected"}
        ).json()["id"]
        for text, category_ids in (
            ("beta MATCH", [category_id]),
            ("Alpha match", [category_id]),
            ("match but uncategorised", []),
        ):
            response = self.client.post(
                "/api/prompts",
                data={"text": text, "category_ids": category_ids},
            )
            self.assertEqual(response.status_code, 201)

        first_page = self.client.get(
            "/api/prompts",
            params={
                "category_id": category_id,
                "search": "match",
                "sort": "alpha",
                "page": 1,
                "per_page": 1,
            },
        ).json()
        second_page = self.client.get(
            "/api/prompts",
            params={
                "category_id": category_id,
                "search": "MATCH",
                "sort": "alpha",
                "page": 2,
                "per_page": 1,
            },
        ).json()
        uncategorised = self.client.get(
            "/api/prompts", params={"uncategorised": "true"}
        ).json()

        self.assertEqual(first_page["total"], 2)
        self.assertEqual(first_page["page"], 1)
        self.assertEqual(first_page["per_page"], 1)
        self.assertEqual(
            [prompt["text"] for prompt in first_page["prompts"]],
            ["Alpha match"],
        )
        self.assertEqual(
            [prompt["text"] for prompt in second_page["prompts"]],
            ["beta MATCH"],
        )
        self.assertEqual(
            [prompt["text"] for prompt in uncategorised["prompts"]],
            ["match but uncategorised"],
        )

    def test_search_treats_sql_wildcards_as_literal_characters(self):
        for text in ("plain prompt", "100% faithful", "under_score"):
            response = self.client.post("/api/prompts", data={"text": text})
            self.assertEqual(response.status_code, 201)

        percent_results = self.client.get(
            "/api/prompts", params={"search": "%"}
        ).json()
        underscore_results = self.client.get(
            "/api/prompts", params={"search": "_"}
        ).json()

        self.assertEqual(
            [prompt["text"] for prompt in percent_results["prompts"]],
            ["100% faithful"],
        )
        self.assertEqual(
            [prompt["text"] for prompt in underscore_results["prompts"]],
            ["under_score"],
        )


if __name__ == "__main__":
    unittest.main()
