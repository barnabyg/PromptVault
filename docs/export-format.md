# Export format

PromptVault exports are persistent user backups. Their ZIP layout and manifest are a public compatibility contract, not an internal implementation detail.

## Compatibility policy

- Current releases must import every format version previously published by PromptVault.
- A published version is immutable. Fields must not be removed, reinterpreted, or made stricter in a way that rejects valid archives of that version.
- Backward-compatible additions may be accepted by an existing importer when older archives remain valid.
- Incompatible changes require a new integer manifest version and a version-specific parser or migration path. The exporter may emit the latest version while the importer continues accepting older versions.
- Support for an old version may be removed only with explicit user approval, a clear warning that affected backups will become unreadable, and a documented migration path.
- Unsupported newer versions must fail before writing data and report a clear user-facing error.

## ZIP layout

Every archive contains one manifest at the ZIP root and zero or more image members:

```text
library.json
images/
  <stored-image-name>.<jpg|jpeg|png|webp>
```

Manifest image paths use forward slashes and refer to exactly one member under `images/`.

## Version 1

Version 1 was first published in July 2026.

The manifest has these required top-level fields:

| Field | Type | Meaning |
|---|---|---|
| `format` | string | Always `promptvault-library`. |
| `version` | integer | `1`. |
| `exported_at` | string | ISO 8601 export timestamp. |
| `categories` | array | Category records included in the archive. |
| `prompts` | array | Prompt records included in the archive. |

Each category contains:

| Field | Type | Meaning |
|---|---|---|
| `id` | positive integer | Archive-local category identifier. |
| `name` | non-blank string | Category name. |
| `color` | string | Stored category colour. |
| `sort_order` | integer | Stored category ordering value. |

Each prompt contains:

| Field | Type | Meaning |
|---|---|---|
| `id` | positive integer | Archive-local prompt identifier. |
| `text` | non-blank string | Prompt text. |
| `image` | string or null | ZIP member path for the associated image. |
| `created_at` | string | Stored creation timestamp. |
| `updated_at` | string | Stored update timestamp. |
| `category_ids` | array of integers | Archive-local category identifiers assigned to the prompt. |

Identifiers describe relationships inside the archive. They are not required to become database identifiers during import.

## Version support

| Version | Exported by current release | Imported by current release | Compatibility fixture |
|---|---:|---:|---|
| 1 | Yes | Yes | `tests/fixtures/exports/v1-library.zip` |

## Changing the format

When adding version 2 or later:

1. Leave the version 1 contract and parser valid.
2. Add a version-specific model, parser, or migration instead of changing version 1 semantics.
3. Export the new version only after its importer exists.
4. Add a new immutable synthetic fixture; never replace an older fixture.
5. Run compatibility tests for every published fixture.
6. Update the version-support table and describe the new schema here.

If a proposed change cannot preserve an older version, stop before implementation and obtain explicit user approval for the compatibility break and migration plan.
