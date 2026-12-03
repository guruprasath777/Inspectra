"""
Expected assembly — Step 2 of the plan.

Each product now carries its own zone -> component mapping: the "zones" list in
config/products/<product>.json, loaded by config/catalog.py and exposed as
Product.expected_assembly. This module only keeps the old lookup helper.
"""

from config.catalog import get_product


def expected_component_for_zone(zone_id: str, product_id: str | None = None) -> str:
    """The component id a zone expects, for the given product (the first one by default)."""
    product = get_product(product_id)
    if zone_id not in product.zones:
        raise KeyError(f"No zone {zone_id!r} in product {product.id}")
    return product.zones[zone_id].component_id
