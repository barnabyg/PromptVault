# Product Requirements Document: PromptVault

**Version:** 1.0  
**Date:** 7 March 2026  
**Author:** Barnaby / Claude (collaborative draft)  
**Status:** Draft

---

## 1. Overview

PromptVault is a single-user, locally-hosted web application for organising, browsing, and retrieving image generation prompts alongside their sample output images. It replaces the current workflow of storing prompts in an unstructured text file with a visual, searchable, category-based library.

### 1.1 Problem Statement

A growing collection of image generation prompts stored in a flat text file has become difficult to navigate. There is no visual association between prompts and their outputs, no categorisation, and no search capability. Finding the right prompt for a given purpose requires manual scanning of an increasingly large file.

### 1.2 Goals

- Provide a visually-driven browsing experience where sample images are the primary navigation affordance.
- Enable fast retrieval of prompts via category filtering and free-text search.
- Support the full lifecycle of prompt management: add, edit, categorise, attach sample images, delete.
- Keep the tool simple, local, and low-maintenance — no accounts, no cloud dependencies.

### 1.3 Non-Goals (v1)

- Multi-user access or collaboration features.
- Integration with specific image generation tools (e.g. ComfyUI API, Stable Diffusion WebUI). This may come later but is out of scope for v1.
- Bulk import from existing text files. Migration of the existing prompt collection will be handled manually.
- Version history or undo functionality for prompt edits.
- Prompt templating or variable substitution.

---

## 2. Technical Architecture

### 2.1 Stack

| Layer | Technology | Rationale |
|-------|-----------|-----------|
| Backend | Python 3.11+ / FastAPI | Consistent with existing local tooling (Brainjar). Async-capable, lightweight. |
| Database | SQLite | Zero-config, file-based, more than sufficient for single-user local use. |
| Frontend | HTML/CSS/JS (vanilla or lightweight framework, e.g. Alpine.js) | Keeps complexity low. No build step required. |
| Image storage | Local filesystem | Images stored in a structured directory under the app's data folder. Database stores relative paths. |

### 2.2 Data Model

**prompts**

| Column | Type | Notes |
|--------|------|-------|
| id | INTEGER (PK) | Auto-increment. |
| text | TEXT | The full prompt string. Required. |
| category_id | INTEGER (FK, nullable) | References categories.id. Null = uncategorised. |
| image_path | TEXT (nullable) | Relative path to sample image file. Null = no image yet. |
| created_at | DATETIME | Auto-set on creation. |
| updated_at | DATETIME | Auto-set on creation and update. |

**categories**

| Column | Type | Notes |
|--------|------|-------|
| id | INTEGER (PK) | Auto-increment. |
| name | TEXT (unique) | Category display name. |
| sort_order | INTEGER | For manual ordering of categories in the UI. |

### 2.3 Image Storage

- Images are stored on disk under `<app_data>/images/`.
- Filenames are derived from the prompt ID to avoid collision (e.g. `prompt_042.png`).
- Original file format is preserved (JPEG, PNG, WebP accepted).
- No server-side image processing in v1. Images are served as-is. If thumbnail generation becomes a performance concern, it can be added later.
- Maximum accepted file size: 20 MB (sanity limit).

### 2.4 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/prompts | List prompts. Supports query params: `category_id`, `search` (free-text), `page`, `per_page`. |
| POST | /api/prompts | Create a prompt. Accepts multipart form: `text` (required), `category_id` (optional), `image` file (optional). |
| GET | /api/prompts/{id} | Get single prompt with full detail. |
| PUT | /api/prompts/{id} | Update prompt text and/or category assignment. |
| PUT | /api/prompts/{id}/image | Upload or replace sample image for an existing prompt. |
| DELETE | /api/prompts/{id} | Delete prompt and its associated image file. |
| GET | /api/categories | List all categories (ordered by sort_order). |
| POST | /api/categories | Create a new category. |
| PUT | /api/categories/{id} | Rename a category or update sort order. |
| DELETE | /api/categories/{id} | Delete a category. Prompts in this category become uncategorised (category_id set to null). |
| GET | /images/{filename} | Static file serving for stored images. |

---

## 3. User Interface

### 3.1 Layout

The UI uses a single-page layout with three zones:

```
┌──────────────────────────────────────────────────┐
│  Header: App title, Search bar, + Add Prompt btn │
├────────────┬─────────────────────────────────────┤
│            │                                     │
│  Category  │        Prompt Grid                  │
│  Sidebar   │    (scrollable card grid)           │
│            │                                     │
│  - All     │   ┌─────┐  ┌─────┐  ┌─────┐       │
│  - Lands.. │   │ img │  │ img │  │ img │       │
│  - People  │   │     │  │     │  │     │       │
│  - Tech..  │   │ txt │  │ txt │  │ txt │       │
│  - ...     │   └─────┘  └─────┘  └─────┘       │
│            │                                     │
│  + Add     │   ┌─────┐  ┌─────┐  ┌─────┐       │
│  Category  │   │ img │  │ img │  │ img │       │
│            │   │     │  │     │  │     │       │
│            │   │ txt │  │ txt │  │ txt │       │
│            │   └─────┘  └─────┘  └─────┘       │
│            │                                     │
└────────────┴─────────────────────────────────────┘
```

### 3.2 Category Sidebar

- Vertical list of category names, always visible.
- "All" pseudo-category at the top shows every prompt regardless of category.
- "Uncategorised" pseudo-category shown if any prompts have no category assigned.
- Clicking a category filters the grid. Active category is visually highlighted.
- "+ Add Category" control at the bottom of the sidebar — inline text input, no modal needed.
- Category count (number of prompts) displayed next to each category name.

### 3.3 Prompt Grid

- Responsive grid of prompt cards. Target: 3–4 cards per row on a typical desktop viewport, scaling down for narrower windows.
- Each card consists of:
  - **Sample image** (top portion, dominant): Displayed at a minimum rendered height of ~200px to ensure visual clarity. If no image is attached, a placeholder graphic is shown (e.g. dashed border with a camera/upload icon).
  - **Prompt text** (below image): Truncated to 2–3 lines with a "Show more" toggle to expand inline. When expanded, the card grows vertically to accommodate the full text — it does not open a modal.
  - **Action controls** (visible on card hover or always-visible via icon row):
    - **Copy** — copies full prompt text to clipboard. Visual confirmation (brief tooltip or icon change).
    - **Edit** — opens an inline or modal edit form for prompt text and category.
    - **Upload/Replace image** — file picker or drag-and-drop zone.
    - **Delete** — with confirmation step.
- Cards display a subtle **category badge** (small coloured label) so category context is visible even when viewing "All".

### 3.4 Add Prompt Flow

Triggered by the "+ Add Prompt" button in the header. Opens a modal or slide-over panel with:

- **Prompt text** — multi-line textarea. Required.
- **Category** — dropdown selector populated with existing categories, plus an "Uncategorised" option. A small inline "create new category" option is available here so the user doesn't have to break flow.
- **Sample image** — drag-and-drop zone or file picker. Optional. Can be added later.
- **Save** button.

On save, the new prompt appears in the grid (at the top, most-recent-first ordering within the active view).

### 3.5 Search

- Single search input in the header.
- Searches across prompt text (substring match, case-insensitive).
- Search is combined with the active category filter (i.e. search within a category, or search across all).
- Results update as the user types (debounced, ~300ms delay).
- Clear search button (×) to reset.

### 3.6 Scrolling & Pagination

- The prompt grid uses infinite scroll or "load more" pagination rather than numbered pages. This keeps the browsing experience fluid when scanning visually.
- Initial load: 20–30 cards. Subsequent batches loaded on scroll.

### 3.7 Empty States

- **No prompts at all:** Welcome message with a prominent "Add your first prompt" call-to-action.
- **No prompts in selected category:** "No prompts in [Category Name] yet" with an option to add one.
- **No search results:** "No prompts matching '[query]'" with a suggestion to clear the search or broaden it.

---

## 4. Functional Requirements

### FR-01: Add a text prompt with no image
The user can create a prompt by entering text only. The prompt is stored with a null image reference. In the grid, it appears with a placeholder image. A category can optionally be assigned at creation time.

### FR-02: Add a sample image to an existing prompt
The user can click the upload control on any prompt card (or within the edit view) to attach or replace the sample image. Accepted formats: JPEG, PNG, WebP. The previous image (if any) is deleted from disk on replacement.

### FR-03: Add a prompt and image simultaneously
The "Add Prompt" modal supports attaching an image at creation time alongside the prompt text. This is functionally the same form as FR-01 with the image field populated.

### FR-04: Add new category
Categories can be created from two places:
- The sidebar ("+ Add Category").
- Inline within the Add/Edit Prompt form (so the user doesn't have to leave the prompt-creation flow).

Category names must be unique (case-insensitive). Attempting to create a duplicate shows an inline validation error.

### FR-05: Assign a prompt to a category
Category assignment is available:
- At prompt creation time (dropdown in the Add Prompt form).
- At any later time via the Edit function on a prompt card.
- A prompt can be reassigned to a different category or set to uncategorised at any time.
- A prompt belongs to exactly one category (or none).

### FR-06: Browse prompts within a category
Clicking a category in the sidebar filters the grid to show only prompts in that category. The grid is scrollable. The active category is visually indicated.

### FR-07: Edit a prompt
The user can modify the prompt text and/or category assignment of any existing prompt. Edit is accessible from the card's action controls. Changes are persisted immediately on save.

### FR-08: Delete a prompt
The user can delete any prompt. A confirmation step is required ("Delete this prompt? This cannot be undone."). Deletion removes both the database record and the associated image file from disk.

### FR-09: Copy prompt to clipboard
A single-click copy action on each card copies the full prompt text to the system clipboard. Visual feedback confirms the copy was successful (e.g. icon briefly changes to a tick, or a toast notification).

### FR-10: Free-text search
The user can search across all prompt text using a search input. Search is case-insensitive substring matching. The search filter is combinable with category selection. Results update live as the user types.

### FR-11: Delete a category
The user can delete a category. Prompts currently assigned to that category are reassigned to uncategorised (not deleted). A confirmation step is required.

---

## 5. UI/UX Principles

1. **Image-first:** The sample image is the primary visual element on each card. It should be large enough that the user can identify the style/content at a glance without clicking into a detail view.

2. **Low friction:** Adding a prompt should take as few clicks as possible. The most common flow (paste prompt text, optionally assign category, save) should be achievable in under 5 seconds.

3. **Progressive disclosure for text:** Prompt text is truncated by default. The full text is available on demand but doesn't clutter the grid view. This is important because many prompts are 100+ words.

4. **No modal overload:** Prefer inline editing and expansion over modals where practical. The Add Prompt flow uses a modal/panel because it's a distinct task; editing individual fields should feel lightweight.

5. **Obvious empty states:** Every empty state should make it immediately clear what to do next.

---

## 6. Future Considerations (Out of Scope for v1)

These are explicitly not part of the v1 build but are noted to inform architectural decisions that avoid painting ourselves into a corner:

- **Multiple images per prompt** — attaching several sample outputs to a single prompt for comparison.
- **Tagging** — a many-to-many tag system in addition to (or replacing) categories.
- **Prompt metadata** — fields for model used, sampler, CFG, steps, etc.
- **ComfyUI integration** — ability to send a prompt directly to ComfyUI for generation, or auto-capture outputs.
- **Bulk import** — parsing an existing text file of prompts into the database.
- **Export** — JSON or CSV dump of the prompt library.
- **Thumbnail generation** — server-side resizing for faster grid loading with large image collections.
- **Drag-and-drop reordering** — manual sorting of prompts within a category.

---

## 7. Success Criteria

The app is considered successful in v1 if:

1. A user can go from "I need that landscape prompt I wrote" to finding and copying it in under 10 seconds.
2. The visual grid makes it faster to locate a prompt than scanning a text file.
3. Adding a new prompt (with or without an image) feels frictionless — no more than 3 clicks and one paste.
4. The app runs reliably on a local machine with no external dependencies beyond Python.

---

## 8. Open Questions

1. **Sort order within grid** — should prompts default to most-recently-added first, or alphabetical, or should there be a sort toggle? Recommendation: most-recent-first as default, with a sort toggle as a nice-to-have.
2. **Image click behaviour** — should clicking a sample image open a full-resolution lightbox, or is the card-size rendering sufficient? A lightbox is cheap to implement and useful for detailed images.
3. **Category colours** — should categories have assigned colours (for the badge on each card), and if so, user-assignable or auto-assigned? Recommendation: auto-assigned from a small palette, with optional override.
4. **Prompt character limit** — is there any practical upper bound on prompt length, or is "unlimited text" fine? SQLite's TEXT type has no meaningful limit, so this is more of a UI question.
