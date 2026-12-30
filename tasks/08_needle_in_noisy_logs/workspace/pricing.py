"""Tiny pricing helper."""

from __future__ import annotations


def discounted_total(unit_price_cents: int, quantity: int, discount_bps: int = 0) -> int:
    if unit_price_cents < 0 or quantity < 0:
        raise ValueError("unit price and quantity must be non-negative")
    gross = unit_price_cents * quantity
    return gross - (gross * discount_bps) // 10_000
