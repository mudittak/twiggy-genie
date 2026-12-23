"""Shapes of API requests and responses. FastAPI rejects anything that does not fit (422)."""

from typing import Annotated, get_args

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.domain import ALLERGEN_ALIASES, Allergen, City, Diet


def clean_allergen(value):
    if isinstance(value, str):
        value = value.strip().lower()
        return ALLERGEN_ALIASES.get(value, value)
    return value


def clean_city(value):
    if isinstance(value, str):
        by_lower = {city.lower(): city for city in get_args(City)}
        return by_lower.get(value.strip().lower(), value)
    return value


def clean_email(value):
    return value.strip().lower() if isinstance(value, str) else value


Email = Annotated[str, BeforeValidator(clean_email), Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)]


class Profile(BaseModel):
    """What the guardrails need to know about a person. No defaults for diet or allergens."""

    model_config = ConfigDict(extra="forbid")  # a typo like "allergen" is an error, not ignored

    diet: Diet
    allergens: list[Annotated[Allergen, BeforeValidator(clean_allergen)]]
    city: Annotated[City, BeforeValidator(clean_city)]
    budget: int | None = Field(default=None, gt=0)


class ProfileUpdate(Profile):
    """A profile plus where to deliver."""

    address: str | None = Field(default=None, max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def lat_and_lng_go_together(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("send both lat and lng, or neither")
        return self


class SignupRequest(ProfileUpdate):
    email: Email
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(max_length=128)


class SearchFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt filter must not be silently ignored

    cuisine: str | None = Field(default=None, max_length=50)
    dish: str | None = Field(default=None, max_length=100, description="Text in the dish name")
    veg_only: bool = False
    max_price: int | None = Field(default=None, gt=0, description="Per dish, in rupees")
    min_spice: int | None = Field(default=None, ge=0, le=5)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_eta: int | None = Field(default=None, gt=0, description="Minutes")
    limit: int = Field(default=10, ge=1, le=20)


class AddToCart(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(max_length=8)
    quantity: int = Field(default=1, ge=1, le=20)


class SetQuantity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(ge=0, le=20, description="0 removes the dish")


class PreviewOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_total: int | None = Field(default=None, gt=0, description="Limit the user asked for this order")


class PlaceOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(min_length=1, max_length=64)
    confirm_large: bool = False


class TokenResponse(BaseModel):
    token: str


class MeResponse(BaseModel):
    email: str | None
    diet: Diet
    allergens: list[Allergen]
    city: City
    budget: int | None
    address: str | None
    lat: float | None
    lng: float | None
    delivery_lat: float | None  # the point actually used for ETA
    delivery_lng: float | None
