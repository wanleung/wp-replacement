import json
import unittest

from fastapi.testclient import TestClient
from app.core.security import create_access_token
from app.database import get_db
from app.main import app
from app.models import WPOption, WPPost, WPUser
from support.mysql import MySQLTest


class SiteSettingsAuthorizationTests(unittest.TestCase):
    def test_site_settings_requires_authentication(self):
        with TestClient(app) as client:
            response = client.get("/api/site-settings")
        self.assertEqual(response.status_code, 401)


class SiteSettingsAPITests(MySQLTest):
    def setUp(self):
        super().setUp()
        def db_override():
            with self.factory() as session:
                yield session
        app.dependency_overrides[get_db] = db_override
        self.client = TestClient(app)
        self.headers = {"Authorization": "Bearer " + create_access_token(self.author_id)}
        self.old_about = self.make_page("About", "about")
        self.new_about = self.make_page("About Me", "about-me")
        self.draft_page = self.make_page("Unpublished", "unpublished", "draft")
        self.db.commit()

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.clear()
        super().tearDown()

    def make_page(self, title, slug, status="publish"):
        page = WPPost(post_author=self.author_id, post_type="page", post_status=status,
                      post_title=title, post_name=slug)
        self.db.add(page)
        self.db.flush()
        return page

    def test_defaults_to_all_published_pages_until_menu_is_configured(self):
        response = self.client.get("/api/site-settings", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["social_links"], [])
        self.assertEqual({p["id"] for p in payload["menu_pages"] if p["in_menu"]},
                         {self.old_about.ID, self.new_about.ID})
        self.assertNotIn(self.draft_page.ID, {p["id"] for p in payload["menu_pages"]})

    def test_saves_social_links_and_hides_old_about_without_unpublishing_it(self):
        payload = {
            "social_links": [
                {"platform": "linkedin", "label": "LinkedIn", "url": "https://linkedin.com/in/example"},
                {"platform": "x", "label": "X", "url": "https://x.com/example"},
            ],
            "menu_page_ids": [self.new_about.ID],
        }
        response = self.client.put("/api/site-settings", headers=self.headers, json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["social_links"], payload["social_links"])
        self.assertEqual({p["id"] for p in response.json()["menu_pages"] if p["in_menu"]},
                         {self.new_about.ID})
        self.db.commit()
        self.assertEqual(self.db.get(WPPost, self.old_about.ID).post_status, "publish")
        self.assertEqual(self.db.get(WPPost, self.new_about.ID).post_status, "publish")
        option = self.db.query(WPOption).filter_by(option_name="wpr_site_settings").one()
        stored = json.loads(option.option_value)
        self.assertEqual(stored["menu_page_ids"], [self.new_about.ID])
        self.assertEqual([link["platform"] for link in stored["social_links"]], ["linkedin", "x"])

    def test_rejects_unpublished_pages_and_non_https_social_links(self):
        response = self.client.put("/api/site-settings", headers=self.headers, json={
            "social_links": [], "menu_page_ids": [self.draft_page.ID],
        })
        self.assertEqual(response.status_code, 422)
        response = self.client.put("/api/site-settings", headers=self.headers, json={
            "social_links": [{"label": "Unsafe", "url": "javascript:alert(1)"}],
            "menu_page_ids": [],
        })
        self.assertEqual(response.status_code, 422)

    def test_reader_cannot_change_site_settings(self):
        reader = WPUser(user_login="reader", user_pass="test")
        self.db.add(reader)
        self.db.commit()
        headers = {"Authorization": "Bearer " + create_access_token(reader.ID)}
        response = self.client.put("/api/site-settings", headers=headers,
                                   json={"social_links": [], "menu_page_ids": []})
        self.assertEqual(response.status_code, 403)
