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


class PromptGridLoadingBrowserTest(unittest.TestCase):
    def test_grid_fills_on_initial_load_and_after_filter_changes(self):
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
                    self.run_filter_journey(base_url)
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

    def run_filter_journey(self, base_url):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                context = browser.new_context(
                    viewport={"width": 2700, "height": 1080}
                )
                page = context.new_page()
                category_response = page.request.post(
                    f"{base_url}/api/categories",
                    data={"name": "Narrow category"},
                )
                self.assertEqual(category_response.status, 201)
                category_id = category_response.json()["id"]

                for prompt_number in range(27):
                    form = {"text": f"Prompt {prompt_number:02d}"}
                    if prompt_number == 0:
                        form["category_ids"] = str(category_id)
                    response = page.request.post(
                        f"{base_url}/api/prompts",
                        form=form,
                    )
                    self.assertEqual(response.status, 201)

                page.goto(base_url)
                expect(page.locator(".card")).to_have_count(27)
                grid_columns = page.locator(".grid").evaluate(
                    "element => getComputedStyle(element)"
                    ".gridTemplateColumns.split(' ').length"
                )
                self.assertEqual(grid_columns, 9)

                sidebar = page.locator("aside")
                sidebar.get_by_text("Narrow category", exact=True).click()
                expect(page.locator(".card")).to_have_count(1)

                sidebar.get_by_text("All", exact=True).click()
                expect(page.locator(".card")).to_have_count(27)
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
