"""Shared test fixtures."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from discount_engine import CartItem, Customer, Order, Product

DEFAULT_CREATED = date(2026, 11, 27)


def product(price: str | int, category: str = "Книги", pid: str = "p") -> Product:
    return Product(pid, f"Товар {pid}", Decimal(str(price)), category)


def item(price: str | int, quantity: int = 1, category: str = "Книги", pid: str = "p") -> CartItem:
    return CartItem(product(price, category, pid), quantity)


def make_order(
    items: list[CartItem] | None = None,
    *,
    delivery: str | int = "0",
    promo: str | None = None,
    created: date = DEFAULT_CREATED,
    last_purchase: date | None = None,
    first: bool = False,
) -> Order:
    return Order(
        id="TEST-1",
        customer=Customer("c-1", last_purchase, first),
        items=items if items is not None else [],
        promoCode=promo,
        createdAt=created,
        deliveryCost=Decimal(str(delivery)),
    )
