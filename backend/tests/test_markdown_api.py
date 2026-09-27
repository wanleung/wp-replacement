from fastapi.testclient import TestClient
from app.main import app
from app.database import get_db
from app.core.security import create_access_token
from app.models import WPPost, WPUser
from support.mysql import MySQLTest

class PreviewAPITests(MySQLTest):
    def setUp(self):
        super().setUp()
        def db_override():
            with self.factory() as session: yield session
        app.dependency_overrides[get_db]=db_override
        self.client=TestClient(app)
        self.headers={'Authorization':'Bearer '+create_access_token(self.author_id)}

    def tearDown(self):
        self.client.close();app.dependency_overrides.clear();super().tearDown()

    def test_authorization_and_no_writes(self):
        self.assertEqual(self.client.post('/api/markdown/preview',json={'markdown_source':'hello'}).status_code,401)
        reader=WPUser(user_login='reader',user_pass='test');self.db.add(reader);self.db.commit()
        response=self.client.post('/api/markdown/preview',headers={'Authorization':'Bearer '+create_access_token(reader.ID)},json={'markdown_source':'hello'})
        self.assertEqual(response.status_code,403)
        response=self.client.post('/api/markdown/preview',headers=self.headers,json={'markdown_source':'# Hi\n\n**bold**'})
        self.assertEqual(response.status_code,200)
        self.assertIn('<strong>bold</strong>',response.json()['html'])
        self.assertEqual(self.db.query(WPPost).count(),0)

    def test_limits_and_single_post_roundtrip(self):
        response=self.client.post('/api/markdown/preview',headers=self.headers,json={'markdown_source':'a'*1048577})
        self.assertEqual(response.status_code,422)
        created=self.client.post('/api/posts',headers=self.headers,json={'post_title':'Title','content_format':'markdown','markdown_source':'**Hello**'})
        self.assertEqual(created.status_code,201)
        pid=created.json()['ID']
        loaded=self.client.get(f'/api/posts/{pid}',headers=self.headers).json()
        self.assertEqual(loaded['markdown_source'],'**Hello**')
        updated=self.client.put(f'/api/posts/{pid}',headers=self.headers,json={'post_title':'Updated'})
        self.assertEqual(updated.json()['markdown_source'],'**Hello**')
