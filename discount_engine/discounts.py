"""Concrete discount strategies.

Each strategy implements the single :class:`Discount` contract and receives
only a :class:`DiscountContext`.  The pricing engine never inspects a concrete
class: it groups strategies by ``stage`` and resolves conflicts by ``role``,
both of which are part of the abstraction itself.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal
from enum import Enum

from .models import (
    AppliedDiscount,
    DiscountContext,
    as_date,
    dec,
    fmt,
    money,
    normalize_promo_code,
)


class DiscountStage(str, Enum):
    ITEMS = "items"
    PERCENT = "percent"
    FIXED = "fixed"
    DELIVERY = "delivery"


class DiscountRole(str, Enum):
    """Conflict-resolution metadata exposed by every strategy."""

    THREE_FOR_TWO = "threeForTwo"
    ORDINARY_PERCENT = "percent"
    LOYALTY = "loyalty"
    FIRST_ORDER = "firstOrder"
    PROMO_PERCENT = "promoPercent"
    FIXED = "fixed"
    PROMO_FIXED = "promoFixed"
    FREE_DELIVERY = "freeDelivery"


def _percent_amount(total: Decimal, percent: Decimal) -> Decimal:
    return money(total * percent / Decimal("100"))


class Discount(ABC):
    """Common contract for all discounts."""

    stage: DiscountStage
    role: DiscountRole

    def __init__(self, name: str) -> None:
        self.name = name

    @abstractmethod
    def apply(self, context: DiscountContext) -> AppliedDiscount | None:
        """Apply the rule to the context; return None when not applicable."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}(name={self.name!r})"


class PercentDiscount(Discount):
    stage = DiscountStage.PERCENT
    role = DiscountRole.ORDINARY_PERCENT

    def __init__(self, percent: Decimal | int | str, name: str = "Процентная скидка") -> None:
        super().__init__(name)
        self.percent = dec(percent)
        if self.percent < 0:
            raise ValueError("percent не может быть отрицательным")

    def apply(self, context: DiscountContext) -> AppliedDiscount | None:
        if context.goods_total <= 0:
            return None
        amount = context.reduce_goods(_percent_amount(context.goods_total, self.percent))
        return context.record(self.name, amount, f"{fmt(self.percent)}% от текущей суммы товаров")


class FixedDiscount(Discount):
    stage = DiscountStage.FIXED
    role = DiscountRole.FIXED

    def __init__(
        self,
        value: Decimal | int | str,
        threshold: Decimal | int | str = 0,
        name: str = "Фиксированная скидка",
    ) -> None:
        super().__init__(name)
        self.value = money(value)
        self.threshold = money(threshold)
        if self.value < 0 or self.threshold < 0:
            raise ValueError("value и threshold не могут быть отрицательными")

    def apply(self, context: DiscountContext) -> AppliedDiscount | None:
        if context.goods_total < self.threshold or context.goods_total <= 0:
            return None
        amount = context.reduce_goods(self.value)
        return context.record(
            self.name,
            amount,
            f"{fmt(self.value)} ₽ при сумме товаров от {fmt(self.threshold)}",
        )


class ThreeForTwoDiscount(Discount):
    stage = DiscountStage.ITEMS
    role = DiscountRole.THREE_FOR_TWO

    def __init__(self, category: str, name: str = "3 по цене 2") -> None:
        super().__init__(name)
        if not str(category).strip():
            raise ValueError("category не может быть пустой")
        self.category = category

    def apply(self, context: DiscountContext) -> AppliedDiscount | None:
        unit_prices = [
            item.product.basePrice
            for item in context.order.items
            if item.product.category == self.category
            for _ in range(item.quantity)
        ]
        free_units = len(unit_prices) // 3
        if free_units <= 0:
            return None
        unit_prices.sort()
        amount = context.reduce_goods(money(sum(unit_prices[:free_units], Decimal("0"))))
        return context.record(
            self.name,
            amount,
            f"Категория {self.category}: {len(unit_prices)} единиц, {free_units} бесплатно",
        )


class PromoDiscount(Discount):
    """A single-use promo code, either percent-based or fixed."""

    _PERCENT_KINDS = {"percent", "percentage", "процент", "процентная"}
    _FIXED_KINDS = {"fixed", "фикс", "фиксированная"}

    def __init__(
        self,
        code: str,
        kind: str,
        value: Decimal | int | str,
        validUntil: str | None = None,
        active: bool = True,
        name: str | None = None,
    ) -> None:
        normalized_code = normalize_promo_code(code)
        if not normalized_code:
            raise ValueError("code промокода не может быть пустым")
        kind_key = str(kind).strip().lower()
        if kind_key in self._PERCENT_KINDS:
            self.stage = DiscountStage.PERCENT
            self.role = DiscountRole.PROMO_PERCENT
        elif kind_key in self._FIXED_KINDS:
            self.stage = DiscountStage.FIXED
            self.role = DiscountRole.PROMO_FIXED
        else:
            raise ValueError(f"Неизвестный вид промокода: {kind!r}")
        super().__init__(name or f"Промокод {normalized_code}")
        self.code = normalized_code
        self.value = money(value)
        if self.value < 0:
            raise ValueError("value промокода не может быть отрицательным")
        self.validUntil = as_date(validUntil) if validUntil is not None else None
        self.active = bool(active)

    def is_applicable(self, context: DiscountContext) -> bool:
        if not self.active or context.promo_used:
            return False
        if normalize_promo_code(context.order.promoCode) != self.code:
            return False
        if self.validUntil is not None and as_date(context.order.createdAt) > self.validUntil:
            return False
        return True

    def apply(self, context: DiscountContext) -> AppliedDiscount | None:
        if not self.is_applicable(context):
            return None
        if self.role is DiscountRole.PROMO_PERCENT:
            if context.goods_total <= 0:
                return None
            amount = context.reduce_goods(_percent_amount(context.goods_total, self.value))
            reason = f"Промокод {self.code}: {fmt(self.value)}%"
        else:
            amount = context.reduce_goods(self.value)
            reason = f"Промокод {self.code}: {fmt(self.value)} ₽"
        entry = context.record(self.name, amount, reason)
        if entry is not None:
            context.promo_used = True
            context.applied_promo_code = self.code
        return entry


class LoyaltyDiscount(Discount):
    stage = DiscountStage.PERCENT
    role = DiscountRole.LOYALTY

    def __init__(
        self,
        percent: Decimal | int | str = 5,
        days: int = 30,
        name: str = "Лояльность",
    ) -> None:
        super().__init__(name)
        self.percent = dec(percent)
        if self.percent < 0 or days < 0:
            raise ValueError("percent и days не могут быть отрицательными")
        self.days = int(days)

    def apply(self, context: DiscountContext) -> AppliedDiscount | None:
        last = context.order.customer.lastPurchaseDate
        if last is None or context.goods_total <= 0:
            return None
        days_ago = (as_date(context.order.createdAt) - as_date(last)).days
        if days_ago < 0 or days_ago > self.days:
            return None
        amount = context.reduce_goods(_percent_amount(context.goods_total, self.percent))
        return context.record(self.name, amount, f"Последняя покупка была {days_ago} дней назад")


class FirstOrderDiscount(Discount):
    stage = DiscountStage.PERCENT
    role = DiscountRole.FIRST_ORDER

    def __init__(
        self,
        percent: Decimal | int | str = 10,
        name: str = "Первый заказ",
    ) -> None:
        super().__init__(name)
        self.percent = dec(percent)
        if self.percent < 0:
            raise ValueError("percent не может быть отрицательным")

    def apply(self, context: DiscountContext) -> AppliedDiscount | None:
        if not context.order.customer.isFirstOrder or context.goods_total <= 0:
            return None
        amount = context.reduce_goods(_percent_amount(context.goods_total, self.percent))
        return context.record(self.name, amount, "Первый заказ: скидка на первую покупку")


class FreeDeliveryDiscount(Discount):
    stage = DiscountStage.DELIVERY
    role = DiscountRole.FREE_DELIVERY

    def __init__(
        self,
        threshold: Decimal | int | str,
        name: str = "Бесплатная доставка",
    ) -> None:
        super().__init__(name)
        self.threshold = money(threshold)
        if self.threshold < 0:
            raise ValueError("threshold не может быть отрицательным")

    def apply(self, context: DiscountContext) -> AppliedDiscount | None:
        if context.goods_total <= self.threshold or context.delivery_cost <= 0:
            return None
        amount = context.delivery_cost
        context.delivery_cost = money(0)
        return context.record(
            self.name,
            amount,
            f"Сумма товаров больше {fmt(self.threshold)}: доставка бесплатно",
        )
