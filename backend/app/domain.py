"""Allowed values used across the app. One list each, so no two files can disagree."""

from typing import Literal

# Closed lists on purpose: a misspelt "peanutz" must fail loudly, not slip past the allergy check.
Allergen = Literal["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
City = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]

# Common spellings a person or client might send.
ALLERGEN_ALIASES = {
    "peanuts": "peanut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "tree_nuts": "tree_nut",
    "eggs": "egg",
    "soya": "soy",
}
