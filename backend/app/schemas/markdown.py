from pydantic import BaseModel, field_validator
from app.services.markdown import validate_source

class MarkdownPreviewRequest(BaseModel):
    markdown_source: str

    @field_validator('markdown_source')
    @classmethod
    def valid_source(cls, value):
        validate_source(value)
        return value

class MarkdownPreview(BaseModel):
    html: str
    heading_ids: list[str]
