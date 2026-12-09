from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator, model_validator


class SocialLink(BaseModel):
    platform: Literal["linkedin", "x", "instagram", "facebook", "youtube", "github", "patreon", "threads", "tiktok", "other"] | None = None
    label: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=8, max_length=2048)

    @field_validator("label")
    @classmethod
    def label_is_not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Link name cannot be blank")
        return value

    @field_validator("url")
    @classmethod
    def url_must_be_https(cls, value):
        parsed = urlsplit(value.strip())
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("Social links must use a valid HTTPS URL")
        return value.strip()


class MenuPage(BaseModel):
    id: int
    title: str
    slug: str
    in_menu: bool


class SiteSettingsOut(BaseModel):
    social_links: list[SocialLink]
    menu_pages: list[MenuPage]


class SiteSettingsUpdate(BaseModel):
    social_links: list[SocialLink] = Field(default_factory=list)
    menu_page_ids: list[int]

    @model_validator(mode="after")
    def menu_ids_are_unique(self):
        if len(self.menu_page_ids) != len(set(self.menu_page_ids)):
            raise ValueError("A page can only be selected once")
        return self
