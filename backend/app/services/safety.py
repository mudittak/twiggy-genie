"""The one place that decides whether a dish is safe for a user.

Search, menu, cart and order all call this, so the rule cannot differ between them.
"""


def block_reasons(*, veg_type: str, jain_friendly: bool, dish_allergens: list[str],
                  diet: str, user_allergens: list[str]) -> list[str]:
    """Empty list means the user may eat it."""
    reasons = []
    diet_ok = {
        "nonveg": True,
        "eggetarian": veg_type in ("veg", "egg"),
        "veg": veg_type == "veg",
        "jain": veg_type == "veg" and jain_friendly,
    }[diet]  # an unknown diet raises an error instead of allowing everything
    if not diet_ok:
        reasons.append(f"not allowed on a {diet} diet")
    for allergen in sorted(set(dish_allergens) & set(user_allergens)):
        reasons.append(f"contains {allergen}")
    return reasons


def dish_block_reasons(dish, user) -> list[str]:
    return block_reasons(veg_type=dish.veg_type, jain_friendly=dish.jain_friendly,
                         dish_allergens=dish.allergens, diet=user.diet, user_allergens=user.allergens)
