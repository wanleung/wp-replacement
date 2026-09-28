"""Preview-first collection imports. One connection, one advisory lock, one commit."""
import hashlib
import json
from html.parser import HTMLParser
from types import SimpleNamespace
from fastapi import HTTPException
from sqlalchemy import text, or_
from sqlalchemy.orm import Session
from app.models import WPPost, WPPostMeta, WPUser, WPTermRelationship, WPTermTaxonomy
from app.schemas.post import PostCreate, PostUpdate
from app.schemas.markdown import ImportPreview, ImportPreviewItem, ImportResult, ImportResultItem
from app.routers._post_helpers import stage_create_post, stage_update_post, _slugify
from app.services.markdown import extract_document, render_markdown
from app.services.post_content import get_meta, set_meta, read_content
from app.services.post_terms import validate_terms
from app.services.import_links import LinkTarget, resolve_document_links, canonical_post_url

IDENTITY_KEY = '_wpr_import_identity'
BASELINE_KEY = '_wpr_import_baseline'


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def identity(namespace: str, filename: str) -> str:
    return json.dumps([namespace, filename], ensure_ascii=False, separators=(',', ':'))


def require_author(author) -> None:
    if not author or not (author.capabilities.get('editor') or author.capabilities.get('administrator')):
        raise HTTPException(403, 'An existing editor or administrator author is required')


def post_fingerprint(db, post) -> str:
    state = read_content(db, post)
    fields = {k: getattr(post, k) for k in ('post_title', 'post_content', 'post_excerpt', 'post_name',
        'post_status', 'post_password', 'comment_status', 'ping_status', 'post_author', 'menu_order')}
    fields.update(content_format=state.content_format, markdown_source=state.markdown_source,
                  featured_image=get_meta(db, post.ID, '_thumbnail_id'))
    terms = db.query(WPTermTaxonomy.taxonomy, WPTermRelationship.term_taxonomy_id).join(
        WPTermRelationship, WPTermRelationship.term_taxonomy_id == WPTermTaxonomy.term_taxonomy_id).filter(
        WPTermRelationship.object_id == post.ID).all()
    fields['terms'] = sorted([list(t) for t in terms])
    return digest(fields)


class _IDs(HTMLParser):
    def __init__(self): super().__init__(); self.ids = []
    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name == 'id' and value: self.ids.append(value)


def _published_targets(db, request):
    result = {}
    fingerprints = {}
    for filename, pid in request.published_targets.items():
        post = db.get(WPPost, pid)
        if not post or post.post_type != 'post' or post.post_status != 'publish':
            raise HTTPException(422, f'{filename} does not identify a published post')
        parser = _IDs(); parser.feed(post.post_content)
        result[filename] = LinkTarget(pid, canonical_post_url(request.site, post), tuple(parser.ids), True)
        fingerprints[filename] = digest([post.post_title, post.post_name, post.post_content, post.post_status])
    return result, fingerprints


def _prepare(db, request, author, lock=False):
    require_author(author)
    try:
        targets, published_state = _published_targets(db, request)
        rows, docs, observed, output = {}, {}, {}, []
        titles, slugs = set(), set()
        for index, item in enumerate(request.items):
            doc = extract_document(item.markdown_source)
            title = item.title if item.title is not None else (doc.title or item.filename.rsplit('.', 1)[0])
            slug = item.slug if item.slug is not None else _slugify(title)
            errors = []
            if not title.strip() or not slug or len(slug) > 200 or '/' in slug or '\\' in slug:
                errors.append('A nonempty title and valid slug (at most 200 characters) are required')
            key = identity(request.namespace, item.filename)
            ids = db.query(WPPostMeta.post_id).filter_by(meta_key=IDENTITY_KEY, meta_value=key).all()
            if len(ids) > 1: errors.append('Duplicate stored source identities require manual review')
            post = None
            if ids:
                query = db.query(WPPost).filter_by(ID=ids[0][0])
                if lock: query = query.with_for_update().populate_existing()
                post = query.first()
                if not post: errors.append('Source identity points to a missing post')
            current = post_fingerprint(db, post) if post else None
            input_hash = digest([item.model_dump(), request.site.model_dump(), request.published_targets])
            action = 'create'
            if post:
                rows[item.filename] = post
                action = 'update-draft'
                try: baseline = json.loads(get_meta(db, post.ID, BASELINE_KEY) or '{}')
                except (ValueError, TypeError): baseline = {}
                if post.post_status != 'draft' or post.post_type != 'post':
                    errors.append('Only previously imported drafts can be updated')
                elif baseline.get('version') != 1 or baseline.get('editable') != current:
                    errors.append('This draft has manual edits; review them before reimporting')
                elif baseline.get('input') == input_hash:
                    action = 'unchanged'
            try: validate_terms(db, item.category_ids, item.tag_ids)
            except HTTPException as exc: errors.append(str(exc.detail))
            collision = db.query(WPPost.ID).filter(WPPost.post_type == 'post',
                or_(WPPost.post_title == title, WPPost.post_name == slug))
            if post: collision = collision.filter(WPPost.ID != post.ID)
            if collision.first() or title.casefold() in titles or slug.casefold() in slugs:
                errors.append('Title or slug collides with another post; choose distinct metadata')
            titles.add(title.casefold()); slugs.add(slug.casefold())
            pid = post.ID if post else -(index + 1)
            url = canonical_post_url(request.site, SimpleNamespace(ID=pid, post_name=slug))
            targets[item.filename] = LinkTarget(pid, url, render_markdown(doc.body).heading_ids, False)
            docs[item.filename] = (doc.body, input_hash)
            observed[item.filename] = [post.ID if post else None, current]
            output.append(ImportPreviewItem(filename=item.filename, title=title, slug=slug,
                action='conflict' if errors else action, post_id=post.ID if post else None, errors=errors))
        for item in output:
            try:
                resolved = resolve_document_links(docs[item.filename][0], item.filename, targets)
                if item.action == 'unchanged' and read_content(db, rows[item.filename]).markdown_source != resolved.source:
                    item.action = 'update-draft'
                if resolved.draft_dependencies:
                    item.warnings.append('Links to drafts: ' + ', '.join(resolved.draft_dependencies))
            except (ValueError, KeyError) as exc:
                item.errors.append(str(exc)); item.action = 'conflict'
        preview_hash = digest([request.model_dump(), observed, published_state])
        return ImportPreview(items=output, preview_hash=preview_hash), rows, docs, targets
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def preview_import(db, request, author):
    return _prepare(db, request, author)[0]


def apply_import(request, author_id, expected_preview_hash, session_factory):
    engine = session_factory.kw['bind']
    lock_name = 'wpr-import:' + hashlib.sha256(request.namespace.encode()).hexdigest()[:48]
    with engine.connect().execution_options(isolation_level='READ COMMITTED') as connection:
        acquired = connection.execute(text('SELECT GET_LOCK(:name, 5)'), {'name': lock_name}).scalar()
        connection.commit()
        if acquired != 1: raise HTTPException(409, 'Another import is running; retry preview shortly')
        try:
            with Session(bind=connection, expire_on_commit=False) as db:
                with db.begin():
                    preview, rows, docs, targets = _prepare(db, request, db.get(WPUser, author_id), lock=True)
                    if preview.preview_hash != expected_preview_hash:
                        raise HTTPException(409, 'Import inputs or existing posts changed; preview again')
                    if any(p.action == 'conflict' for p in preview.items):
                        raise HTTPException(409, {'message': 'Resolve import conflicts first', 'items': [p.model_dump() for p in preview.items]})
                    by_name = {i.filename: i for i in request.items}
                    for planned in preview.items:
                        if planned.action != 'create': continue
                        item = by_name[planned.filename]
                        post = stage_create_post(db, PostCreate(post_title=planned.title, post_name=planned.slug,
                            post_excerpt=item.excerpt, post_status='draft', content_format='markdown', markdown_source='',
                            category_ids=item.category_ids, tag_ids=item.tag_ids), author_id)
                        rows[item.filename] = post
                        old = targets[item.filename]
                        targets[item.filename] = LinkTarget(post.ID, canonical_post_url(request.site, post), old.heading_ids, False)
                    results = []
                    for planned in preview.items:
                        item = by_name[planned.filename]; post = rows[item.filename]
                        resolved = resolve_document_links(docs[item.filename][0], item.filename, targets)
                        if planned.action != 'unchanged':
                            original_dates = (post.post_date, post.post_date_gmt)
                            stage_update_post(db, post, PostUpdate(post_title=planned.title, post_name=planned.slug,
                                post_excerpt=item.excerpt, content_format='markdown', markdown_source=resolved.source,
                                category_ids=item.category_ids, tag_ids=item.tag_ids))
                            post.post_date, post.post_date_gmt = original_dates
                            set_meta(db, post.ID, IDENTITY_KEY, identity(request.namespace, item.filename))
                            set_meta(db, post.ID, BASELINE_KEY, json.dumps({'version': 1, 'input': docs[item.filename][1],
                                'editable': post_fingerprint(db, post)}))
                        results.append(ImportResultItem(filename=item.filename, post_id=post.ID, action=planned.action,
                            editor_path=f'/posts/{post.ID}/edit', canonical_url=canonical_post_url(request.site, post),
                            draft_dependencies=resolved.draft_dependencies))
                    db.flush()
                return ImportResult(items=results)
        finally:
            if not connection.invalidated:
                connection.rollback()
                connection.execute(text('SELECT RELEASE_LOCK(:name)'), {'name': lock_name})
                connection.commit()
