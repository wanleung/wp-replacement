import unittest
from app.services.markdown import render_markdown, extract_document, validate_source

class MarkdownTests(unittest.TestCase):
    def test_tables_and_code(self):
        html = render_markdown('| A | B |\n| --- | --- |\n| 1 | 2 |\n\n```python\nprint("<x>")\n```').html
        self.assertIn('<table>', html)
        self.assertIn('<td>1</td>', html)
        self.assertIn('language-python', html)
        self.assertIn('&lt;x&gt;', html)

    def test_unicode_headings_and_lists(self):
        result = render_markdown('# 中文\n\n# 中文\n\n> Quote\n\n- **one**\n  - two\n\n~~old~~')
        self.assertEqual(result.heading_ids, ('中文', '中文-2'))
        for tag in ('blockquote', 'ul', 'strong', 'del'):
            self.assertIn('<'+tag+'>', result.html)

    def test_safe_links_images_and_raw_html(self):
        result = render_markdown('[bad](javascript:alert) ![bad](data:image/png;base64,abc)\n\n<script>alert(1)</script>\n\n![good](/wp-content/uploads/a.png) [mail](mailto:a@example.test)')
        self.assertNotIn('<script', result.html)
        self.assertNotIn('src="data:', result.html)
        self.assertNotIn('href="javascript:', result.html)
        self.assertIn('src="/wp-content/uploads/a.png"', result.html)
        self.assertIn('mailto:a@example.test', result.html)

    def test_extract_initial_title_only(self):
        doc = extract_document('# Title\n\nBody')
        self.assertEqual((doc.title, doc.body), ('Title', 'Body'))
        self.assertIsNone(extract_document('```\n# Example\n```').title)
        self.assertIsNone(extract_document('---\nstatus: publish\n---\n# Heading').title)
        self.assertEqual(extract_document('\ufeff# Title\r\n\r\nBody').title, 'Title')

    def test_limits_use_utf8_bytes(self):
        validate_source('a' * 1048576)
        for value in ('a' * 1048577, '密' * 349526, 'bad\x00value'):
            with self.assertRaises(ValueError): validate_source(value)
        self.assertEqual(render_markdown('').html, '')
