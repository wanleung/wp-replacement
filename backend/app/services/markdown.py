"""The shared Markdown renderer for previews, stored posts, and imports."""
from dataclasses import dataclass
from html import unescape
import re
from urllib.parse import urlsplit

import mistune
import nh3

MAX_SOURCE_BYTES = 1_048_576
PLUGINS = ['table', 'strikethrough']

# A paragraph holding nothing but an image — optionally wrapped in a link — is a
# figure, and the image's Markdown title becomes its caption:
#     [![alt](src "caption")](href)
# An image with text around it stays inline, and one with no title stays a plain
# image, so existing posts render exactly as before.
_LONE_IMAGE = re.compile(
    r'^(?:(?P<anchor><a\b[^>]*>)\s*(?P<linked><img\b[^>]*?/?>)\s*</a>'
    r'|(?P<bare><img\b[^>]*?/?>))$'
)
_TITLE_ATTR = re.compile(r'\stitle="([^"]*)"')

@dataclass(frozen=True)
class RenderedMarkdown:
    html: str
    heading_ids: tuple[str, ...]

@dataclass(frozen=True)
class MarkdownDocument:
    title: str | None
    body: str


def validate_source(source: str) -> None:
    if '\x00' in source:
        raise ValueError('Markdown must not contain NUL characters')
    if len(source.encode('utf-8')) > MAX_SOURCE_BYTES:
        raise ValueError('Markdown exceeds the 1 MiB limit')


def extract_document(source: str) -> MarkdownDocument:
    validate_source(source)
    source = source.removeprefix('\ufeff').replace('\r\n', '\n')
    match = re.match(r'^#\s+(.+?)(?:\s+#+)?\s*\n', source + '\n')
    if match:
        return MarkdownDocument(match[1].strip(), source[match.end():].lstrip('\n'))
    return MarkdownDocument(None, source)


class ArticleRenderer(mistune.HTMLRenderer):
    def __init__(self):
        super().__init__(escape=True)
        self.heading_ids: list[str] = []

    def paragraph(self, text: str) -> str:
        match = _LONE_IMAGE.match(text.strip())
        if match:
            img = match['linked'] or match['bare']
            title = _TITLE_ATTR.search(img)
            if title:
                # The title is already HTML-escaped by the image renderer, so it
                # is safe to move verbatim into the caption's text content.
                img = _TITLE_ATTR.sub('', img, count=1)
                media = f"{match['anchor']}{img}</a>" if match['anchor'] else img
                return f'<figure>{media}<figcaption>{title[1]}</figcaption></figure>\n'
        return super().paragraph(text)

    def heading(self, text: str, level: int, **attrs) -> str:
        plain = unescape(re.sub(r'<[^>]*>', '', text))
        base = re.sub(r'[^\w\s-]', '', plain.lower())
        base = re.sub(r'[\s_]+', '-', base).strip('-') or 'section'
        key, n = base, 2
        while key in self.heading_ids:
            key, n = f'{base}-{n}', n + 1
        self.heading_ids.append(key)
        return f'<h{level} id="{key}">{text}</h{level}>\n'


def _attribute(tag: str, attr: str, value: str) -> str | None:
    if attr == 'class':
        return value if tag == 'code' and re.fullmatch(r'language-[\w+-]+', value) else None
    if tag == 'img' and attr == 'src':
        scheme = urlsplit(value).scheme.lower()
        if scheme not in ('http', 'https') and not (value.startswith('/') and not value.startswith('//')):
            return None
    return value


_CLEANER = nh3.Cleaner(
    tags=set('p br hr h1 h2 h3 h4 h5 h6 strong em del blockquote ul ol li pre code a img figure figcaption table thead tbody tr th td'.split()),
    attributes={'a': {'href', 'title'}, 'img': {'src', 'alt', 'title'},
                'code': {'class'}, 'ol': {'start'}, **{f'h{n}': {'id'} for n in range(1, 7)}},
    attribute_filter=_attribute,
    url_schemes={'http', 'https', 'mailto'},
)


def render_markdown(source: str) -> RenderedMarkdown:
    validate_source(source)
    renderer = ArticleRenderer()
    html = mistune.create_markdown(renderer=renderer, plugins=PLUGINS)(source)
    return RenderedMarkdown(_CLEANER.clean(html), tuple(renderer.heading_ids))
