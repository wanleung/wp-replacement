from datetime import datetime
from pydantic import ValidationError

from app.models import WPOption, WPPost
from app.routers._post_helpers import create_post, update_post
from app.schemas.post import PostCreate, PostUpdate
from support.mysql import MySQLTest


class PostDateTests(MySQLTest):
    def setUp(self):
        super().setUp()
        self.db.add(WPOption(option_name="gmt_offset", option_value="8"))
        self.db.add(WPOption(option_name="timezone_string", option_value=""))
        self.db.commit()

    def test_create_converts_site_local_date_to_gmt(self):
        local_date = datetime(2026, 10, 1, 9, 30)
        post = create_post(
            self.db,
            PostCreate(post_title="Dated", post_date=local_date),
            self.author_id,
        )
        row = self.db.get(WPPost, post.ID)
        self.assertEqual(row.post_date, local_date)
        self.assertEqual(row.post_date_gmt, datetime(2026, 10, 1, 1, 30))

    def test_update_without_date_preserves_both_database_dates(self):
        created = create_post(self.db, PostCreate(post_title="Keep date"), self.author_id)
        row = self.db.get(WPPost, created.ID)
        original_local, original_gmt = row.post_date, row.post_date_gmt
        update_post(self.db, row, PostUpdate(post_title="Changed title"))
        self.assertEqual(row.post_date, original_local)
        self.assertEqual(row.post_date_gmt, original_gmt)

    def test_update_changes_local_and_gmt_dates_together(self):
        created = create_post(self.db, PostCreate(post_title="Change date"), self.author_id)
        row = self.db.get(WPPost, created.ID)
        local_date = datetime(2026, 10, 2, 18, 45)
        update_post(self.db, row, PostUpdate(post_date=local_date))
        self.assertEqual(row.post_date, local_date)
        self.assertEqual(row.post_date_gmt, datetime(2026, 10, 2, 10, 45))

    def test_rejects_timezone_aware_input(self):
        with self.assertRaises(ValidationError):
            PostCreate(post_title="Invalid timezone", post_date="2026-10-01T09:30:00+08:00")
