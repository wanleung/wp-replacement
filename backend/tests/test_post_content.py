from fastapi import HTTPException
from app.schemas.post import PostCreate, PostUpdate
from app.models import WPPost, WPPostMeta
from app.routers._post_helpers import create_post, update_post, stage_create_post
from support.mysql import MySQLTest

class ContentTests(MySQLTest):
    def make(self, **kwargs):
        return create_post(self.db, PostCreate(post_title='Title', **kwargs), self.author_id)

    def test_source_roundtrip_and_server_html(self):
        out=self.make(content_format='markdown',markdown_source='## Hello\n\n**world**',post_content='<script>bad</script>')
        self.assertEqual(out.markdown_source,'## Hello\n\n**world**')
        self.assertIn('<strong>world</strong>',out.post_content)
        self.assertNotIn('<script>',out.post_content)
        post=self.db.get(WPPost,out.ID)
        updated=update_post(self.db,post,PostUpdate(post_title='New'))
        self.assertEqual(updated.markdown_source,out.markdown_source)
        self.assertEqual(updated.post_content,out.post_content)

    def test_conversion_is_explicit(self):
        out=self.make(content_format='markdown',markdown_source='Body')
        p=self.db.get(WPPost,out.ID)
        with self.assertRaises(HTTPException) as cm: update_post(self.db,p,PostUpdate(post_content='<p>other</p>'))
        self.assertEqual(cm.exception.status_code,409)
        self.db.rollback()
        updated=update_post(self.db,p,PostUpdate(content_format='html',post_content='<p>other</p>'))
        self.assertEqual(updated.content_format,'html');self.assertIsNone(updated.markdown_source)

    def test_empty_and_invalid_source(self):
        out=self.make(content_format='markdown',markdown_source='')
        self.assertEqual(out.post_content,'')
        for data in (PostCreate(post_title='X',content_format='html',markdown_source='x'),PostCreate(post_title='X',content_format='markdown')):
            with self.assertRaises(HTTPException): create_post(self.db,data,self.author_id)
            self.db.rollback()

    def test_html_remains_compatible(self):
        out=self.make(post_content='<p>Original</p>')
        self.assertEqual(out.post_content,'<p>Original</p>')
        updated=update_post(self.db,self.db.get(WPPost,out.ID),PostUpdate(post_content='<p>New</p>'))
        self.assertEqual(updated.post_content,'<p>New</p>')

    def test_staging_rolls_back(self):
        p=stage_create_post(self.db,PostCreate(post_title='Uncommitted',content_format='markdown',markdown_source='Text',category_ids=[self.cat]),self.author_id)
        pid=p.ID;self.db.rollback()
        self.assertIsNone(self.db.get(WPPost,pid))
        self.assertEqual(self.db.query(WPPostMeta).filter_by(post_id=pid).count(),0)

    def test_source_larger_than_mysql_text_is_preserved(self):
        source = "paragraph\n\n" * 8000
        out = self.make(content_format='markdown', markdown_source=source)
        self.assertEqual(out.markdown_source, source)
