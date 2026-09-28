from fastapi import APIRouter, Depends
from app.dependencies import require_editor
from app.models.user import WPUser
from app.schemas.markdown import MarkdownPreviewRequest, MarkdownPreview
from app.services.markdown import render_markdown

router = APIRouter(prefix='/markdown', tags=['markdown'])

@router.post('/preview', response_model=MarkdownPreview)
def preview(data: MarkdownPreviewRequest, author: WPUser = Depends(require_editor)):
    result = render_markdown(data.markdown_source)
    return MarkdownPreview(html=result.html, heading_ids=list(result.heading_ids))

from sqlalchemy.orm import Session
from app.database import get_db, SessionLocal
from app.schemas.markdown import ImportRequest, ImportPreview, ImportApplyRequest, ImportResult
from app.services.markdown_import import preview_import, apply_import

@router.post('/import/preview', response_model=ImportPreview)
def preview_batch(data: ImportRequest, db: Session = Depends(get_db), author: WPUser = Depends(require_editor)):
    return preview_import(db, data, author)

@router.post('/import/apply', response_model=ImportResult)
def apply_batch(data: ImportApplyRequest, author: WPUser = Depends(require_editor)):
    return apply_import(data.request, author.ID, data.preview_hash, SessionLocal)
