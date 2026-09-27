# Markdown Authoring and Draft Import Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add reusable Markdown authoring and import to wp-replacement, then create the 18 curated wanleung.com drafts without altering published article bodies.

**Architecture:** A single backend renderer produces safe HTML while WordPress post metadata retains Markdown source. The existing CRUD endpoints and a transaction-scoped importer share persistence services; the browser and management command share the importer. The static-site generator continues reading HTML and published status as before.

**Tech Stack:** Python 3.12, FastAPI/Pydantic 2, SQLAlchemy 2, MySQL, Mistune 3 (HTML and Markdown renderers), nh3 sanitization, React 19, TypeScript, Tiptap, TanStack Query, Vite. Use Node 22 as in the frontend Dockerfile; unittest for backend tests, Vitest/Testing Library for frontend behavior tests.

**Spec:** [Approved design](../specs/2026-09-27-markdown-authoring-and-draft-import-design.md). User approved the written spec on 2026-09-27. Read both documents before execution.

## Global Constraints

- “Do not change publication dates or publish any of the 18 imported articles.”
- “The source Markdown files in ai-sf-blog remain unchanged.”
- “Existing published article bodies must be preserved.”
- “A single-file import accepts UTF-8 `.md`/`.markdown` files up to 1 MiB.”
- “Limit batches to 100 files and 10 MiB total.”
- “No front-matter fields are interpreted as instructions or publication settings.”
- “Identical reimports are no-ops. Reimports cannot publish or demote a post.”
- “Do not merge/delete shared taxonomy terms or rename their slugs.”
- “Existing `-1` post slugs that collide with older draft slugs are not forcibly reassigned.”
- “Manuscript bodies are not added to the public wp-replacement repo.”
- “No cron entry or automatic publication is installed now.”
- “Do not push new feature commits without authorization for that step.”
- Preserve unrelated README/LICENSE differences and ignored Docker configuration.
- No production schema migration, new production database, or change to wordpress-offline product code.
- Use exact source numbers: 13, 14, 15, 17–24, 26–32. Match existing IDs from the spec, never title similarity alone.
- Store source under `_wpr_markdown_source`, format under `_wpr_content_format`, identity under `_wpr_import_identity`, and baseline under `_wpr_import_baseline`.

## Review Focus

1. A stale preview response arrives after typing: never show/save the older source's HTML (Task 3 component test).
2. Imported Markdown contains a code sample that looks like a link, escaped parentheses, or reference-style links: resolve actual links only and preserve code (Task 4 round-trip tests).
3. An import connection fails or a row was edited between preview and apply: no partial batch, overwritten manual edit, or leaked advisory lock (Task 5 MySQL tests).
4. A tag-only update or publish action follows draft import: preserve categories and count only eligible published posts (Task 2 lifecycle tests).
5. Navigation, a format switch, or an unchanged reimport could lose a manual edit: cancelable navigation/conversion and baseline conflicts preserve it (Tasks 3 and 5).

## File Map and Execution Setup

- `backend/app/services/markdown.py`: parsing, rendering, sanitization, heading IDs.
- `backend/app/services/post_content.py`: Markdown metadata and content-mode transitions.
- `backend/app/services/post_terms.py`: taxonomy validation, independent assignment updates, counts.
- `backend/app/services/import_links.py`: parsed-link rewriting and explicit canonical URL mapping.
- `backend/app/services/markdown_import.py`: preview, fingerprints, locking, atomic apply.
- `backend/app/services/post_metadata.py`: narrowly scoped published metadata corrections.
- `backend/app/schemas/markdown.py`: typed preview/import contracts.
- `backend/app/routers/markdown.py`: authenticated preview/import routes.
- `backend/app/commands/import_markdown.py`: manifest-based preview/apply command.
- Existing `_post_helpers.py`, post/page schemas and routes: shared service integration.
- `frontend/src/components/MarkdownEditor.tsx`, `frontend/src/pages/MarkdownImport.tsx`: authoring and batch UI.
- `frontend/src/api/markdown.ts`, `frontend/src/types/markdown.ts`: matching HTTP contracts.
- `frontend/src/lib/markdownFile.ts`: strict UTF-8/file-size validation and first-H1 import extraction.
- Existing PostEditor, PostsList, App, index.css: integrate modes, navigation, and preview styles.
- `backend/tests/`, `frontend/src/**/*.test.tsx`: behavioral regression coverage.
- `compose.test.yml`, `backend/tests/support/`: isolated MySQL test support.
- `docs/markdown-workflow.md`: user operation, CLI, limits, and manual publishing.
- `local-publishing/`: ignored local manifest, backups, previews, and reports only.

Execution begins with the using-git-worktrees skill. Create an isolated feature
worktree from the approved plan commit, preserving the current dirty checkout.
Keep credentials/local Compose overrides out of commits. Reuse the existing PHP
CLI for password tests. Do not install product dependencies during plan review.

During Task 1, pin compatible Mistune 3 and nh3 releases in backend requirements
and document versions actually tested. Add a backend development requirements
file for HTTP client tests. During Task 3, pin compatible frontend testing tools
in the lockfile. Do not upgrade unrelated dependencies.

All shell commands below run from the implementation worktree root unless a
frontend subshell is shown. `python` means its Python 3.12 development environment.
Database fixtures consume **only** `WP_TEST_DB_URL`, require a database name
starting `wpr_test_`, and reject the application database URL. No live database
fallback is allowed. Tests requiring MySQL fail clearly if their explicit test
environment is missing; the final suite must run with the isolated service ready.

## Task 1: One renderer for preview and saved content

**Files:** Create `backend/app/services/__init__.py`, `backend/app/services/markdown.py`, `backend/tests/test_markdown.py`; modify `backend/requirements.txt`; create `backend/requirements-dev.txt`.

**Interfaces:**
- `render_markdown(source: str) -> RenderedMarkdown` returns immutable `html: str`, `heading_ids: tuple[str, ...]`.
- `extract_document(source: str) -> MarkdownDocument` returns `title: str | None`, `body: str`; it extracts only an initial H1, preserving other headings.
- `validate_source(source: str) -> None` rejects NULs and UTF-8 encoded size over `1_048_576`; callers return validation errors, not server errors.

- [ ] Write unittest cases asserting a two-column table stays a table; a Python fence produces escaped code plus `language-python`; Unicode, nested lists, blockquotes, images, and duplicate heading IDs render predictably. Assert literal expectations, not a second call to the renderer.
- [ ] Add cases for `<script>`, `onerror`, JavaScript/data URLs, oversized multibyte input, and YAML-looking front matter; no execution or metadata interpretation. Assert `extract_document('# Title\n\nBody').body == 'Body'` and no extraction from a fenced `# example`.
- [ ] Run `python -m unittest discover -s backend/tests -p test_markdown.py -v` with `PYTHONPATH=backend`; confirm the missing behavior fails before implementation.
- [ ] Implement Mistune parsing with table/strikethrough support, raw HTML escaped, and nh3 allowlist sanitization. Allow semantic text/list/table/code/image tags; restrict attributes to heading IDs, safe URLs/titles, image alt text, ordered-list starts, and `language-*` code classes. Allow http/https, mailto links, fragments and site paths; no style, event, iframe, script, or data attributes. Permit image http/https or root-relative media paths only.
- [ ] Generate heading IDs from flattened heading text: Unicode lowercase, remove punctuation, collapse whitespace to hyphens, use `section` if empty, append `-2`, `-3` for collisions. Keep this policy shared with import-anchor checking.
- [ ] Rerun renderer tests and existing `python -m unittest discover -s backend/tests -v` with `PYTHONPATH=backend`; document dependency warnings separately from failures.
- [ ] Commit only renderer, dependency, and test files: `feat: render and sanitize Markdown content`.

## Task 2: Source persistence, transaction ownership, and taxonomy safety

**Files:** Create `backend/app/services/post_content.py`, `backend/app/services/post_terms.py`, `backend/tests/test_post_content.py`, `backend/tests/test_post_terms.py`, `backend/tests/support/__init__.py`, `backend/tests/support/mysql.py`, `compose.test.yml`; modify `backend/app/schemas/post.py`, `backend/app/routers/_post_helpers.py`, `backend/app/routers/posts.py`, `backend/app/routers/pages.py`.

**Interfaces:**
- Payloads add optional `content_format: Literal['html','markdown']` and `markdown_source: str`; absence is distinct from explicit empty source. `PostDetailOut` extends existing `PostOut` with format/source; lists retain `PostOut`.
- `apply_content(db: Session, post: WPPost, data: PostCreate | PostUpdate) -> None` stages HTML/metadata without committing.
- `read_content(db: Session, post: WPPost) -> ContentState` returns `content_format` and nullable `markdown_source`.
- `set_terms(db: Session, post: WPPost, category_ids: list[int] | None, tag_ids: list[int] | None) -> set[int]` validates and stages only supplied taxonomies.
- `recount_terms(db: Session, taxonomy_ids: set[int]) -> None` counts distinct published posts attached to each affected taxonomy.
- Extract `stage_create_post(db, data, author_id, post_type='post') -> WPPost` and `stage_update_post(db, post, data) -> WPPost`; neither commits. Existing public helper signatures remain commit-owning wrappers returning post details.

- [ ] Create isolated MySQL 8.4 test service without production volumes, using a separate Compose project and ephemeral test credentials. Build minimal WordPress tables from application metadata in `wpr_test_markdown`; fixture setup refuses any other database. API fixtures replace database dependencies, not authorization behavior being tested.
- [ ] Write tests for Markdown create/reload, matching sanitized HTML, exact source preservation, empty source, metadata-only updates, explicit HTML conversion clearing source, and a legacy body-only HTML write to a Markdown post returning 409. Existing HTML create/update must still work.
- [ ] Write tests: tag-only update preserves categories; category-only update preserves tags; invalid taxonomy IDs fail before writes; duplicate IDs produce one relationship; drafts count zero, publishing adds one, moving out of publish/deleting removes one. Non-category/tag relationships remain intact.
- [ ] Run `PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_post_*.py' -v`; confirm failing cases before helper changes.
- [ ] Implement services and stage/commit wrappers. Reject format/source contradictions with 422, never trust supplied HTML in Markdown mode, and avoid lazy-loaded relationship caches returning stale terms after a write. Recount touched terms on status transitions even when assignments were omitted.
- [ ] Verify `stage_create_post` followed by rollback leaves no post/meta/relationships; verify existing HTTP create/update still commits and returns usable detail. Keep new import metadata inaccessible to ordinary post update payloads.
- [ ] Run backend suite against isolated MySQL; commit `feat: persist Markdown source and make post updates transaction-safe`.

## Task 3: Markdown editor, preview, and accurate save actions

**Files:** Create `backend/app/schemas/markdown.py`, `backend/app/routers/markdown.py`, `backend/tests/test_markdown_api.py`, `frontend/src/api/markdown.ts`, `frontend/src/types/markdown.ts`, `frontend/src/components/MarkdownEditor.tsx`, `frontend/src/components/MarkdownEditor.test.tsx`, `frontend/src/pages/PostEditor.test.tsx`, `frontend/src/test/setup.ts`, `frontend/vitest.config.ts`; modify main.py, PostEditor.tsx, App.tsx, types/index.ts, api/posts.ts, index.css, frontend/package.json and lockfile.

**Interfaces:**
- `POST /api/markdown/preview`: editor authentication; request `{markdown_source: string}`; response `{html: string, heading_ids: string[]}`; no writes.
- `markdownApi.preview(source: string, signal?: AbortSignal): Promise<MarkdownPreview>`.
- `MarkdownEditor({source, onChange}: {source: string; onChange: (source: string) => void})` exposes import and preview; parent manages title extraction through `readMarkdownFile(file: File): Promise<{title: string | null; body: string}>` in `frontend/src/lib/markdownFile.ts`, mirroring backend H1 behavior and rejecting invalid UTF-8/oversized files.
- Frontend single-post detail type has `content_format` and `markdown_source`; list type stays compatible. Markdown writes send source/format, not rendered client HTML.

- [ ] Add Node-22-compatible Vitest, jsdom, and Testing Library setup with `npm test` running once. Write UI tests for import/replacement confirmation, title extraction on an empty new post only, save/reopen with a table, and no Tiptap mounting for stored Markdown.
- [ ] Add tests for stale preview responses, preview errors, canceling conversion, metadata-only editing, and file-byte limits. Empty Markdown is valid; failed preview must never submit stale HTML.
- [ ] Test Save Draft submits `draft`; Publish submits `publish`; Update keeps `publish`; Save Private submits `private`. An existing `future` post must not gain an accidental publish action in this delivery; show unsupported scheduling status and disable the primary publish action for it.
- [ ] Write API tests proving no token gives 401, a reader gets 403, an editor gets safe HTML, oversized content gives 422, and preview changes no rows. Run the backend API test file and `cd frontend && npm test` to see expected failures.
- [ ] Implement preview endpoint and reusable source/preview component with abort/version protection for asynchronous responses. Add accessible controls and preview CSS for tables and horizontally scrollable code.
- [ ] Integrate authoring modes and explicit destructive conversion. Use server-rendered HTML for Markdown-to-rich-text conversion only after confirmation; cancel leaves source untouched. Protect browser unload and in-app navigation for dirty editors. Adapt App to React Router's data-router form with equivalent routes so `useBlocker` works; cover canceled/confirmed navigation in tests.
- [ ] Run `PYTHONPATH=backend python -m unittest discover -s backend/tests -v`, `cd frontend && npm test`, and `cd frontend && npm run build` on Node 22. Commit `feat: add Markdown authoring and preview to the portal`.

## Task 4: Parsed document links and canonical URLs

**Files:** Create `backend/app/services/import_links.py`, `backend/tests/test_import_links.py`; extend `backend/app/schemas/markdown.py`.

**Interfaces:**
- `ImportSite(base_url: str, permalink_structure: str)`.
- `LinkTarget(post_id: int, url: str, heading_ids: tuple[str, ...], published: bool)`.
- `resolve_document_links(source: str, source_filename: str, targets: dict[str, LinkTarget]) -> ResolvedDocument` returns `source`, `html`, and `draft_dependencies: list[str]`; unresolved links/assets/anchors raise a typed validation error.
- `canonical_post_url(site: ImportSite, post: WPPost) -> str` supports `/%postname%/` and `/blog/archives/%post_id%` token substitution. Reject unsupported permalink tokens explicitly, rather than guessing a broken path.

- [ ] Test inline, reference-style, escaped-parenthesis, fragment-only, and percent-encoded destinations; code fences and inline code that contain `[text](./other.md)` retain their exact code text.
- [ ] Test missing Markdown targets, missing fragments, local image files, duplicate headings, and traversal/absolute local paths. `./article.md` resolves within the flat selected collection; unrelated relative assets are errors. Root-relative website links/media and external safe URLs remain unchanged.
- [ ] Run `PYTHONPATH=backend python -m unittest discover -s backend/tests -p test_import_links.py -v` and confirm failures.
- [ ] Use parsed Mistune tokens plus its Markdown renderer to change actual link/image destinations. Supply Markdown-renderer methods for every enabled plugin (tables/strikethrough); unsupported tokens are validation errors, not discarded content. Rendering may normalize Markdown layout, but code text, table cells, prose, and link semantics must be retained. Validate by rendering before/after with only intended link destinations different.
- [ ] Validate fragment targets against actual published HTML IDs or the shared renderer's new heading IDs. Do not assume old published headings used the new slugging algorithm. Expose draft link dependencies without fetching private/local URLs.
- [ ] Run link/renderer tests; commit `feat: resolve imported article links without rewriting code samples`.

## Task 5: Atomic and repeatable draft importer

**Files:** Create `backend/app/services/markdown_import.py`, `backend/tests/test_markdown_import.py`; extend schemas/markdown.py and routers/markdown.py.

**Interfaces:**
- `ImportItem`: `filename`, `markdown_source`, optional `title`, `excerpt`, `slug`, `category_ids`, `tag_ids`. No user-settable status, author, database ID, or metadata keys.
- `ImportRequest`: `namespace: str`, `site: ImportSite`, `items: list[ImportItem]`, `published_targets: dict[str,int] = {}`. Filenames are basename-only `.md`/`.markdown`; namespace is 1–100 ASCII letters/digits/`._-`.
- `ImportPreview`: `items` with filename, title, slug, action (`create|unchanged|update-draft|conflict`), existing post ID if any, errors/warnings; plus `preview_hash: str`.
- `ImportApplyRequest`: `request: ImportRequest`, `preview_hash: str`.
- `preview_import(db: Session, request: ImportRequest, author: WPUser) -> ImportPreview` performs no mutations.
- `apply_import(request: ImportRequest, author_id: int, expected_preview_hash: str, session_factory) -> ImportResult` owns a fresh connection/transaction; result contains filename, ID, action, editor path, canonical URL, and draft dependencies.
- Routes `POST /api/markdown/import/preview` and `/api/markdown/import/apply` require editor authentication. Domain conflicts map to 409; validation to 422; unavailable lock to 409 with retry guidance.

- [ ] Write tests for exactly 100 files and 10 MiB accepted, one beyond either rejected, per-file 1 MiB enforcement, Unicode byte counting, duplicate identities, malformed filenames, invalid terms, conflicting published targets, and unauthorized authors. HTTP schemas forbid extra publication fields.
- [ ] Write real-MySQL tests for identical reimport no-op, safe changed-source draft update, manual body/title/tag edit conflict, changed status conflict, and collisions with existing titles/slugs. Published target IDs must refer to published posts; they cannot identify duplicate unpublished drafts.
- [ ] Test two concurrent same-namespace applies create one set; forced failure after the first insert rolls back all rows; lock release after success/failure; an edit between preview/apply yields 409; dead connection leaves no partial import. Existing HTTP saves and apply rechecks lock affected existing post rows so ordinary editor saves cannot interleave after baseline validation.
- [ ] Run import tests and confirm missing behavior fails before implementation.
- [ ] Implement identity as canonical JSON `[namespace, filename]`. Store baseline JSON containing `version=1`, input fingerprint, and current editable-field fingerprint. Hash canonical UTF-8 JSON with SHA-256; sort/deduplicate taxonomy IDs. Editable fingerprints include title, content format/source, HTML, excerpt, slug, categories, tags, featured image, comment/ping settings, status and password. Ordinary edits never refresh the baseline.
- [ ] Preview resolves identities, validates all targets, builds planned documents and reports title/slug collisions as blocking conflicts until the request uses explicit noncolliding metadata. Include input and observed existing state in `preview_hash`; recompute under locks at apply.
- [ ] Hold `GET_LOCK('wpr-import:' + sha256(namespace)[:48], 5)` on one dedicated SQLAlchemy Connection. Bind the import Session to that connection until commit/rollback and explicit `RELEASE_LOCK` in `finally`; never release via a different pooled connection. Confirm acquisition returns 1 or abort. Invalidate broken connections. Document lock/transaction ownership.
- [ ] Revalidate author and preview, stage all create/update rows, flush new IDs, resolve links for the complete collection, persist source/render/baselines, then commit once. A conflict anywhere rolls back the whole batch. Preserve dates on existing drafts; newly created drafts use normal creation timestamps. The importer never passes a non-draft status to staged creation.
- [ ] Run entire backend suite against isolated MySQL; commit `feat: add atomic idempotent Markdown draft imports`.

## Task 6: Batch UI and trusted management command

**Files:** Create `frontend/src/pages/MarkdownImport.tsx`, `frontend/src/pages/MarkdownImport.test.tsx`, `backend/app/commands/__init__.py`, `backend/app/commands/import_markdown.py`, `backend/tests/test_import_command.py`, `docs/markdown-workflow.md`; modify App.tsx, PostsList.tsx, api/markdown.ts, types/markdown.ts.

**Interfaces:**
- Route `/posts/import`; link from Posts only, not Pages.
- CLI `python -m app.commands.import_markdown --manifest PATH --author-id ID --preview --report PATH` and the corresponding `--apply --expected-preview-hash HASH` mode. Exactly one mode is required; there is no default write mode.
- Manifest contains the ImportRequest plus local source-file paths instead of embedded bodies. Paths are read only by the trusted CLI; HTTP accepts text only and never reads server paths. CLI materializes the request and calls Task 5 services.

- [ ] Test UI multi-file selection/UTF-8 failures, persistent visible namespace, preview before apply, disabled apply for conflicts, preview invalidation after any input change, and successful per-post editor links. Site URL/permalink and external published-target mapping must be editable/reviewable; do not hardcode this site's settings in reusable UI.
- [ ] Test command preview changes no rows, missing/reader author is rejected, absent mode errors, stale preview hash fails, manifests with wrong IDs fail, and reports contain IDs/actions without credentials or full article bodies.
- [ ] Run frontend tests and `PYTHONPATH=backend python -m unittest discover -s backend/tests -p test_import_command.py -v` to confirm failures.
- [ ] Implement UI and command using shared services/contracts. UI uses strict UTF-8 decoding and file extensions/byte limits before sending. Protect dirty import inputs during navigation; default destination status is visibly Draft and cannot be changed.
- [ ] Document namespace reuse, conflict resolution by explicit editor review, Markdown limitations, conversion warning, CLI usage, and draft link dependencies. Explain that manual Publish and static-site rebuild/upload are separate actions; no scheduler exists.
- [ ] Run backend suite, frontend tests/build, and isolated CLI import/reimport. Commit `feat: expose reusable Markdown batch import workflows`.

## Task 7: Published metadata correction service and initial editorial manifest

**Files:** Create `backend/app/services/post_metadata.py`, `backend/app/commands/update_post_metadata.py`, `backend/tests/test_post_metadata.py`; modify `.gitignore` to ignore `/local-publishing/`; create local-only manifest, backup, editorial report, and adapted Markdown under that directory.

**Interfaces:**
- `MetadataChange(post_id: int, expected_fingerprint: str, slug: str | None, category_ids: list[int] | None, tag_ids: list[int] | None)`.
- `apply_metadata_changes(changes: list[MetadataChange], author_id: int, session_factory) -> MetadataReport` stages explicit changes atomically. It preserves body/source, title, author, IDs, all date fields and status, and uses Task 2 taxonomy validation/counting.
- CLI has explicit `--preview`/`--apply`, report, and backup arguments; both commands verify author capability and compare expected state before mutation.

- [ ] Write tests for tag-only/category-only preservation, slug collisions, stale fingerprints, unlisted post immunity, all timestamps unchanged, and rollback after a later invalid item. Prove bodies, titles, statuses, dates and authors are byte/value-identical before and after.
- [ ] Run tests to observe failures, then implement the narrow service/command. Do not use the ordinary helper that always bumps modification dates; SQLAlchemy onupdate must be explicitly controlled for this operation.
- [ ] Run backend suite and commit code/tests plus ignore rule: `fix: preserve published content during metadata cleanup`.
- [ ] Read all 18 current Markdown articles fully. Create local adapted copies and a manifest for namespace `wanleung-ai-software-house`; preserve original filenames as identities. Write specific titles/excerpts, remove confusing sequence/platform framing, retain factual corrections/code, and map internal links using the spec's published IDs. Do not create translations.
- [ ] Build a per-article editorial diff/report. Use Computer category; choose existing tags based on actual subject matter. Prepare explicit published-slug/tag before/after changes, particularly a descriptive free slug for ID 1887. Do not remove `-1` where old drafts occupy the unsuffixed slug. Do not change shared term names/slugs.
- [ ] Verify 18 selected sources, zero altered ai-sf-blog files, and every manifest field matches its report. Keep these artifacts ignored/local. Report concrete editorial decisions to the user before live application; do not request permission again for already authorized draft creation/metadata fixes unless a new ambiguity changes scope.

## Task 8: Whole-change review and deployment readiness

**Files:** Existing implementation/tests and `docs/markdown-workflow.md`; local-only review previews/reports.

- [ ] Run all backend tests with isolated MySQL and PHP CLI, frontend component tests, and Node-22 production build. Run `git diff --check`. Record exact command results; report inherited warnings separately.
- [ ] Use the requesting-code-review skill for a read-only independent review of the whole implementation against both spec and plan. Address blocking findings with regression tests; rerun only affected checks plus required final suites after changes.
- [ ] Exercise the browser against isolated test data: import .md, preview, save/reopen a table/code article, edit metadata, cancel conversion/navigation, preview/apply/reapply a batch, handle an edited draft conflict, and verify Publish/Save Draft behavior. No live publish clicks.
- [ ] Render representative drafts through wordpress-offline's existing post template into a temporary review directory. Check tables, Unicode, code escaping, links, and image behavior. Do not edit the generator or enable drafts in its production queries.
- [ ] Check the effective local Compose network is preserved and prepare backend/frontend image builds with the tested code. Complete local code integration using the finishing-a-development-branch skill; retain unrelated dirty files. No force checkout/reset or remote push.
- [ ] Update/restart only wp-replacement backend/frontend using the local ignored override. Verify health, login UI, and the new editor/import routes. Do not restart the database, install cron, rebuild the user's real public directory, or deploy the public site.

## Task 9: Create the 18 drafts and verify live outcomes

**Files:** `local-publishing/` reports/backups only; no manuscript or credentials in commits.

- [ ] Read the existing published records and author capabilities using the configured backend. Select the existing author of the series if that account has editor/administrator capability; otherwise obtain the intended author before dependent writes. Recheck the published file/ID mapping and permalink configuration.
- [ ] Save a restrictive-permission backup of metadata to be changed, taxonomy counts, and fingerprints of all 15 published series records (body, title, dates, author, status). Snapshot source identities to establish that none of the 18 is already imported.
- [ ] Run the live import command in preview mode, inspect all 18 proposed actions and link/tag decisions, and save the preview hash/report. Resolve any conflict before apply; never invent a different namespace to bypass duplicate protection.
- [ ] Apply the reviewed manifest through wp-replacement's trusted command using the verified author and preview hash. All items must be drafts. On any error, inspect rollback/results before retrying; never blindly rerun creates.
- [ ] Apply only the listed published metadata corrections with their expected fingerprints and local backups. A stale item stops the atomic operation for reassessment.
- [ ] Verify exactly 18 identities, status Draft for each, preserved Markdown source, matching safe HTML, correct term relationships, resolved article links, and per-item editor links. Re-preview and reapply identical input to confirm zero new posts and unchanged modification timestamps.
- [ ] Compare all published-series protected fields to the backup. Confirm existing published URLs unchanged and duplicate old drafts untouched. Confirm generator queries still exclude every new ID; do not run generation into normal public output.
- [ ] Verify retrieval through the portal's normal authenticated user flow without manufacturing tokens. If a user login is required, request that narrow interaction after the draft work is complete; do not expose passwords or JWTs in reports.
- [ ] Finish with the 18 draft IDs/editor links, metadata before/after report, testing evidence, and instructions: review draft, Publish, run generator, manually upload public output. State no scheduling or public-site deployment occurred.

## References Checked During Planning

- [Mistune renderers](https://mistune.lepture.com/en/latest/renderers.html): HTML and Markdown renderers; plugin Markdown rendering needs explicit support.
- [nh3 sanitizer](https://nh3.readthedocs.io/en/latest/): allowlisted HTML attributes and URL schemes.
- [SQLAlchemy transaction ownership](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html).
- [MySQL advisory locks](https://dev.mysql.com/doc/refman/8.4/en/locking-functions.html): connection-scoped locking; transaction completion is not lock release.

## Representative Test Assertions

These examples belong in the owning tasks' test steps. Database/API tests use
Task 2's disposable fixture; names below denote values returned by the production
functions or HTTP calls, never a mock's own return-value assertion.

```python
# Task 1: source extraction and preservation of rendered semantic structure.
assert extract_document("# Title\n\nBody").body == "Body"
assert "<table>" in render_markdown("| A | B |\n| --- | --- |\n| 1 | 2 |").html
assert "language-python" in render_markdown("```python\nprint('<x>')\n```").html

# Task 2: reopen the real persisted row after committing/reloading.
assert reopened.markdown_source == submitted_source
assert reopened.post_content == render_markdown(submitted_source).html
assert updated_category_ids == original_category_ids  # after a tags-only write
assert draft_term_count == 0
assert published_term_count == 1

# Task 4: read source, not just generated HTML, after link resolution.
assert "https://example.test/blog/archives/42" in resolved.source
assert "`[example](./other.md)`" in resolved.source
assert resolved.draft_dependencies == ["other.md"]

# Task 5: count persisted rows from a fresh session after both operations.
assert second_import_ids == first_import_ids
assert row_count_after_reimport == row_count_after_first_import
assert row_count_after_forced_failure == row_count_before_failed_import
assert stale_apply_http_response.status_code == 409

# Task 7: metadata correction does not modify these protected fields.
assert after.post_content == before.post_content
assert after.post_date == before.post_date
assert after.post_modified == before.post_modified
assert after.post_status == before.post_status
```

```typescript
// Task 3: observe the actual PostEditor request at the HTTP test boundary.
expect(publishRequest.post_status).toBe('publish')
expect(draftRequest.post_status).toBe('draft')
expect(screen.getByRole('textbox', { name: 'Markdown source' })).toHaveValue(source)
// Task 6: a conflict cannot be applied through the UI.
expect(screen.getByRole('button', { name: 'Import drafts' })).toBeDisabled()
```

## Plan Self-Review

- Spec coverage: authoring/preview (1–3), transactional persistence/taxonomy (2), links (4), importer/concurrency (5), reusable UI/CLI (6), editorial adaptation/metadata (7), test/review/local portal rollout (8), draft-only live outcome and static-site exclusion (9).
- Review Focus cases each have an owning task/test. Shared service names and request/response types match downstream consumers.
- No product implementation, dependency installation, live draft creation, scheduling, or public deployment is authorized by completion of this planning document alone; execution follows the user's plan review and method selection.
