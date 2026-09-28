"""Independent taxonomy updates and published-post counts."""
from fastapi import HTTPException
from sqlalchemy import func
from app.models import WPPost, WPTermTaxonomy, WPTermRelationship


def validate_terms(db, category_ids, tag_ids):
    for taxonomy, ids in [('category', category_ids), ('post_tag', tag_ids)]:
        if ids is None: continue
        found = db.query(WPTermTaxonomy.term_taxonomy_id).filter(
            WPTermTaxonomy.taxonomy == taxonomy,
            WPTermTaxonomy.term_taxonomy_id.in_(set(ids))).all()
        if {r[0] for r in found} != set(ids):
            raise HTTPException(422, f'Invalid {taxonomy} taxonomy IDs')


def set_terms(db, post, category_ids, tag_ids) -> set[int]:
    validate_terms(db, category_ids, tag_ids)
    affected = set()
    for taxonomy, ids in [('category', category_ids), ('post_tag', tag_ids)]:
        if ids is None: continue
        old = db.query(WPTermRelationship).join(WPTermTaxonomy,
            WPTermTaxonomy.term_taxonomy_id == WPTermRelationship.term_taxonomy_id).filter(
            WPTermRelationship.object_id == post.ID, WPTermTaxonomy.taxonomy == taxonomy).all()
        old_ids = {r.term_taxonomy_id for r in old}
        wanted = set(ids)
        affected.update(old_ids | wanted)
        for row in old:
            if row.term_taxonomy_id not in wanted: db.delete(row)
        for tid in wanted - old_ids:
            db.add(WPTermRelationship(object_id=post.ID, term_taxonomy_id=tid))
    db.flush()
    db.expire(post, ['term_relationships'])
    return affected


def assigned_term_ids(db, post_id):
    return {r[0] for r in db.query(WPTermRelationship.term_taxonomy_id).filter_by(object_id=post_id).all()}


def recount_terms(db, taxonomy_ids: set[int]) -> None:
    db.flush()
    for tid in sorted(taxonomy_ids):
        tt = db.query(WPTermTaxonomy).filter_by(term_taxonomy_id=tid).with_for_update().first()
        if not tt or tt.taxonomy not in ('category', 'post_tag'): continue
        tt.count = db.query(func.count(func.distinct(WPPost.ID))).join(
            WPTermRelationship, WPTermRelationship.object_id == WPPost.ID).filter(
            WPTermRelationship.term_taxonomy_id == tid, WPPost.post_status == 'publish',
            WPPost.post_type == 'post').scalar()
    db.flush()
