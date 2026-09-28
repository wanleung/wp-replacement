"""Resolve collection links in parsed Markdown, never in code examples."""
from dataclasses import dataclass
import re
import string
from urllib.parse import urlsplit, unquote, quote
import mistune
from mistune.renderers.markdown import MarkdownRenderer
from app.services.markdown import PLUGINS, render_markdown, validate_source

@dataclass(frozen=True)
class LinkTarget:
    post_id: int
    url: str
    heading_ids: tuple[str, ...]
    published: bool

@dataclass(frozen=True)
class ResolvedDocument:
    source: str
    html: str
    draft_dependencies: list[str]


class SourceRenderer(MarkdownRenderer):
    def text(self, token, state):
        # AST text has already lost source escapes; retain its literal semantics.
        return re.sub("([" + re.escape(string.punctuation) + "])", r"\\\1", token["raw"])

    def strikethrough(self, token, state):
        return '~~' + self.render_children(token, state) + '~~'

    def table(self, token, state):
        head, body = token['children']
        def row(cells):
            return '| ' + ' | '.join(re.sub(r'(?<!\\)\|', r'\\|', self.render_children(cell, state)) for cell in cells) + ' |\n'
        align = {None: '---', 'left': ':---', 'right': '---:', 'center': ':---:'}
        result = row(head['children'])
        result += '| ' + ' | '.join(align[c['attrs'].get('align')] for c in head['children']) + ' |\n'
        for item in body['children']: result += row(item['children'])
        return result + '\n'


def canonical_post_url(site, post) -> str:
    structure = site.permalink_structure
    if set(re.findall(r'%[a-z_]+%', structure)) - {'%post_id%', '%postname%'}:
        raise ValueError('Unsupported permalink tokens; use %post_id% or %postname%')
    if not structure.startswith('/') or not any(k in structure for k in ('%post_id%', '%postname%')):
        raise ValueError('A permalink must begin with / and contain %post_id% or %postname%')
    path = structure.replace('%post_id%', str(post.ID)).replace('%postname%', quote(post.post_name, safe='%-'))
    return site.base_url.rstrip('/') + '/' + path.strip('/')


def resolve_document_links(source: str, source_filename: str, targets: dict[str, LinkTarget]) -> ResolvedDocument:
    validate_source(source)
    parser = mistune.create_markdown(renderer=None, plugins=PLUGINS)
    tokens, state = parser.parse(source)
    dependencies = set()
    def visit(items):
        for token in items:
            if token['type'] in ('link', 'image'):
                url = token['attrs']['url']
                parts = urlsplit(url)
                if parts.scheme or parts.netloc:
                    if parts.scheme not in ('http', 'https', 'mailto') or (token['type'] == 'image' and parts.scheme == 'mailto'):
                        raise ValueError(f'Unsupported URL: {url}')
                else:
                    path = unquote(parts.path)
                    if path.startswith('./'): path = path[2:]
                    is_markdown = path.lower().endswith(('.md', '.markdown'))
                    if path and not path.startswith('/'):
                        if token['type'] == 'image' or not is_markdown or '/' in path or '\\' in path:
                            raise ValueError(f'Unresolved local asset or path: {url}')
                        if parts.query: raise ValueError(f'Query on local Markdown link: {url}')
                        if path not in targets: raise ValueError(f'Unknown article: {path}')
                        target = targets[path]
                        if parts.fragment and unquote(parts.fragment) not in target.heading_ids:
                            raise ValueError(f'Unknown heading: {url}')
                        token['attrs']['url'] = target.url + ('#' + parts.fragment if parts.fragment else '')
                        if not target.published and path != source_filename: dependencies.add(path)
                        # Reference links become explicit; old definitions are removed below.
                        token.pop('label', None); token.pop('ref', None)
                    elif is_markdown:
                        raise ValueError(f'Absolute local Markdown path is unsupported: {url}')
                    elif not path and parts.fragment:
                        if source_filename not in targets or unquote(parts.fragment) not in targets[source_filename].heading_ids:
                            raise ValueError(f'Unknown heading: {url}')
            if 'children' in token: visit(token['children'])
    visit(tokens)
    # Render all reference links explicitly, including unchanged external links.
    def inline_references(items):
        for token in items:
            if token['type'] in ('link', 'image'):
                token.pop('label', None); token.pop('ref', None)
            inline_references(token.get('children', []))
    inline_references(tokens)
    state.env['ref_links'] = {}
    rewritten = SourceRenderer()(tokens, state)
    rendered = render_markdown(rewritten)
    return ResolvedDocument(rewritten, rendered.html, sorted(dependencies))
