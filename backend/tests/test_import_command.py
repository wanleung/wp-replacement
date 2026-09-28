import contextlib
import io
import json
import tempfile
from pathlib import Path
from app.commands.import_markdown import main
from app.models import WPPost, WPUser
from support.mysql import MySQLTest

class ImportCommandTests(MySQLTest):
    def test_preview_apply_report_and_no_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'a.md').write_text('# CLI article\n\n**Body**')
            manifest=root/'manifest.json';report=root/'report.json'
            manifest.write_text(json.dumps({'namespace':'cli','site':{'base_url':'https://example.test'},'items':[{'source_file':'a.md'}]}))
            args=['--manifest',str(manifest),'--author-id',str(self.author_id),'--report',str(report)]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(args+['--preview'],session_factory=self.factory),0)
            self.db.rollback();self.assertEqual(self.db.query(WPPost).count(),0)
            preview=json.loads(report.read_text())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(args+['--apply','--expected-preview-hash',preview['preview_hash']],session_factory=self.factory),0)
            result=json.loads(report.read_text());pid=result['items'][0]['post_id']
            self.db.rollback();self.assertEqual(self.db.get(WPPost,pid).post_status,'draft')
            self.assertNotIn('markdown_source',report.read_text())
            self.assertEqual(report.stat().st_mode & 0o777,0o600)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(args+['--preview'],session_factory=self.factory),0)
            self.assertEqual(json.loads(report.read_text())['items'][0]['action'],'unchanged')

    def test_requires_explicit_mode(self):
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            main(['--manifest','unused.json','--author-id','1','--report','unused.json'],session_factory=self.factory)

    def test_reader_author_cannot_preview(self):
        reader=WPUser(user_login='reader',user_pass='x');self.db.add(reader);self.db.commit()
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'manifest.json';p.write_text(json.dumps({'namespace':'cli','site':{'base_url':'https://example.test'},'items':[{'filename':'a.md','markdown_source':'Body'}]}))
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(['--manifest',str(p),'--author-id',str(reader.ID),'--report',str(p.parent/'out.json'),'--preview'],session_factory=self.factory),2)
