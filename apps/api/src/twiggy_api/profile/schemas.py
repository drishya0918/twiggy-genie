from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from twiggy_api.db.models import Diet
from twiggy_api.profile.diets import DIET_ALIASES


class ProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    diet: Diet | None = None
    allergens: list[str] | None = None
    budget_inr: int | None = Field(default=None, strict=True, ge=1, le=100_000)
    city: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("diet", mode="before")
    @classmethod
    def normalize_diet(cls, value: object) -> Diet:
        if isinstance(value, str):
            diet = DIET_ALIASES.get(value.strip().lower())
            if diet is not None:
                return diet
        raise ValueError("diet must be one of veg, jain, eggetarian, nonveg")

    @field_validator("allergens")
    @classmethod
    def require_allergen_list(cls, value: list[str] | None) -> list[str]:
        if value is None:
            raise ValueError("Use an empty list to clear allergens.")
        return value


class AddressCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    label: str = Field(min_length=1, max_length=40)
    line: str = Field(min_length=1)
    city: str = Field(min_length=1, max_length=64)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    make_default: bool = False

    @model_validator(mode="after")
    def require_coordinate_pair(self) -> AddressCreate:
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Supply both lat and lng or omit both.")
        return self


class AddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    label: str
    line: str
    city: str
    lat: float
    lng: float
    is_default: bool


class ProfileOut(BaseModel):
    diet: Diet
    allergens: list[str]
    budget_inr: int | None
    city: str | None
    addresses: list[AddressOut]
    default_address: AddressOut | None
