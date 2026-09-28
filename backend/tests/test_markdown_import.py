from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from fastapi import HTTPException
from pydantic import ValidationError
from app.schemas.markdown import ImportRequest
from app.services.markdown_import import preview_import, apply_import
from app.models import WPPost, WPPostMeta
from app.schemas.post import PostUpdate
from app.routers._post_helpers import update_post
from support.mysql import MySQLTest

class ImportTests(MySQLTest):
    def request(self, source='# Article\n\nBody', **kwargs):
        return ImportRequest(namespace='collection',site={'base_url':'https://example.test','permalink_structure':'/blog/archives/%post_id%'},items=[{'filename':'a.md','markdown_source':source,'category_ids':[self.cat],**kwargs}])

    def preview(self, request):
        with self.factory() as db:
            return preview_import(db,request,db.get(type(self.author),self.author_id))

    def apply(self, request, preview=None):
        preview=preview or self.preview(request)
        return apply_import(request,self.author_id,preview.preview_hash,self.factory)

    def test_creates_drafts_and_reimport_is_noop(self):
        request=self.request();first=self.apply(request)
        second=self.apply(request)
        self.assertEqual(first.items[0].post_id,second.items[0].post_id)
        self.assertEqual(second.items[0].action,'unchanged')
        self.db.rollback();p=self.db.get(WPPost,first.items[0].post_id)
        self.assertEqual(p.post_status,'draft');self.assertIn('<p>Body</p>',p.post_content)
        self.assertEqual(self.db.query(WPPost).count(),1)

    def test_changed_source_updates_only_unedited_draft(self):
        original=self.apply(self.request());pid=original.items[0].post_id
        self.apply(self.request('# Article\n\nChanged'))
        self.db.rollback();p=self.db.get(WPPost,pid)
        self.assertIn('Changed',p.post_content)
        update_post(self.db,p,PostUpdate(post_title='Manual title'))
        self.assertEqual(self.preview(self.request()).items[0].action,'conflict')
        with self.assertRaises(HTTPException): self.apply(self.request())

    def test_protected_status_and_stale_preview(self):
        request=self.request();pid=self.apply(request).items[0].post_id
        preview=self.preview(request)
        self.db.rollback()
        update_post(self.db,self.db.get(WPPost,pid),PostUpdate(post_status='publish'))
        with self.assertRaises(HTTPException) as cm: self.apply(request,preview)
        self.assertEqual(cm.exception.status_code,409)
        self.assertEqual(self.preview(request).items[0].action,'conflict')

    def test_links_resolve_after_ids_allocated(self):
        req=self.request('[next](b.md#heading)')
        req.items.append(type(req.items[0])(filename='b.md',markdown_source='# Second\n\n## Heading\n\n[back](a.md)'))
        result=self.apply(req)
        a,b=[x.post_id for x in result.items]
        self.db.rollback()
        self.assertIn(f'/archives/{b}#heading',self.db.get(WPPost,a).post_content)
        self.assertEqual(result.items[0].draft_dependencies,['b.md'])

    def test_invalid_links_and_collisions_write_nothing(self):
        req=self.request('[missing](missing.md)')
        self.assertEqual(self.preview(req).items[0].action,'conflict')
        with self.assertRaises(HTTPException): self.apply(req)
        self.assertEqual(self.db.query(WPPost).count(),0)
        self.apply(self.request())
        other=self.request();other.namespace='other'
        self.assertEqual(self.preview(other).items[0].action,'conflict')

    def test_mid_batch_failure_rolls_back(self):
        req=self.request();req.items.append(type(req.items[0])(filename='b.md',markdown_source='# Second'))
        from app.services import markdown_import
        real=markdown_import.stage_create_post
        n=0
        def fail_second(*args,**kwargs):
            nonlocal n
            n+=1
            if n==2: raise RuntimeError('injected failure')
            return real(*args,**kwargs)
        with patch.object(markdown_import,'stage_create_post',side_effect=fail_second):
            with self.assertRaises(RuntimeError): self.apply(req)
        self.assertEqual(self.db.query(WPPost).count(),0)
        self.assertEqual(self.db.query(WPPostMeta).count(),0)
        self.db.rollback()
        self.assertEqual(len(self.apply(req).items),2)

    def test_concurrent_apply_cannot_duplicate(self):
        req=self.request();preview=self.preview(req)
        def run():
            try: return self.apply(req,preview)
            except HTTPException as exc: return exc.status_code
        with ThreadPoolExecutor(2) as pool: results=list(pool.map(lambda _:run(),range(2)))
        self.db.rollback()
        self.assertEqual(self.db.query(WPPost).count(),1)
        self.assertEqual(sum(r==409 for r in results),1)

    def test_limits_and_extra_fields(self):
        base=self.request().model_dump()
        for changes in ({'items':[]},{'items':[base['items'][0]]*101},{'items':[dict(base['items'][0],post_status='publish')]},{'namespace':'../bad'},{'items':[dict(base['items'][0],filename='../a.md')]}):
            with self.assertRaises(ValidationError): ImportRequest(**(base|changes))
        with self.assertRaises(ValidationError): self.request('密'*349526)
        for n in (100,):
            data=base|{'items':[dict(base['items'][0],filename=f'{i}.md') for i in range(n)]}
            self.assertEqual(len(ImportRequest(**data).items),n)
        data=base|{'items':[dict(base['items'][0],filename=f'{i}.md',markdown_source='x'*1048576) for i in range(10)]}
        self.assertEqual(len(ImportRequest(**data).items),10)
        data['items'].append(dict(base['items'][0],filename='extra.md',markdown_source='x'))
        with self.assertRaises(ValidationError): ImportRequest(**data)

    def test_connection_loss_rolls_back_and_releases_lock(self):
        from sqlalchemy import text
        from app.services import markdown_import
        real=markdown_import.stage_create_post
        def disconnect(db,*args,**kwargs):
            post=real(db,*args,**kwargs)
            cid=db.execute(text('SELECT CONNECTION_ID()')).scalar()
            with self.engine.connect() as killer: killer.execute(text(f'KILL CONNECTION {int(cid)}'))
            return post
        req=self.request()
        with patch.object(markdown_import,'stage_create_post',side_effect=disconnect):
            with self.assertRaises(Exception): self.apply(req)
        self.db.rollback()
        self.assertEqual(self.db.query(WPPost).count(),0)
        self.db.rollback()
        self.assertEqual(len(self.apply(req).items),1)

    def test_manual_tag_edits_and_all_protected_statuses(self):
        req=self.request();pid=self.apply(req).items[0].post_id
        self.db.rollback();post=self.db.get(WPPost,pid)
        update_post(self.db,post,PostUpdate(tag_ids=[self.tag]))
        self.assertEqual(self.preview(req).items[0].action,'conflict')
        for status in ('publish','private','pending','trash','future'):
            update_post(self.db,post,PostUpdate(post_status=status))
            self.assertEqual(self.preview(req).items[0].action,'conflict')

    def test_author_and_published_target_validation(self):
        from app.models import WPUser
        reader=WPUser(user_login='reader',user_pass='test');self.db.add(reader);self.db.commit()
        with self.assertRaises(HTTPException) as cm: preview_import(self.db,self.request(),reader)
        self.assertEqual(cm.exception.status_code,403)
        req=self.request();req.published_targets={'old.md':999999}
        with self.assertRaises(HTTPException): self.preview(req)

    def test_reimport_refreshes_links_when_target_slug_changes(self):
        req=self.request('[next](b.md)');req.site.permalink_structure='/%postname%/'
        req.items.append(type(req.items[0])(filename='b.md',markdown_source='# Second',slug='old-target'))
        result=self.apply(req);aid,bid=[p.post_id for p in result.items]
        req.items[1].slug='new-target'
        self.assertEqual(self.preview(req).items[0].action,'update-draft')
        self.apply(req);self.db.rollback()
        self.assertIn('https://example.test/new-target',self.db.get(WPPost,aid).post_content)
        update_post(self.db,self.db.get(WPPost,bid),PostUpdate(post_status='publish'))
        req.items.pop();req.published_targets={'b.md':bid}
        self.apply(req)
        self.db.rollback();update_post(self.db,self.db.get(WPPost,bid),PostUpdate(post_name='published-target'))
        self.assertEqual(self.preview(req).items[0].action,'update-draft')
        self.apply(req);self.db.rollback()
        self.assertIn('https://example.test/published-target',self.db.get(WPPost,aid).post_content)
        self.assertEqual(self.preview(req).items[0].action,'unchanged')

    def test_concurrent_source_only_edit_is_seen_after_transaction_begins(self):
        from app.services import markdown_import
        req=self.request('# Article\n\n**Body**');pid=self.apply(req).items[0].post_id
        changed=self.request('# Article\n\nImported change');preview=self.preview(changed)
        real=markdown_import._published_targets
        def edit_after_auth_snapshot(db,request):
            with self.factory() as editor:
                post=editor.get(WPPost,pid)
                original_html=post.post_content
                update_post(editor,post,PostUpdate(markdown_source='__Body__\n',content_format='markdown'))
                self.assertEqual(post.post_content,original_html)
            return real(db,request)
        with patch.object(markdown_import,'_published_targets',side_effect=edit_after_auth_snapshot):
            with self.assertRaises(HTTPException) as caught:self.apply(changed,preview)
        self.assertEqual(caught.exception.status_code,409)
        self.db.rollback()
        from app.services.post_content import read_content
        self.assertEqual(read_content(self.db,self.db.get(WPPost,pid)).markdown_source,'__Body__\n')
