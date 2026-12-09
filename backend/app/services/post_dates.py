from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.option import WPOption


def local_and_gmt_dates(db: Session, local_date: datetime) -> tuple[datetime, datetime]:
    """Convert a naive WordPress site-local date to its UTC database pair."""
    options = {
        row.option_name: row.option_value
        for row in db.query(WPOption)
        .filter(WPOption.option_name.in_(("timezone_string", "gmt_offset")))
        .all()
    }
    zone_name = options.get("timezone_string", "")
    if zone_name:
        site_zone = ZoneInfo(zone_name)
    else:
        offset_hours = float(options.get("gmt_offset", "0") or 0)
        site_zone = timezone(timedelta(hours=offset_hours))

    utc_date = local_date.replace(tzinfo=site_zone).astimezone(timezone.utc)
    return local_date, utc_date.replace(tzinfo=None)
