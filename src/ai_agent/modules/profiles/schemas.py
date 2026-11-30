from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProfileRequest(BaseModel):
    """The whole profile; PUT replaces it, so sending the same body twice changes nothing."""

    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str = Field(min_length=1, max_length=100)
    target_role: str = Field(min_length=1, max_length=100, examples=["Sales Manager"])
    industry: str | None = Field(default=None, max_length=100, examples=["Fintech"])
    years_experience: int | None = Field(default=None, ge=0, le=60)


class ProfileResponse(ProfileRequest):
    model_config = ConfigDict(from_attributes=True)

    updated_at: datetime
