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
