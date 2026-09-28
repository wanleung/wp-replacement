# Markdown authoring and import

## Write or import one article

Open Posts → New Post, choose Markdown, and type or paste source. Import .md
accepts a UTF-8 `.md` or `.markdown` file up to 1 MiB. The first heading supplies
the title only for a new empty post. Replacing nonempty content requires confirmation.

Preview is rendered by the backend using the same rules as saving. Tables, fenced
code, headings, lists, links, images, and strikethrough are supported. Raw HTML is
escaped; scripts and unsafe URL schemes do not execute. There is no front-matter
publication control, embedded JavaScript, Mermaid rendering, or local-image upload
in the Markdown importer. Upload images through Media and use their URLs.

Saving retains Markdown in WordPress post metadata and safe HTML in post_content.
Reopening the post restores Markdown. Existing rich-text articles remain rich text.
Converting Markdown to rich text is explicit and can lose tables or other formatting
unsupported by the rich editor. Markdown source is discarded only when that
conversion is saved. Back up source if you need to reverse it later.

Save Draft never publishes. Publish publishes a draft; Update updates a published
post; Save Private retains private status. No scheduling is installed.

## Import a collection

Use Posts → Import Markdown. Enter a stable collection name and the public site URL
and permalink pattern. Select up to 100 files (10 MiB total), review titles/slugs
and excerpts, and choose categories/tags. The browser applies those taxonomy choices
to the whole batch; use a manifest for different assignments per article.

For links to existing published articles, provide a JSON map from Markdown filenames
to post IDs. Relative links to selected files are resolved automatically, including
fragments. Unknown article links, missing anchors, and unsupported local assets block
import. Code samples are not rewritten. Supported permalink tokens are `%post_id%`
and `%postname%`; unsupported patterns are rejected explicitly.

Click Preview import and resolve any conflicts, then Import drafts. The report links
to each draft editor. A link to another draft will become public only after both
articles are published and the static site rebuilt/deployed.

Reuse the **same collection name and filenames** when reimporting:

- Identical input is unchanged.
- Changed input can update an unedited imported draft.
- Manual edits, published/private/pending/trashed posts, and title/slug collisions
  require review; the importer will not overwrite them.
- To resolve manual-edit conflicts, edit the existing draft directly. There is no
  force-overwrite option; do not invent a new collection name to bypass protection.
- A failed batch rolls back together. If the connection drops, preview again to
  check whether it committed before retrying.

## Local management command

The command runs inside the trusted backend environment, with its configured database
and an explicit existing editor/administrator author. It does not require manufacturing
a login token. Keep manifests and reports in ignored `local-publishing/` or another
private local folder. Do not place manuscripts or credentials in the public code repo.

Example manifest (source paths are relative to this manifest):

```json
{
  "namespace": "my-articles",
  "site": {"base_url": "https://example.com", "permalink_structure": "/blog/archives/%post_id%"},
  "published_targets": {"introduction.md": 123},
  "items": [{"source_file": "articles/example.md", "filename": "example.md", "title": "Example article", "excerpt": "An introduction.", "slug": "example-article", "category_ids": [], "tag_ids": []}]
}
```

From the backend directory, with configuration loaded:

```bash
python -m app.commands.import_markdown --manifest /private/manifest.json --author-id 1 --preview --report /private/preview.json
python -m app.commands.import_markdown --manifest /private/manifest.json --author-id 1 --apply --expected-preview-hash HASH_FROM_PREVIEW --report /private/result.json
```

Both modes are explicit. Review the preview before applying. Apply revalidates the
input and current database state. Reports use owner-only file permissions and include
post IDs/actions, not article bodies or credentials.

## Publish to a static site

Review each draft, then Publish in the portal. Run your wordpress-offline generator
and manually upload its output as usual. Saving a draft, or publishing in the portal,
does not itself deploy the static website.

The existing generator includes only `publish` records. It does not have a date cutoff;
setting a future date on a published record is not scheduling. Drafts and `future`
records are excluded. A later scheduler would need timezone-aware dates, due-post
promotion, generation, and deployment. The current database's UTC+8 setting should be
reviewed before adding scheduling.

## Development verification

Use Python 3.12, Node 22, and PHP CLI (for existing password interoperability tests).
Install backend requirements-dev.txt and frontend lockfile dependencies.

```bash
docker compose -p wpr-markdown-tests -f compose.test.yml up -d --wait
WP_TEST_DB_URL='mysql+pymysql://root:wpr-test-only@127.0.0.1:13316/wpr_test_markdown' PYTHONPATH=backend python -m unittest discover -s backend/tests -v
cd frontend
npm test
npm run build
```

The test database is disposable, uses tmpfs, and has no production data mounts.
The fixture refuses a database without a `wpr_test_` name or the configured application
database URL. Never configure that variable with a real WordPress database.

For a reviewed correction of existing published slugs or taxonomy assignments,
use `python -m app.commands.update_post_metadata --manifest corrections.json
--author-id 1 --preview --report preview.json`, then the same command with
`--apply --backup before.json --report applied.json`. The manifest contains
`changes`, each with `post_id`, `expected_fingerprint` from
`post_fingerprint`, and only the `slug`, `category_ids`, or `tag_ids` being
changed. A stale fingerprint stops the batch. This command preserves article
content, title, author, status, and all date fields. Keep manifests and reports
under ignored `local-publishing/`.
