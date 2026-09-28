from fastapi import HTTPException
from app.schemas.post import PostCreate, PostUpdate
from app.models import WPPost, WPTermTaxonomy, WPTermRelationship
from app.routers._post_helpers import create_post, update_post, delete_post
from support.mysql import MySQLTest

class TermTests(MySQLTest):
    def make(self):
        out=create_post(self.db,PostCreate(post_title='Terms',category_ids=[self.cat,self.cat],tag_ids=[self.tag]),self.author_id)
        return self.db.get(WPPost,out.ID)

    def test_independent_updates(self):
        p=self.make()
        extra=self.term('Format','post_format');self.db.add(WPTermRelationship(object_id=p.ID,term_taxonomy_id=extra));self.db.commit()
        result=update_post(self.db,p,PostUpdate(tag_ids=[]))
        self.assertEqual([c.term_taxonomy_id for c in result.categories],[self.cat])
        self.assertEqual(result.tags,[])
        self.assertIsNotNone(self.db.get(WPTermRelationship,(p.ID,extra)))
        update_post(self.db,p,PostUpdate(tag_ids=[self.tag]))
        result=update_post(self.db,p,PostUpdate(category_ids=[]))
        self.assertEqual([t.term_taxonomy_id for t in result.tags],[self.tag])

    def test_counts_follow_publication(self):
        p=self.make()
        def count():
            self.db.expire_all();return self.db.get(WPTermTaxonomy,self.cat).count
        self.assertEqual(count(),0)
        update_post(self.db,p,PostUpdate(post_status='publish'));self.assertEqual(count(),1)
        update_post(self.db,p,PostUpdate(post_status='draft'));self.assertEqual(count(),0)
        update_post(self.db,p,PostUpdate(post_status='publish'));delete_post(self.db,p);self.assertEqual(count(),0)

    def test_wrong_taxonomy_rejected(self):
        p=self.make()
        with self.assertRaises(HTTPException): update_post(self.db,p,PostUpdate(category_ids=[self.tag]))
        self.db.rollback()
        self.assertIsNotNone(self.db.get(WPTermRelationship,(p.ID,self.cat)))
