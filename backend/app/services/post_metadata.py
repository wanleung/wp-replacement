"""Explicit published-post metadata corrections, preserving all article fields."""
from pydantic import BaseModel, ConfigDict, Field
from fastapi import HTTPException
from sqlalchemy import update
from app.models import WPPost, WPUser, WPTermRelationship, WPTermTaxonomy
from app.services.markdown_import import require_author, post_fingerprint
from app.services.post_terms import validate_terms, set_terms, recount_terms

class MetadataChange(BaseModel):
    model_config = ConfigDict(extra='forbid')
    post_id: int
    expected_fingerprint: str
    slug: str | None = None
    category_ids: list[int] | None = None
    tag_ids: list[int] | None = None

class MetadataReport(BaseModel):
    items: list[dict] = Field(default_factory=list)


def _state(db, post):
    terms = db.query(WPTermTaxonomy.taxonomy, WPTermRelationship.term_taxonomy_id).join(
        WPTermRelationship, WPTermRelationship.term_taxonomy_id == WPTermTaxonomy.term_taxonomy_id).filter(
        WPTermRelationship.object_id == post.ID).all()
    return {'slug': post.post_name, 'category_ids': sorted(tid for kind,tid in terms if kind=='category'),
        'tag_ids': sorted(tid for kind,tid in terms if kind=='post_tag')}


def _run(changes, author_id, session_factory, apply=False):
    if len({c.post_id for c in changes}) != len(changes):
        raise HTTPException(422, 'Duplicate post IDs')
    with session_factory() as db, db.begin():
        require_author(db.get(WPUser, author_id))
        plans = []
        for change in sorted(changes, key=lambda c:c.post_id):
            post = db.query(WPPost).filter_by(ID=change.post_id).with_for_update().one_or_none()
            if not post or post.post_type != 'post' or post.post_status != 'publish':
                raise HTTPException(422, 'Metadata cleanup requires an existing published post')
            if post_fingerprint(db, post) != change.expected_fingerprint:
                raise HTTPException(409, f'Post {post.ID} changed since metadata review')
            validate_terms(db, change.category_ids, change.tag_ids)
            if change.slug is not None:
                if not change.slug or len(change.slug)>200 or any(c in change.slug for c in '/\\?#\x00'):
                    raise HTTPException(422, 'Invalid post slug')
                if db.query(WPPost.ID).filter(WPPost.post_type=='post',WPPost.post_name==change.slug,WPPost.ID!=post.ID).first():
                    raise HTTPException(409, f'Slug is already used: {change.slug}')
                if any(p[0].slug == change.slug for p in plans):
                    raise HTTPException(409, 'Proposed slugs collide')
            before = _state(db, post)
            after = dict(before)
            for field in ('slug','category_ids','tag_ids'):
                value = getattr(change,field)
                if value is not None: after[field] = sorted(set(value)) if isinstance(value,list) else value
            plans.append((change,post,before,after))
        report=MetadataReport(items=[{'post_id':post.ID,'before':before,'after':after,'expected_fingerprint':change.expected_fingerprint} for change,post,before,after in plans])
        if apply:
            for change,post,before,after in plans:
                affected=set_terms(db,post,change.category_ids,change.tag_ids)
                if change.slug is not None and change.slug != post.post_name:
                    # Explicit values suppress SQLAlchemy's onupdate timestamp.
                    dates={key:getattr(post,key) for key in ('post_date','post_date_gmt','post_modified','post_modified_gmt')}
                    db.execute(update(WPPost).where(WPPost.ID==post.ID).values(post_name=change.slug,**dates))
                recount_terms(db,affected)
        return report


def preview_metadata_changes(changes, author_id, session_factory):
    return _run(changes,author_id,session_factory)


def apply_metadata_changes(changes, author_id, session_factory):
    return _run(changes,author_id,session_factory,apply=True)
