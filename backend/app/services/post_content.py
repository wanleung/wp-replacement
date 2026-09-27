"""Content-mode persistence, shared by single edits and transactional imports."""
from dataclasses import dataclass
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.models.post import WPPost, WPPostMeta
from app.services.markdown import render_markdown

FORMAT_KEY = '_wpr_content_format'
SOURCE_KEY = '_wpr_markdown_source'

@dataclass(frozen=True)
class ContentState:
    content_format: str
    markdown_source: str | None


def get_meta(db: Session, post_id: int, key: str) -> str | None:
    row = db.query(WPPostMeta).filter_by(post_id=post_id, meta_key=key).first()
    return row.meta_value if row else None


def set_meta(db: Session, post_id: int, key: str, value: str | None) -> None:
    rows = db.query(WPPostMeta).filter_by(post_id=post_id, meta_key=key).all()
    if value is None:
        for row in rows: db.delete(row)
    elif rows:
        rows[0].meta_value = value
        for row in rows[1:]: db.delete(row)
    else:
        db.add(WPPostMeta(post_id=post_id, meta_key=key, meta_value=value))
    db.flush()


def read_content(db: Session, post: WPPost) -> ContentState:
    if get_meta(db, post.ID, FORMAT_KEY) == 'markdown':
        return ContentState('markdown', get_meta(db, post.ID, SOURCE_KEY) or '')
    return ContentState('html', None)


def apply_content(db: Session, post: WPPost, data) -> None:
    fields = data.model_fields_set
    current = read_content(db, post)
    fmt = data.content_format or current.content_format
    has_source = 'markdown_source' in fields and data.markdown_source is not None
    has_html = 'post_content' in fields and data.post_content is not None
    if has_source and fmt != 'markdown':
        raise HTTPException(422, 'markdown_source requires content_format=markdown')
    if fmt == 'markdown':
        if has_html and not has_source:
            raise HTTPException(409, 'This post uses Markdown. Send markdown_source or explicitly convert to HTML.')
        if not has_source:
            if current.content_format != 'markdown':
                raise HTTPException(422, 'Markdown mode requires markdown_source')
            return
        try:
            rendered = render_markdown(data.markdown_source)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        post.post_content = rendered.html
        set_meta(db, post.ID, FORMAT_KEY, 'markdown')
        set_meta(db, post.ID, SOURCE_KEY, data.markdown_source)
    else:
        if current.content_format == 'markdown' and not has_html:
            raise HTTPException(422, 'Converting to HTML requires post_content')
        if has_html: post.post_content = data.post_content
        set_meta(db, post.ID, FORMAT_KEY, None)
        set_meta(db, post.ID, SOURCE_KEY, None)
