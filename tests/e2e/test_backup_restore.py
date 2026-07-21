import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class BackupRestoreBrowserTest(unittest.TestCase):
    def test_user_can_export_delete_and_restore_the_complete_library(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_root = Path(temporary_directory)
            application_directory = temporary_root / "promptvault"
            shutil.copytree(
                PROJECT_ROOT / "promptvault",
                application_directory,
                ignore=shutil.ignore_patterns("data", "__pycache__", "*.pyc"),
            )

            port = available_port()
            base_url = f"http://127.0.0.1:{port}"
            log_path = temporary_root / "server.log"
            with log_path.open("w+", encoding="utf-8") as server_log:
                server = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "main:app",
                        "--app-dir",
                        str(application_directory),
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(port),
                        "--log-level",
                        "warning",
                    ],
                    cwd=temporary_root,
                    stdout=server_log,
                    stderr=subprocess.STDOUT,
                )
                try:
                    self.wait_for_server(base_url, server, server_log)
                    self.run_backup_restore_journey(base_url, temporary_root)
                finally:
                    server.terminate()
                    try:
                        server.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(timeout=5)

    def wait_for_server(self, base_url, server, server_log):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if server.poll() is not None:
                server_log.seek(0)
                self.fail(f"PromptVault exited during startup:\n{server_log.read()}")
            try:
                with urlopen(base_url, timeout=0.5) as response:
                    if response.status == 200:
                        return
            except OSError:
                time.sleep(0.1)
        self.fail("PromptVault did not start within 10 seconds.")

    def run_backup_restore_journey(self, base_url, temporary_root):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.goto(base_url)

                self.add_category(page, "Archive")
                self.add_category(page, "Reference")
                self.add_prompt(
                    page,
                    "First backup prompt",
                    "Archive",
                    image={
                        "name": "sample.png",
                        "mimeType": "image/png",
                        "buffer": b"browser test image bytes",
                    },
                )
                self.add_prompt(page, "Second backup prompt", "Reference")

                export_path = temporary_root / "promptvault-export.zip"
                with page.expect_download() as download_info:
                    page.get_by_role("link", name="Export", exact=True).click()
                download_info.value.save_as(export_path)
                self.assertTrue(export_path.is_file())

                delete_buttons = page.locator('.card button[title="Delete"]')
                expect(delete_buttons).to_have_count(2)
                for expected_count in (1, 0):
                    delete_buttons.first.click()
                    page.get_by_role("button", name="Yes", exact=True).click()
                    expect(delete_buttons).to_have_count(expected_count)
                expect(page.get_by_role("heading", name="Your vault is empty")).to_be_visible()

                with page.expect_file_chooser() as chooser_info:
                    page.get_by_role("button", name="Import", exact=True).click()
                chooser_info.value.set_files(export_path)

                expect(page.locator(".card")).to_have_count(2)
                expect(page.get_by_text("First backup prompt", exact=True)).to_be_visible()
                expect(page.get_by_text("Second backup prompt", exact=True)).to_be_visible()
                expect(page.locator(".cat-badge")).to_have_count(2)
                expect(page.locator(".card-img")).to_have_count(1)
            finally:
                browser.close()

    def add_category(self, page, name):
        page.get_by_role("button", name="+ Add Category", exact=True).click()
        page.get_by_placeholder("Category name").fill(name)
        page.get_by_role("button", name="Add", exact=True).click()
        expect(page.get_by_text(name, exact=True)).to_be_visible()

    def add_prompt(self, page, text, category, image=None):
        page.get_by_role("button", name="+ Add Prompt", exact=True).click()
        page.get_by_placeholder("Enter your prompt…").fill(text)
        page.get_by_role("checkbox", name=category, exact=True).check()
        if image is not None:
            page.locator("#modal-file-input").set_input_files(image)
        page.get_by_role("button", name="Add prompt", exact=True).click()
        expect(page.get_by_text(text, exact=True)).to_be_visible()


if __name__ == "__main__":
    unittest.main()
