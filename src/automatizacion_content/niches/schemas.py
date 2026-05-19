from datetime import datetime

from pydantic import BaseModel, Field, field_validator

SLUG_PATTERN = r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$"


class NicheSource(BaseModel):
    url: str
    extract: str = Field(min_length=1, max_length=500)


class NicheCreate(BaseModel):
    slug: str = Field(pattern=SLUG_PATTERN)
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    sources: list[NicheSource] = Field(default_factory=list, max_length=50)

    @field_validator("slug")
    @classmethod
    def _slug_lower(cls, v: str) -> str:
        return v.lower()


class NichePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    sources: list[NicheSource] | None = Field(default=None, max_length=50)


class Niche(BaseModel):
    slug: str
    name: str
    description: str | None
    sources: list[NicheSource]
    created_at: datetime
    updated_at: datetime


class NicheSummary(BaseModel):
    slug: str
    name: str
    description: str | None
    source_count: int
    updated_at: datetime
