"""Real, explicitly configured disposable MySQL fixture. Never production."""
import os
import unittest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from app.config import settings
from app.database import Base
from app.models import WPUser, WPUserMeta, WPTerm, WPTermTaxonomy

class MySQLTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        url = os.environ.get('WP_TEST_DB_URL', '')
        if not url or not (make_url(url).database or '').startswith('wpr_test_') or url == settings.database_url:
            raise RuntimeError('Set WP_TEST_DB_URL to an isolated wpr_test_ database')
        cls.engine = create_engine(url, pool_pre_ping=True)
        Base.metadata.drop_all(cls.engine)
        Base.metadata.create_all(cls.engine)
        cls.factory = sessionmaker(bind=cls.engine)

    @classmethod
    def tearDownClass(cls): cls.engine.dispose()

    def setUp(self):
        with self.engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables): conn.execute(table.delete())
        self.db = self.factory()
        self.author = WPUser(user_login='editor', user_pass='test', display_name='Editor')
        self.db.add(self.author); self.db.flush()
        self.db.add(WPUserMeta(user_id=self.author.ID, meta_key='wp_capabilities', meta_value='{"editor": true}'))
        self.cat = self.term('Computer', 'category')
        self.tag = self.term('Code', 'post_tag')
        self.db.commit()
        self.author_id = self.author.ID

    def tearDown(self): self.db.close()

    def term(self, name, taxonomy):
        t = WPTerm(name=name, slug=name.lower());self.db.add(t);self.db.flush()
        tt = WPTermTaxonomy(term_id=t.term_id,taxonomy=taxonomy);self.db.add(tt);self.db.flush()
        return tt.term_taxonomy_id
