"""Обязательные модели данных и контекст одного расчёта.

Денежные значения представлены :class:`decimal.Decimal` и всегда округляются
до копеек банковским способом (``ROUND_HALF_EVEN``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_EVEN
from typing import Any, Iterable

CENT = Decimal("0.01")


def dec(value: Any) -> Decimal:
    """Convert a config value to Decimal without losing precision."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, str)):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    raise TypeError(f"Некорректное числовое значение: {value!r}")


def money(value: Any) -> Decimal:
    """Quantize a monetary value to kopecks, half to even."""
    return dec(value).quantize(CENT, rounding=ROUND_HALF_EVEN)


def fmt(value: Decimal) -> str:
    """Human-readable decimal without trailing zeroes."""
    return format(value.normalize(), "f")


def as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise TypeError(f"Некорректная дата: {value!r}")


def normalize_promo_code(code: Any) -> str | None:
    """ Promo codes are compared case-insensitively after stripping spaces. """
    if code is None:
        return None
    normalized = str(code).strip().upper()
    return normalized or None


def _require_non_negative(value: Decimal, field_name: str) -> Decimal:
    if value < 0:
        raise ValueError(f"{field_name} не может быть отрицательным: {value}")
    return value


@dataclass(frozen=True)
class Product:
    id: str | int
    name: str
    basePrice: Decimal
    category: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "basePrice", _require_non_negative(money(self.basePrice), "basePrice"))
        if not str(self.name).strip():
            raise ValueError("name товара не может быть пустым")
        if not str(self.category).strip():
            raise ValueError("category товара не может быть пустой")


@dataclass(frozen=True)
class CartItem:
    product: Product
    quantity: int

    def __post_init__(self) -> None:
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int) or self.quantity <= 0:
            raise ValueError(f"quantity должен быть целым числом больше 0: {self.quantity!r}")


@dataclass(frozen=True)
class Customer:
    id: str
    lastPurchaseDate: date | None = None
    isFirstOrder: bool = False

    def __post_init__(self) -> None:
        if self.lastPurchaseDate is not None:
            object.__setattr__(self, "lastPurchaseDate", as_date(self.lastPurchaseDate))
        object.__setattr__(self, "isFirstOrder", bool(self.isFirstOrder))


@dataclass
class Order:
    id: str
    customer: Customer
    items: list[CartItem]
    promoCode: str | None = None
    createdAt: date = field(default_factory=date.today)
    deliveryCost: Decimal = Decimal("0")

    def __post_init__(self) -> None:
        self.createdAt = as_date(self.createdAt)
        self.deliveryCost = _require_non_negative(money(self.deliveryCost), "deliveryCost")
        if self.items is None:
            self.items = []
        if not all(isinstance(item, CartItem) for item in self.items):
            raise TypeError("items должен содержать только CartItem")


@dataclass(frozen=True)
class AppliedDiscount:
    name: str
    amount: Decimal
    reason: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "amount", money(self.amount))

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "amount": float(self.amount),
            "reason": self.reason,
        }


@dataclass(frozen=True)
class PricingResult:
    baseTotal: Decimal
    appliedDiscounts: list[AppliedDiscount]
    finalTotal: Decimal

    def to_dict(self) -> dict[str, Any]:
        return {
            "baseTotal": float(self.baseTotal),
            "appliedDiscounts": [d.to_dict() for d in self.appliedDiscounts],
            "finalTotal": float(self.finalTotal),
        }

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)


@dataclass
class DiscountContext:
    """The single mutable object of one calculation.

    Strategies only ever see this object; they never talk to the engine.
    """

    order: Order
    goods_total: Decimal = field(init=False)
    delivery_cost: Decimal = field(init=False)
    applied_discounts: list[AppliedDiscount] = field(default_factory=list)
    entered_promo_code: str | None = field(init=False, default=None)
    applied_promo_code: str | None = None
    promo_used: bool = False

    def __post_init__(self) -> None:
        total = sum((money(item.product.basePrice * item.quantity) for item in self.order.items), Decimal("0"))
        self.goods_total = money(total)
        self.delivery_cost = money(self.order.deliveryCost)
        self.entered_promo_code = normalize_promo_code(self.order.promoCode)

    @property
    def current_total(self) -> Decimal:
        return money(self.goods_total + self.delivery_cost)

    def reduce_goods(self, amount: Decimal) -> Decimal:
        """Reduce the goods subtotal and return the actually applied amount."""
        actual = min(money(amount), self.goods_total)
        self.goods_total = money(self.goods_total - actual)
        return actual

    def record(self, name: str, amount: Decimal, reason: str) -> AppliedDiscount | None:
        """Add a breakdown entry only for a strictly positive discount."""
        applied = money(amount)
        if applied <= 0:
            return None
        entry = AppliedDiscount(name=name, amount=applied, reason=reason)
        self.applied_discounts.append(entry)
        return entry

    def clone(self) -> "DiscountContext":
        """A shallow snapshot used to compare discounts before applying them."""
        copy = DiscountContext.__new__(DiscountContext)
        copy.order = self.order
        copy.goods_total = self.goods_total
        copy.delivery_cost = self.delivery_cost
        copy.applied_discounts = list(self.applied_discounts)
        copy.entered_promo_code = self.entered_promo_code
        copy.applied_promo_code = self.applied_promo_code
        copy.promo_used = self.promo_used
        return copy
