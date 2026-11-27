"""Unit-тесты каждой стратегии: позитивный и негативный сценарий."""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal

from discount_engine import (
    DiscountContext,
    FirstOrderDiscount,
    FixedDiscount,
    FreeDeliveryDiscount,
    LoyaltyDiscount,
    PercentDiscount,
    PromoDiscount,
    ThreeForTwoDiscount,
)

from tests.helpers import DEFAULT_CREATED, item, make_order


class StrategyTests(unittest.TestCase):
    def test_percent_applies(self) -> None:
        context = DiscountContext(make_order([item("1000")]))
        result = PercentDiscount(10, "Осенняя распродажа").apply(context)

        self.assertIsNotNone(result)
        self.assertEqual(Decimal("100.00"), result.amount)
        self.assertEqual(Decimal("900.00"), context.goods_total)
        self.assertEqual("Осенняя распродажа", result.name)
        self.assertIn("10%", result.reason)

    def test_percent_does_not_apply_without_goods(self) -> None:
        context = DiscountContext(make_order())
        self.assertIsNone(PercentDiscount(10).apply(context))
        self.assertEqual([], context.applied_discounts)

    def test_fixed_applies_at_threshold(self) -> None:
        context = DiscountContext(make_order([item("3000")]))
        result = FixedDiscount(500, 3000, "500 от 3000").apply(context)

        self.assertIsNotNone(result)
        self.assertEqual(Decimal("500.00"), result.amount)
        self.assertEqual(Decimal("2500.00"), context.goods_total)

    def test_fixed_does_not_apply_below_threshold(self) -> None:
        context = DiscountContext(make_order([item("2999.99")]))
        self.assertIsNone(FixedDiscount(500, 3000).apply(context))
        self.assertEqual(Decimal("2999.99"), context.goods_total)

    def test_three_for_two_frees_cheapest_units(self) -> None:
        items = [
            item("1000", 1, pid="b1"),
            item("500", 2, pid="b2"),
            item("300", 1, pid="b3"),
            item("200", 2, pid="b4"),
        ]
        context = DiscountContext(make_order(items))
        result = ThreeForTwoDiscount("Книги").apply(context)

        self.assertIsNotNone(result)
        self.assertEqual(Decimal("400.00"), result.amount)  # 6 единиц -> 2 бесплатные (200 + 200)
        self.assertEqual(Decimal("2300.00"), context.goods_total)
        self.assertIn("6 единиц, 2 бесплатно", result.reason)

    def test_three_for_two_ignores_other_categories(self) -> None:
        context = DiscountContext(make_order([item("100", 3, category="Электроника")]))
        self.assertIsNone(ThreeForTwoDiscount("Книги").apply(context))

    def test_three_for_two_does_not_apply_for_two_units(self) -> None:
        context = DiscountContext(make_order([item("100", 2)]))
        self.assertIsNone(ThreeForTwoDiscount("Книги").apply(context))

    def test_promo_percent_applies_case_insensitively_on_expiry_date(self) -> None:
        order = make_order([item("1000")], promo="save10")
        context = DiscountContext(order)
        promo = PromoDiscount(
            "SAVE10",
            "percent",
            10,
            validUntil=DEFAULT_CREATED,
            name="Промокод SAVE10",
        )

        result = promo.apply(context)
        self.assertIsNotNone(result)
        self.assertEqual(Decimal("100.00"), result.amount)
        self.assertEqual("SAVE10", context.applied_promo_code)
        self.assertTrue(context.promo_used)

    def test_promo_fixed_applies_without_threshold(self) -> None:
        context = DiscountContext(make_order([item("1000")], promo="GIFT300"))
        result = PromoDiscount("GIFT300", "fixed", 300).apply(context)

        self.assertIsNotNone(result)
        self.assertEqual(Decimal("300.00"), result.amount)
        self.assertEqual(Decimal("700.00"), context.goods_total)

    def test_unknown_promo_does_not_apply(self) -> None:
        context = DiscountContext(make_order([item("1000")], promo="WRONG"))
        self.assertIsNone(PromoDiscount("SAVE10", "percent", 10).apply(context))
        self.assertIsNone(context.applied_promo_code)

    def test_expired_promo_does_not_apply(self) -> None:
        context = DiscountContext(make_order([item("1000")], promo="SAVE10"))
        promo = PromoDiscount(
            "SAVE10",
            "percent",
            10,
            validUntil=DEFAULT_CREATED - timedelta(days=1),
        )
        self.assertIsNone(promo.apply(context))

    def test_inactive_promo_does_not_apply(self) -> None:
        context = DiscountContext(make_order([item("1000")], promo="SAVE10"))
        self.assertIsNone(PromoDiscount("SAVE10", "percent", 10, active=False).apply(context))

    def test_promo_is_single_use_within_calculation(self) -> None:
        context = DiscountContext(make_order([item("1000")], promo="SAVE10"))
        promo = PromoDiscount("SAVE10", "percent", 10)

        self.assertIsNotNone(promo.apply(context))
        self.assertIsNone(promo.apply(context))

    def test_loyalty_inclusive_30_days(self) -> None:
        order = make_order([item("1000")], last_purchase=DEFAULT_CREATED - timedelta(days=30))
        result = LoyaltyDiscount(5, 30).apply(DiscountContext(order))

        self.assertIsNotNone(result)
        self.assertEqual(Decimal("50.00"), result.amount)
        self.assertIn("30 дней назад", result.reason)

    def test_loyalty_31_days_does_not_apply(self) -> None:
        order = make_order([item("1000")], last_purchase=DEFAULT_CREATED - timedelta(days=31))
        self.assertIsNone(LoyaltyDiscount(5, 30).apply(DiscountContext(order)))

    def test_loyalty_future_purchase_does_not_apply(self) -> None:
        order = make_order([item("1000")], last_purchase=DEFAULT_CREATED + timedelta(days=1))
        self.assertIsNone(LoyaltyDiscount(5, 30).apply(DiscountContext(order)))

    def test_loyalty_without_purchase_does_not_apply(self) -> None:
        self.assertIsNone(LoyaltyDiscount(5, 30).apply(DiscountContext(make_order([item("1000")]))))

    def test_first_order_applies(self) -> None:
        result = FirstOrderDiscount(10).apply(DiscountContext(make_order([item("1000")], first=True)))
        self.assertIsNotNone(result)
        self.assertEqual(Decimal("100.00"), result.amount)

    def test_first_order_does_not_apply(self) -> None:
        self.assertIsNone(FirstOrderDiscount(10).apply(DiscountContext(make_order([item("1000")]))))

    def test_free_delivery_requires_strictly_greater_subtotal(self) -> None:
        context = DiscountContext(make_order([item("5000")], delivery="400"))
        self.assertIsNone(FreeDeliveryDiscount(5000).apply(context))
        self.assertEqual(Decimal("400.00"), context.delivery_cost)

    def test_free_delivery_applies(self) -> None:
        context = DiscountContext(make_order([item("5000.01")], delivery="400"))
        result = FreeDeliveryDiscount(5000).apply(context)

        self.assertIsNotNone(result)
        self.assertEqual(Decimal("400.00"), result.amount)
        self.assertEqual(Decimal("0.00"), context.delivery_cost)

    def test_free_delivery_does_not_apply_without_delivery_cost(self) -> None:
        context = DiscountContext(make_order([item("6000")]))
        self.assertIsNone(FreeDeliveryDiscount(5000).apply(context))

    def test_rounding_half_to_even(self) -> None:
        # 1.05 * 50% = 0.525 -> 0.52 (чётная цифра), 1.15 * 50% = 0.575 -> 0.58.
        first = DiscountContext(make_order([item("1.05")]))
        second = DiscountContext(make_order([item("1.15")]))
        percent = PercentDiscount(50)

        first_result = percent.apply(first)
        second_result = percent.apply(second)

        self.assertIsNotNone(first_result)
        self.assertIsNotNone(second_result)
        self.assertEqual(Decimal("0.52"), first_result.amount)
        self.assertEqual(Decimal("0.58"), second_result.amount)
        self.assertEqual(Decimal("0.53"), first.current_total)


if __name__ == "__main__":
    unittest.main()
