"""Небольшой демонстрационный пример: заказ с несколькими скидками."""

from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal

from discount_engine import (
    CartItem,
    ConfigProvider,
    Customer,
    Order,
    PricingEngine,
    Product,
)

DEMO_CONFIG = [
    {"type": "threeForTwo", "category": "Книги", "name": "3 по цене 2"},
    {"type": "percent", "value": 10, "name": "Осенняя распродажа"},
    {
        "type": "promo",
        "code": "SUMMER15",
        "kind": "percent",
        "value": 15,
        "validUntil": "2026-12-31",
        "active": True,
        "name": "Промокод SUMMER15",
    },
    {"type": "loyalty", "percent": 5, "days": 30, "name": "Лояльность"},
    {"type": "fixed", "value": 500, "threshold": 3000, "name": "500 рублей от 3000"},
    {"type": "firstOrder", "percent": 10, "name": "Первый заказ"},
    {"type": "freeDelivery", "threshold": 3000, "name": "Бесплатная доставка"},
]


def build_demo_order() -> Order:
    return Order(
        id="ORDER-42",
        customer=Customer(
            id="customer-7",
            lastPurchaseDate=date(2026, 11, 15),
            isFirstOrder=False,
        ),
        items=[
            CartItem(Product("b1", "Властелин колец", Decimal("1000"), "Книги"), 1),
            CartItem(Product("b2", "Гарри Поттер", Decimal("500"), "Книги"), 2),
            CartItem(Product("e1", "Наушники", Decimal("3000"), "Электроника"), 1),
        ],
        promoCode="summer15",
        createdAt=date(2026, 11, 27),
        deliveryCost=Decimal("400"),
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ConfigProvider.instance().set_config(DEMO_CONFIG)
    result = PricingEngine().calculate(build_demo_order())

    print("Демонстрация движка скидок")
    print(result.to_json())
    print("\nBreakdown:")
    for item in result.appliedDiscounts:
        print(f"  {item.name}: -{item.amount} ₽ ({item.reason})")
    print(f"Итого к оплате: {result.finalTotal} ₽")


if __name__ == "__main__":
    main()
