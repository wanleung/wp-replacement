from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_editor
from app.models.user import WPUser
from app.schemas.site_settings import SiteSettingsOut, SiteSettingsUpdate
from app.services.site_settings import get_site_settings, save_site_settings


router = APIRouter(prefix="/site-settings", tags=["site settings"])


@router.get("", response_model=SiteSettingsOut)
def read_site_settings(
    db: Session = Depends(get_db),
    current_user: WPUser = Depends(get_current_user),
):
    return get_site_settings(db)


@router.put("", response_model=SiteSettingsOut)
def update_site_settings(
    data: SiteSettingsUpdate,
    db: Session = Depends(get_db),
    current_user: WPUser = Depends(require_editor),
):
    try:
        save_site_settings(
            db,
            [link.model_dump(exclude_none=True) for link in data.social_links],
            data.menu_page_ids,
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        db.rollback()
        raise
    return get_site_settings(db)
