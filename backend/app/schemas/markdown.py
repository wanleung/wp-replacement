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

from typing import Literal
from pydantic import ConfigDict, Field, model_validator
import re

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')

class ImportItem(StrictModel):
    filename: str
    markdown_source: str
    title: str | None = None
    excerpt: str = ''
    slug: str | None = None
    category_ids: list[int] = Field(default_factory=list)
    tag_ids: list[int] = Field(default_factory=list)

    @field_validator('filename')
    @classmethod
    def safe_filename(cls, value):
        if not re.fullmatch(r'[^/\\\x00-\x1f]+\.(?:md|markdown)', value, re.I) or len(value) > 255:
            raise ValueError('Use a Markdown basename, without directory components')
        return value

    @field_validator('markdown_source')
    @classmethod
    def source_limit(cls, value):
        validate_source(value)
        return value

    @field_validator('category_ids', 'tag_ids')
    @classmethod
    def canonical_terms(cls, value):
        if any(v <= 0 for v in value): raise ValueError('Taxonomy IDs must be positive')
        return sorted(set(value))

class ImportRequest(StrictModel):
    namespace: str = Field(pattern=r'^[A-Za-z0-9._-]{1,100}$')
    site: ImportSite
    items: list[ImportItem] = Field(min_length=1, max_length=100)
    published_targets: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode='after')
    def validate_batch(self):
        names = [i.filename for i in self.items]
        if len(set(names)) != len(names): raise ValueError('Duplicate source filenames')
        if set(names) & self.published_targets.keys(): raise ValueError('Imported and published filenames overlap')
        if sum(len(i.markdown_source.encode('utf-8')) for i in self.items) > 10 * 1_048_576:
            raise ValueError('Batch exceeds 10 MiB')
        for name, pid in self.published_targets.items():
            ImportItem.safe_filename(name)
            if pid <= 0: raise ValueError('Published post IDs must be positive')
        return self

class ImportPreviewItem(BaseModel):
    filename: str
    title: str
    slug: str
    action: Literal['create', 'unchanged', 'update-draft', 'conflict']
    post_id: int | None = None
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

class ImportPreview(BaseModel):
    items: list[ImportPreviewItem]
    preview_hash: str

class ImportApplyRequest(StrictModel):
    request: ImportRequest
    preview_hash: str

class ImportResultItem(BaseModel):
    filename: str
    post_id: int
    action: str
    editor_path: str
    canonical_url: str
    draft_dependencies: list[str]

class ImportResult(BaseModel):
    items: list[ImportResultItem]
