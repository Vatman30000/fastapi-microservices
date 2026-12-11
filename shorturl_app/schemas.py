from pydantic import AnyHttpUrl, BaseModel


class ShortenRequest(BaseModel):
    url: AnyHttpUrl


class ShortLink(BaseModel):
    short_id: str
    short_url: str


class LinkStats(BaseModel):
    short_id: str
    full_url: str
