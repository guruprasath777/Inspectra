"""
Component model — Step 1 of the plan (docs/PLAN.md §7 and §14).

A component is one inspection-critical item at one place on a product, named
by location + function (§7), e.g. "Top joint pivot bolt, upper". Each
product's components live in config/products/<product>.json and are loaded by
config/catalog.py.

A component has two levels of identity, because of §14:

  category  the coarse type — "bolt", "spring", "knob". What a generic
            pretrained detector can tell apart (Steps 3 and 5).
  variant   the exact part — "spring_long" vs "spring_short". What a
            fine-tuned detector is trained on (Steps 7 and 8). One variant may
            be expected at several zones (six identical pivot bolts are all
            "bolt_A"); a different variant in a zone is a wrong component.
"""

from dataclasses import dataclass

# How exact a detection has to be to count as the expected component (§14).
MATCH_LEVELS = ("variant", "category")


@dataclass(frozen=True)
class Component:
    id: str        # stable short ID within its product, e.g. "C01"
    name: str      # location + function, e.g. "Top joint pivot bolt, upper"
    category: str  # coarse type, e.g. "bolt", "spring"
    variant: str   # exact part and detector class, e.g. "bolt_A", "spring_long"
