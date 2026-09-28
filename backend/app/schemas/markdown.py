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

from urllib.parse import urlsplit

class ImportSite(BaseModel):
    base_url: str
    permalink_structure: str = '/%postname%/'

    @field_validator('base_url')
    @classmethod
    def safe_base(cls, value):
        parsed = urlsplit(value)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('Use an HTTP(S) site URL without credentials, query, or fragment')
        return value.rstrip('/')
