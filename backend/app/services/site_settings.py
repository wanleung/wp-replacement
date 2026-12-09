import json

from sqlalchemy.orm import Session

from app.models.option import WPOption
from app.models.post import WPPost


SITE_SETTINGS_OPTION = "wpr_site_settings"


def _read_settings(db: Session) -> dict:
    option = db.query(WPOption).filter_by(option_name=SITE_SETTINGS_OPTION).one_or_none()
    if option is None:
        return {}
    try:
        value = json.loads(option.option_value)
    except (TypeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def get_site_settings(db: Session) -> dict:
    stored = _read_settings(db)
    pages = (
        db.query(WPPost)
        .filter(WPPost.post_type == "page", WPPost.post_status == "publish")
        .order_by(WPPost.post_title.asc(), WPPost.ID.asc())
        .all()
    )
    raw_ids = stored.get("menu_page_ids")
    selected_ids = None
    if isinstance(raw_ids, list) and all(isinstance(page_id, int) and not isinstance(page_id, bool) for page_id in raw_ids):
        selected_ids = set(raw_ids)
    social_links = stored.get("social_links", [])
    if not isinstance(social_links, list):
        social_links = []

    return {
        "social_links": social_links,
        "menu_pages": [
            {
                "id": page.ID,
                "title": page.post_title,
                "slug": page.post_name,
                "in_menu": selected_ids is None or page.ID in selected_ids,
            }
            for page in pages
        ],
    }


def save_site_settings(db: Session, social_links: list[dict], menu_page_ids: list[int]) -> None:
    requested_ids = set(menu_page_ids)
    if requested_ids:
        published_ids = {
            row[0]
            for row in db.query(WPPost.ID)
            .filter(
                WPPost.ID.in_(requested_ids),
                WPPost.post_type == "page",
                WPPost.post_status == "publish",
            )
            .all()
        }
        if published_ids != requested_ids:
            raise ValueError("Only published WordPress pages can appear in the menu")

    value = json.dumps(
        {"social_links": social_links, "menu_page_ids": menu_page_ids},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    option = db.query(WPOption).filter_by(option_name=SITE_SETTINGS_OPTION).one_or_none()
    if option is None:
        db.add(WPOption(option_name=SITE_SETTINGS_OPTION, option_value=value, autoload="no"))
    else:
        option.option_value = value
        option.autoload = "no"
