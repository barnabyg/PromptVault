## Agent skills

### Issue tracker

Issues and PRDs are tracked in GitHub Issues for `barnabyg/PromptVault`. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default triage labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, and `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

This repository uses a single-context domain-documentation layout. See `docs/agents/domain.md`.

## Export format compatibility

PromptVault export ZIPs are persistent user backups and must be treated as a public data contract. See `docs/export-format.md`.

- The importer must continue supporting every previously released manifest version.
- Never change the meaning or schema of an existing version. For an incompatible change, introduce a new manifest version and retain version-specific parsing or migration for older versions.
- Do not remove support for an old export version without explicit user approval. Before implementing such a change, stop and warn that existing backups will become unreadable, identify the affected versions, and propose a migration path.
- Maintain immutable, synthetic export fixtures for every released version under `tests/fixtures/exports/`.
- Compatibility tests must import those stored fixtures through the public API. Do not generate fixtures with the current exporter during a test, because the exporter and importer could break together while the test still passes.
- Update `docs/export-format.md` and the compatibility fixtures whenever a new format version is introduced.

## Clean installation and critical workflows

- `promptvault/data/` is intentionally excluded from Git. The application must start from a clean checkout and create its database and image directory automatically.
- Changes to startup or storage initialisation must run the clean-start test in `tests/test_startup.py`.
- Export and import form a critical backup-and-restore workflow. Changes affecting its UI, API, archive format, images, or runtime asset loading must run `tests/e2e/test_backup_restore.py` through a real browser.
- Critical asynchronous operations must provide visible progress and actionable error feedback. Do not rely on developer-console errors or silent failures.
- Runtime frontend assets must remain one coherent version as described in `docs/adr/0001-serve-runtime-assets-as-a-coherent-version.md`.
