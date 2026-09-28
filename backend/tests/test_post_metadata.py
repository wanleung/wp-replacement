from fastapi import HTTPException
from app.models import WPPost
from app.schemas.post import PostCreate
from app.routers._post_helpers import create_post
from app.services.markdown_import import post_fingerprint
from app.services.post_metadata import MetadataChange, apply_metadata_changes, preview_metadata_changes
from support.mysql import MySQLTest

class MetadataTests(MySQLTest):
    def make(self,title='Published',slug='post'):
        out=create_post(self.db,PostCreate(post_title=title,post_name=slug,post_status='publish',post_content='<p>Keep me</p>',category_ids=[self.cat],tag_ids=[self.tag]),self.author_id)
        p=self.db.get(WPPost,out.ID)
        fingerprint=post_fingerprint(self.db,p)
        protected={k:getattr(p,k) for k in ('post_content','post_title','post_date','post_date_gmt','post_modified','post_modified_gmt','post_author','post_status')}
        self.db.rollback()
        return p.ID,fingerprint,protected

    def test_tag_cleanup_and_slug_preserve_content_and_all_dates(self):
        pid,fp,before=self.make()
        change=MetadataChange(post_id=pid,expected_fingerprint=fp,slug='meaningful-title',tag_ids=[])
        preview=preview_metadata_changes([change],self.author_id,self.factory)
        self.assertEqual(preview.items[0]['before']['slug'],'post')
        apply_metadata_changes([change],self.author_id,self.factory)
        self.db.rollback();p=self.db.get(WPPost,pid)
        self.assertEqual({k:getattr(p,k) for k in before},before)
        self.assertEqual(p.post_name,'meaningful-title')
        self.assertEqual([r.term_taxonomy_id for r in p.term_relationships],[self.cat])

    def test_stale_or_invalid_later_item_rolls_back_everything(self):
        pid,fp,_=self.make();second,fp2,_=self.make('Other','other')
        for other in (MetadataChange(post_id=second,expected_fingerprint='stale',slug='free'),MetadataChange(post_id=second,expected_fingerprint=fp2,category_ids=[self.tag])):
            with self.assertRaises(HTTPException): apply_metadata_changes([MetadataChange(post_id=pid,expected_fingerprint=fp,slug='changed'),other],self.author_id,self.factory)
            self.db.rollback();self.assertEqual(self.db.get(WPPost,pid).post_name,'post')

    def test_collisions_and_unlisted_posts(self):
        pid,fp,_=self.make();other,_,protected=self.make('Other','other')
        with self.assertRaises(HTTPException): apply_metadata_changes([MetadataChange(post_id=pid,expected_fingerprint=fp,slug='other')],self.author_id,self.factory)
        apply_metadata_changes([MetadataChange(post_id=pid,expected_fingerprint=fp,category_ids=[])],self.author_id,self.factory)
        self.db.rollback();p=self.db.get(WPPost,pid)
        self.assertEqual([r.term_taxonomy_id for r in p.term_relationships],[self.tag])
        p=self.db.get(WPPost,other)
        self.assertEqual({k:getattr(p,k) for k in protected},protected)
