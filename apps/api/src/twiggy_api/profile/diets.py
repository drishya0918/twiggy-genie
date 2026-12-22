from twiggy_api.db.models import Diet

# The brief says "eggetarian"; our diet lattice calls that level "egg". Accept both.
DIET_ALIASES: dict[str, Diet] = {
    "veg": Diet.VEG,
    "vegetarian": Diet.VEG,
    "jain": Diet.JAIN,
    "eggetarian": Diet.EGG,
    "egg": Diet.EGG,
    "nonveg": Diet.NONVEG,
    "non-veg": Diet.NONVEG,
    "non_veg": Diet.NONVEG,
}
