# Markdown authoring and draft import

Date: 2026-09-27
Status: Proposed design for written review; conversational approach approved.

## Outcome and scope

Wanleung wants to write and revise Markdown in wp-replacement, import the 18
unpublished AI Software House articles, and review/publish them manually.
WordPress remains the content database; wordpress-offline continues generating
HTML from it. Existing published article bodies must be preserved.

This delivery includes:

- Markdown source editing, file import, rendered preview, and source retention.
- A reusable, preview-first batch import that creates drafts and avoids duplicates.
- Editorial adaptation of the 18 English source articles for wanleung.com.
- A reviewed cleanup of published-series post slugs and tag assignments.
- Tests, operating instructions, and a local import report with actual post IDs.

Scheduling, cron installation, automatic public-site deployment, translation,
and changes to existing published article bodies are outside this delivery.
Do not change publication dates or publish any of the 18 imported articles.
The source Markdown files in ai-sf-blog remain unchanged; adaptations are stored
in the imported drafts and a local import manifest.

## Current system and constraints

- PostEditor currently edits HTML through Tiptap. Its extension set does not
  include tables, so routing imported table HTML through it can lose content.
- Post/page CRUD shares `_post_helpers.py`. WordPress `wp_postmeta` is already
  mapped and available for storing editor metadata without a schema migration.
- wordpress-offline emits `post.content` as HTML. Its queries include only
  `post_status='publish'`, but have no publication-date cutoff.
- wp-replacement currently provides neither a publication-date input nor a
  scheduled-publishing worker. A future date alone is not a scheduling mechanism.
- The current WordPress permalink is `/blog/archives/%post_id%`. Correcting a
  post slug does not change this site's article URL. Tag archive URLs are separate;
  this work changes post/tag assignments, not shared tag slugs.
- The database currently has a fixed UTC+8 offset and no named timezone.
- Existing published series posts correspond to source numbers 00–12, 16, and 25.
  Old duplicate drafts for 01–08 are not the published targets and remain untouched.
- Existing local README differences, missing LICENSE, ignored Docker override,
  credentials, uploads, and generated frontend files are unrelated to this change.

## Chosen approach

Retain Markdown as editor source in post metadata and render HTML on the server
into `post_content`. This keeps the existing database and generator compatible
while making subsequent Markdown editing reliable.

A one-way Markdown-to-HTML import would lose the original authoring format and
risk table loss in the current rich editor. Storing Markdown directly in
`post_content` would require changing every renderer, including the generator.
Neither alternative meets the intended workflow as well.

## Authoring experience

The post/page editor offers Rich text and Markdown authoring modes. Existing
HTML posts open in Rich text; saved Markdown posts open in Markdown. The Markdown
mode offers a source textarea, an Import .md action, and a rendered preview.
The existing title, excerpt, slug, category, tags, and image controls remain.

A single-file import accepts UTF-8 `.md`/`.markdown` files up to 1 MiB, or pasted
text. For a new empty post, an initial level-one heading can populate the title
and is removed from the body to avoid duplicate titles. Replacing nonempty content
requires a confirmation within the editor. Imports never change publication status.
No front-matter fields are interpreted as instructions or publication settings.

Markdown preview and saved HTML use the same backend renderer. Tables, fenced
code blocks with language classes, headings/anchors, lists, emphasis, blockquotes,
links, and images must survive save/reload. Raw HTML is not executed; sanitize the
rendered output with a documented allowlist and safe link/image schemes.
Markdown content never passes through Tiptap merely because a post is opened.

Existing HTML is not silently converted to Markdown. Switching a Markdown post
back to rich text is an explicit one-way conversion with a warning that Markdown
source will be discarded and unsupported rich-editor formatting may be lost.
The conversion is not persisted until the user saves. Unsaved editor changes
receive navigation protection.

Save Draft always saves a draft. The primary action must communicate and apply
its actual outcome: Publish for a draft/pending post, Update for a published post,
and Save Private for private content. This fixes the current mismatch where the
button can say Publish while submitting `draft`. This delivery adds no Schedule
button or future-status editing.

## Content storage and API contract

Extend existing post/page payloads with optional `content_format` (`html` or
`markdown`) and `markdown_source` fields. Existing HTML clients remain compatible
for HTML posts; omission of content fields on an update leaves the body unchanged.
Return the stored format and source on single-item retrieval. Lists do not need
the additional source copy.

Use namespaced metadata keys:

- `_wpr_content_format`: `markdown` for Markdown-authored posts.
- `_wpr_markdown_source`: the current source, including resolved site links.
- `_wpr_import_identity`: stable namespace plus source filename for batch imports.
- `_wpr_import_baseline`: source hash and a hash of the last imported editable
  fields, used to detect edits made after an import.

For Markdown writes, the server validates size, renders/sanitizes the source,
and saves source metadata and HTML in the same transaction. Client-provided HTML
is never authoritative when Markdown is selected. Explicit conversion to HTML
removes the source/format metadata. A legacy HTML-body write to a Markdown post
without an explicit conversion is rejected with a clear conflict response.
Metadata-only edits preserve both source and rendered content.

Add an authenticated Markdown preview endpoint that performs no database writes.
It uses the same renderer and content limits as saving. Editor/administrator
permissions apply to all content mutations and imports, as they do today.

## Reusable batch import

Provide a batch-import screen linked from the Posts list, with multiple-file
selection and a preview table showing title, slug, status, and validation issues.
It imports posts only, always as drafts. A manifest-backed management command
supports the initial curated collection and repeatable local bulk workflows,
using the same import service rather than duplicating persistence logic.

The initial command runs inside the trusted backend environment with an explicit
existing author ID, validates that author's editor/administrator capability, and
records it in the import report. It does not synthesize authentication tokens or
change users/passwords. HTTP access continues to require normal authentication.

An import namespace identifies a collection. Each filename within that namespace
is a stable source identity independent of the display title or slug. A preview
checks existing identities and returns create, unchanged, update-draft, or conflict.
For the UI, retain a clear collection name so selecting the same collection on a
later import does not silently create a different namespace.

Rules:

1. Identical reimports are no-ops. Reimports cannot publish or demote a post.
2. Changed sources may update only previously imported drafts whose current
   editable fields still match the stored import baseline. Manual edits produce
   a conflict requiring explicit resolution; they are not overwritten.
3. A source identity attached to a published/private/pending/trashed post produces
   a conflict. Title/slug similarity to an existing article is surfaced for
   review and is never treated as authorization to overwrite it.
4. Explicit duplicate source identities, malformed files, oversized batches,
   unsupported local assets, or unresolved internal links block the batch.
5. Limit batches to 100 files and 10 MiB total. Validate all items before writes.
6. Revalidate at apply time. Serialize apply operations for the same namespace
   with a MySQL advisory lock; complete each batch in one transaction, rolling
   back on failure. This prevents concurrent duplicate imports without changing
   the legacy WordPress schema. Abort if the lock cannot be acquired.
7. Flush newly created draft rows to obtain IDs, resolve intra-batch links, then
   save all rendered bodies and import baselines before committing.
8. Return per-file post IDs and editor links. Save an operation report locally;
   it contains no credentials and is not committed to the public code repository.

Refactor existing CRUD internals only as necessary to share content handling and
allow the importer to own its transaction. Existing single-post endpoints still
commit normally. Tests must catch partial commits on failed imports.

## Article adaptation and link handling

Import exactly source numbers 13, 14, 15, 17–24, and 26–32 from ai-sf-blog. Use
current Markdown, not the incomplete or older exported HTML. Keep the substantive
claims, examples, code, and corrections; improve titles/excerpts and remove
platform-specific or misleading sequence/navigation framing where appropriate.
Do not invent translations, facts, publication history, or technical results.

Maintain an explicit file-to-post-ID mapping for existing published articles:

| Source | Published ID | Source | Published ID |
| --- | ---: | --- | ---: |
| 00 | 1863 | 08 | 1881 |
| 01 | 1874 | 09 | 1882 |
| 02 | 1875 | 10 | 1883 |
| 03 | 1876 | 11 | 1885 |
| 04 | 1877 | 12 | 1886 |
| 05 | 1878 | 16 | 1887 |
| 06 | 1879 | 25 | 1889 |
| 07 | 1880 | | |

Revalidate these targets against the database before applying. Existing links
must point to the actual published article, including Post 25's published title
“The 21-Line Rule, Twenty Years Later,” rather than assuming draft titles/order.
For imported posts, resolve links after ID allocation. Rewrite parsed Markdown
link destinations, never text inside code samples. Preserve valid anchors and
validate anchors against target headings; flag mismatches for editorial resolution.
The resolver uses explicit site base URL/permalink configuration, not a hardcoded
wanleung.com URL in reusable rendering code.

New drafts can link to other new drafts using their future canonical URLs.
The import report flags these dependencies: those public links will not resolve
until both posts are published and the site is rebuilt/deployed. Remove misleading
Previous/Next claims that imply the site's publication sequence. Source numbers
remain internal import identities rather than mandatory public article numbering.

Use the existing Computer category. Choose relevant tags per article from existing
terms, avoiding the automatic assignment of every generic tag to every post.
The local editorial manifest contains the final title, excerpt, slug, taxonomy
IDs, link decisions, and source identity for every article and is reviewable
before importing. Manuscript bodies are not added to the public wp-replacement repo.

## Existing published-post metadata cleanup

Prepare a before/after report covering only the published series IDs above.
Preserve bodies, titles, IDs, authors, dates, and publication statuses. Correct
clearly poor post slugs (particularly ID 1887's `post`) and redundant tag assignments.
Do not merge/delete shared taxonomy terms or rename their slugs. Existing `-1`
post slugs that collide with older draft slugs are not forcibly reassigned.

Apply only the report's explicit metadata changes, with a local backup of prior
values. Category-only updates must preserve tags, and tag-only updates must
preserve categories; the current helper does not guarantee this and needs a
scoped correction. Recalculate affected taxonomy counts from published posts
rather than counting the new drafts as published articles.

## Static-site compatibility and scheduling boundary

No generator product-code changes are required for this delivery. Verify that
rendered tables and code blocks work with the existing templates/CSS. Generate a
review copy into an isolated temporary output directory if needed; do not replace
the user's normal `public` directory or deploy anything.

Drafts remain excluded from the real site's generated posts, archives, feed, and
sitemap. An isolated preview can render a draft using the post template without
changing its database status or enabling drafts in the production generator.

A later scheduling feature would need explicit timezone-aware dates, `future`
status, a command that promotes only due scheduled posts, and a generator date
cutoff. Cron can call that command and then rebuild. Manual deployment would still
control public visibility. No cron entry or automatic publication is installed now.

## Verification and operational completion

Automated checks cover:

- Rendering tables, fenced code, Unicode, anchors, links, and unsafe input.
- Source/HTML consistency, save/reopen, explicit mode conversion, legacy HTML
  behavior, metadata-only updates, and correct Save Draft/Publish actions.
- Auth/permission failures, per-file and batch limits, and malformed inputs.
- Idempotent imports, safe reimports, manual-edit conflicts, protected published
  posts, concurrent same-namespace imports, link resolution, and atomic rollback.
- Independent category/tag updates and published-only counts for affected terms.

Run the backend suite, frontend production build, and focused UI checks. Exercise
transaction and locking behavior against an isolated MySQL test database, not the
live WordPress data. Existing unrelated warnings/failures must be reported clearly.

Before the live import, snapshot affected metadata and capture published-series
body hashes. After the import verify exactly 18 selected source identities exist
as drafts, each has source plus matching rendered HTML, there are no unresolved
`.md` links, rerunning produces no duplicates, and published bodies/statuses/dates
remain unchanged. Verify API retrieval and draft editor/preview rendering.

Rebuild/restart the local wp-replacement services when the tested change is ready
so the user can use the new interface. Preserve the ignored local Compose network
settings. This updates the portal, not the public static site. Finish with draft
IDs/editor links, the metadata cleanup report, test results, and manual publishing
instructions. Do not push new feature commits without authorization for that step.
