"""
Shared helpers for post CRUD (used by both /posts and /pages routers).
"""
import re
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models.post import WPPost, WPPostMeta
from app.models.term import WPTermTaxonomy, WPTermRelationship
from app.models.user import WPUser
from app.schemas.post import PostCreate, PostUpdate, PostOut, PostDetailOut, TermOut, AuthorOut


def _slugify(text: str) -> str:
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_-]+", "-", slug)
    return slug[:200]


def _ensure_unique_slug(db: Session, slug: str, post_type: str, exclude_id: int = 0) -> str:
    base = slug or "post"
    candidate = base
    n = 1
    while True:
        q = db.query(WPPost).filter(
            WPPost.post_name == candidate,
            WPPost.post_type == post_type,
        )
        if exclude_id:
            q = q.filter(WPPost.ID != exclude_id)
        if not q.first():
            return candidate
        candidate = f"{base}-{n}"
        n += 1


def _get_term_taxs(db: Session, ids: List[int], taxonomy: str) -> List[WPTermTaxonomy]:
    return (
        db.query(WPTermTaxonomy)
        .filter(
            WPTermTaxonomy.term_taxonomy_id.in_(ids),
            WPTermTaxonomy.taxonomy == taxonomy,
        )
        .all()
    )


def _get_postmeta(db: Session, post_id: int, key: str) -> Optional[str]:
    m = (
        db.query(WPPostMeta)
        .filter(WPPostMeta.post_id == post_id, WPPostMeta.meta_key == key)
        .first()
    )
    return m.meta_value if m else None


def _set_postmeta(db: Session, post_id: int, key: str, value: str) -> None:
    m = (
        db.query(WPPostMeta)
        .filter(WPPostMeta.post_id == post_id, WPPostMeta.meta_key == key)
        .first()
    )
    if m:
        m.meta_value = value
    else:
        db.add(WPPostMeta(post_id=post_id, meta_key=key, meta_value=value))


def _build_post_out(post: WPPost, db: Session) -> PostOut:
    categories: List[TermOut] = []
    tags: List[TermOut] = []
    featured_image_url: Optional[str] = None
    featured_image_id: Optional[int] = None

    # Rebuild term lists
    for rel in post.term_relationships:
        tt = rel.term_taxonomy
        if tt is None:
            continue
        term = tt.term
        tobj = TermOut(
            term_id=term.term_id,
            name=term.name,
            slug=term.slug,
            taxonomy=tt.taxonomy,
            description=tt.description,
            parent=tt.parent,
            count=tt.count,
            term_taxonomy_id=tt.term_taxonomy_id,
        )
        if tt.taxonomy == "category":
            categories.append(tobj)
        elif tt.taxonomy == "post_tag":
            tags.append(tobj)

    # Thumbnail
    thumb_id_str = _get_postmeta(db, post.ID, "_thumbnail_id")
    if thumb_id_str:
        try:
            thumb_id = int(thumb_id_str)
            featured_image_id = thumb_id
            thumb_post = db.query(WPPost).filter(WPPost.ID == thumb_id).first()
            if thumb_post:
                featured_image_url = thumb_post.guid
        except (ValueError, TypeError):
            pass

    author_out = None
    if post.author:
        author_out = AuthorOut(
            ID=post.author.ID,
            display_name=post.author.display_name,
            user_login=post.author.user_login,
        )

    return PostOut(
        ID=post.ID,
        post_author=post.post_author,
        author=author_out,
        post_title=post.post_title,
        post_content=post.post_content,
        post_excerpt=post.post_excerpt,
        post_status=post.post_status,
        post_name=post.post_name,
        post_type=post.post_type,
        post_date=post.post_date,
        post_modified=post.post_modified,
        comment_status=post.comment_status,
        ping_status=post.ping_status,
        post_password=post.post_password,
        menu_order=post.menu_order,
        categories=categories,
        tags=tags,
        featured_image_url=featured_image_url,
        featured_image_id=featured_image_id,
        comment_count=post.comment_count,
    )


def _build_post_detail(post, db):
    from app.services.post_content import read_content
    state = read_content(db, post)
    return PostDetailOut(**_build_post_out(post, db).model_dump(),
        content_format=state.content_format, markdown_source=state.markdown_source)


def stage_create_post(db, data, author_id, post_type="post"):
    from app.services.post_content import apply_content
    from app.services.post_terms import validate_terms, set_terms, recount_terms
    validate_terms(db, data.category_ids, data.tag_ids)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    post_date, post_date_gmt = (now, now)
    if data.post_date is not None:
        from app.services.post_dates import local_and_gmt_dates
        post_date, post_date_gmt = local_and_gmt_dates(db, data.post_date)
    post = WPPost(post_author=author_id, post_date=post_date, post_date_gmt=post_date_gmt,
        post_modified=now, post_modified_gmt=now, post_title=data.post_title,
        post_content="", post_excerpt=data.post_excerpt, post_status=data.post_status,
        post_name=_ensure_unique_slug(db, data.post_name or _slugify(data.post_title), post_type),
        comment_status=data.comment_status, ping_status=data.ping_status,
        post_password=data.post_password, menu_order=data.menu_order, post_type=post_type,
        guid="")
    db.add(post); db.flush()
    post.guid = f"{settings.SITE_URL}/?p={post.ID}"
    apply_content(db, post, data)
    affected = set_terms(db, post, data.category_ids, data.tag_ids)
    recount_terms(db, affected)
    if data.featured_image_id is not None:
        _set_postmeta(db, post.ID, "_thumbnail_id", str(data.featured_image_id))
    db.flush()
    return post


def stage_update_post(db, post, data):
    from app.services.post_content import apply_content, set_meta
    from app.services.post_terms import validate_terms, set_terms, recount_terms, assigned_term_ids
    post = db.query(WPPost).filter_by(ID=post.ID).with_for_update().populate_existing().one()
    validate_terms(db, data.category_ids, data.tag_ids)
    affected = assigned_term_ids(db, post.ID)
    apply_content(db, post, data)
    for key in ("post_title", "post_excerpt", "post_status", "comment_status", "ping_status", "post_password", "menu_order"):
        if getattr(data, key) is not None: setattr(post, key, getattr(data, key))
    if data.post_date is not None:
        from app.services.post_dates import local_and_gmt_dates
        post.post_date, post.post_date_gmt = local_and_gmt_dates(db, data.post_date)
    if data.post_name is not None:
        post.post_name = _ensure_unique_slug(db, data.post_name, post.post_type, post.ID)
    post.post_modified = datetime.now(timezone.utc).replace(tzinfo=None)
    post.post_modified_gmt = post.post_modified
    affected |= set_terms(db, post, data.category_ids, data.tag_ids)
    recount_terms(db, affected)
    if "featured_image_id" in data.model_fields_set:
        set_meta(db, post.ID, "_thumbnail_id", str(data.featured_image_id) if data.featured_image_id else None)
    db.flush()
    return post


def create_post(db, data, author_id, post_type="post"):
    try:
        post = stage_create_post(db, data, author_id, post_type)
        db.commit(); db.refresh(post)
        return _build_post_detail(post, db)
    except Exception:
        db.rollback()
        raise


def update_post(db, post, data):
    try:
        post = stage_update_post(db, post, data)
        db.commit(); db.refresh(post)
        return _build_post_detail(post, db)
    except Exception:
        db.rollback()
        raise


def delete_post(db, post):
    from app.services.post_terms import assigned_term_ids, recount_terms
    affected = assigned_term_ids(db, post.ID)
    db.delete(post); db.flush()
    recount_terms(db, affected)
    db.commit()
