# Contributing to PromptVault

Thanks for helping improve PromptVault. This guide covers the local workflow; product intent and detailed requirements live in [PRD-PromptVault.md](PRD-PromptVault.md).

## Set up the project

Follow the [README quick start](README.md#quick-start) to create a virtual environment. Contributors should install the development dependencies and browser runtime:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
```

On macOS or Linux, use:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m playwright install chromium
```

Use the virtual environment's interpreter explicitly for project commands. This
keeps development dependencies out of the global Python installation and avoids
accidentally using a different active environment.

Start the app, then confirm it loads at `http://127.0.0.1:43127` before making changes.

The frontend is plain HTML, CSS, and JavaScript. Its Alpine.js runtime is vendored in the repository, so there is no package installation or bundling step.

## Make a change

1. Check the existing GitHub issues before starting substantial work.
2. Keep a change focused and include tests for changed behaviour.
3. Preserve existing user data when altering the SQLite schema. Schema creation and migrations belong in `promptvault/database.py` and must be safe to run more than once.
4. Do not commit anything under `promptvault/data/`; it contains local user data.
5. Update the README, PRD, or supporting docs when behaviour or setup changes.

## Verify the change

From the repository root, run:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/frontend.test.js
```

Use `.venv/bin/python` in the first command on macOS or Linux.

Changes affecting export, import, images, startup, storage, or frontend asset loading must also run the browser-level backup-and-restore journey:

```powershell
.\.venv\Scripts\python.exe tests\e2e\test_backup_restore.py -v
```

Use `.venv/bin/python tests/e2e/test_backup_restore.py -v` on macOS or Linux. The test starts an isolated PromptVault instance with no data directory and drives export, deletion, and import through a real browser.

For user-interface changes, also exercise the affected flow in the browser. Check a narrow viewport as well as desktop width, and verify empty, loading, success, and error states where relevant.

For asynchronous operations, verify that progress is visible and failures remain actionable; a console error or silent no-op is not acceptable user feedback.

## Project conventions

- Keep PromptVault usable without a network connection after dependencies have been installed.
- Keep frontend code build-free and runtime assets local unless the project explicitly changes direction.
- Validate API input on the server; client validation is only a convenience.
- Treat prompt text and uploaded images as user data. Avoid logging their contents unnecessarily.
- Keep compatibility aliases in API responses unless a deliberate breaking change is agreed and documented.

Bug reports and feature requests are tracked in [GitHub Issues](https://github.com/barnabyg/PromptVault/issues). Include reproduction steps, expected and actual behaviour, and relevant environment details for bugs.
