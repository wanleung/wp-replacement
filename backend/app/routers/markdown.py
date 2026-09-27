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
