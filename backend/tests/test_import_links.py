import unittest
from types import SimpleNamespace
from app.services.import_links import LinkTarget, resolve_document_links, canonical_post_url
from app.schemas.markdown import ImportSite

class LinkTests(unittest.TestCase):
    def setUp(self):
        self.targets={'a.md':LinkTarget(1,'https://example.test/blog/archives/1',('heading',),False), 'b.md':LinkTarget(42,'https://example.test/blog/archives/42',('target',),True)}

    def test_rewrites_links_not_code(self):
        source='[inline](./b.md#target)\n\n[reference][b]\n\n[b]: b.md\n\n`[code](./b.md)`\n\n```text\n[code](./b.md)\n```'
        result=resolve_document_links(source,'a.md',self.targets)
        self.assertIn('https://example.test/blog/archives/42#target',result.source)
        self.assertIn('`[code](./b.md)`',result.source)
        self.assertIn('[code](./b.md)\n',result.source)
        self.assertNotIn('href="./b.md',result.html)

    def test_tables_strikethrough_and_draft_dependencies(self):
        source='| A | B |\n| --- | --- |\n| [draft](a.md) | ~~old~~ |'
        result=resolve_document_links(source,'b.md',self.targets)
        self.assertIn('<table>',result.html);self.assertIn('<del>old</del>',result.html)
        self.assertEqual(result.draft_dependencies,['a.md'])

    def test_anchors_and_local_paths(self):
        for source in ('[x](missing.md)','[x](b.md#absent)','![x](local.png)','[x](../b.md)','[x](/tmp/private.md)','[x](#missing)'):
            with self.subTest(source=source),self.assertRaises(ValueError): resolve_document_links(source,'a.md',self.targets)
        result=resolve_document_links('[x](#heading) [web](https://example.test/x) ![img](/wp-content/uploads/x.png)','a.md',self.targets)
        self.assertIn('href="#heading"',result.html)

    def test_encoded_and_parenthesis_links(self):
        self.targets['b (1).md']=self.targets['b.md']
        self.targets['b(1).md']=self.targets['b.md']
        for source in ('[x](b%20%281%29.md)',r'[x](b\(1\).md)'):
            self.assertIn('/archives/42',resolve_document_links(source,'a.md',self.targets).html)

    def test_url_configuration(self):
        post=SimpleNamespace(ID=42,post_name='hello')
        self.assertEqual(canonical_post_url(ImportSite(base_url='https://example.test',permalink_structure='/blog/archives/%post_id%'),post),'https://example.test/blog/archives/42')
        with self.assertRaises(ValueError): canonical_post_url(ImportSite(base_url='https://example.test',permalink_structure='/%year%/'),post)

    def test_literal_link_and_image_syntax_stays_literal(self):
        for source in (r'\[not a link](missing.md)', r'\!\[not an image](missing.png)', r'\*literal\* and \[reference][x]\n\n[x]: missing.md'):
            with self.subTest(source=source):
                result=resolve_document_links(source,'a.md',self.targets)
                self.assertNotIn('<a ',result.html)
                self.assertNotIn('<img',result.html)
                self.assertNotIn('<em>',result.html)
