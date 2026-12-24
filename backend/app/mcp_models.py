"""Output shapes of the MCP tools. The SDK turns these into each tool's outputSchema."""

from pydantic import BaseModel


class DishInfo(BaseModel):
    dish_id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    rating: float
    eta_minutes: int | None


class RestaurantHit(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str
    rating: float
    price_band: int
    eta_minutes: int
    matching_dishes: int
    top_dishes: list[DishInfo]


class SearchResult(BaseModel):
    restaurants: list[RestaurantHit]


class MenuDish(DishInfo):
    allowed: bool
    blocked_reasons: list[str]


class Menu(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str
    rating: float
    can_order: bool
    unavailable_reason: str | None
    dishes: list[MenuDish]


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    price: int
    line_total: int
    blocked_reasons: list[str]


class CartView(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartLine]
    total: int
    eta_minutes: int | None
    budget: int | None
    over_budget: bool
    problems: list[str]


class Preview(CartView):
    needs_large_order_confirmation: bool
    delivery_address: str | None
    confirmation_id: str
    expires_at: str


class OrderLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    price: int
    line_total: int


class OrderInfo(BaseModel):
    order_id: int
    status: str
    restaurant_id: str
    items: list[OrderLine]
    total: int
    eta_minutes: int
    delivery_address: str | None
    placed_at: str
