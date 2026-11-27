"""Интеграционные тесты порядка, комбинирования, breakdown и расширения."""

from __future__ import annotations

import unittest
from datetime import timedelta
from decimal import Decimal

from discount_engine import (
    ConfigProvider,
    Discount,
    DiscountContext,
    DiscountFactory,
    DiscountRegistry,
    DiscountRole,
    DiscountStage,
    FirstOrderDiscount,
    FixedDiscount,
    FreeDeliveryDiscount,
    LoyaltyDiscount,
    PercentDiscount,
    PricingEngine,
    PromoDiscount,
    ThreeForTwoDiscount,
)

from tests.helpers import DEFAULT_CREATED, item, make_order


class EngineTests(unittest.TestCase):
    def test_three_for_two_runs_before_percent(self) -> None:
        strategies = [
            PercentDiscount(10, "Осенняя распродажа"),
            ThreeForTwoDiscount("Книги"),
        ]
        order = make_order([item("1000", 1, pid="b1"), item("500", 2, pid="b2")])
        result = PricingEngine().calculate(order, strategies=strategies)

        self.assertEqual(Decimal("2000.00"), result.baseTotal)
        self.assertEqual(Decimal("1350.00"), result.finalTotal)
        self.assertEqual(["3 по цене 2", "Осенняя распродажа"], [d.name for d in result.appliedDiscounts])
        self.assertEqual([Decimal("500.00"), Decimal("150.00")], [d.amount for d in result.appliedDiscounts])

    def test_promo_wins_when_benefit_is_equal(self) -> None:
        strategies = [PercentDiscount(10, "Осенняя распродажа"), PromoDiscount("SAVE10", "percent", 10)]
        result = PricingEngine().calculate(make_order([item("1000")], promo="SAVE10"), strategies=strategies)

        self.assertEqual(Decimal("900.00"), result.finalTotal)
        self.assertEqual(["Промокод SAVE10"], [d.name for d in result.appliedDiscounts])

    def test_promo_wins_when_benefit_is_greater(self) -> None:
        strategies = [PercentDiscount(10, "Осенняя распродажа"), PromoDiscount("SAVE15", "percent", 15)]
        result = PricingEngine().calculate(make_order([item("1000")], promo="SAVE15"), strategies=strategies)

        self.assertEqual(Decimal("850.00"), result.finalTotal)
        self.assertEqual(Decimal("150.00"), result.appliedDiscounts[0].amount)
        self.assertNotIn("Осенняя распродажа", [d.name for d in result.appliedDiscounts])

    def test_ordinary_percent_wins_when_benefit_is_greater(self) -> None:
        strategies = [PercentDiscount(20, "Осенняя распродажа"), PromoDiscount("SAVE5", "percent", 5)]
        result = PricingEngine().calculate(make_order([item("1000")], promo="SAVE5"), strategies=strategies)

        self.assertEqual(Decimal("800.00"), result.finalTotal)
        self.assertEqual(["Осенняя распродажа"], [d.name for d in result.appliedDiscounts])

    def test_fixed_promo_does_not_conflict_with_ordinary_percent(self) -> None:
        strategies = [PercentDiscount(10, "Осенняя распродажа"), PromoDiscount("GIFT300", "fixed", 300)]
        result = PricingEngine().calculate(make_order([item("1000")], promo="GIFT300"), strategies=strategies)

        self.assertEqual(Decimal("600.00"), result.finalTotal)
        self.assertEqual(["Осенняя распродажа", "Промокод GIFT300"], [d.name for d in result.appliedDiscounts])

    def test_loyalty_and_first_order_combine_with_promo(self) -> None:
        strategies = [
            PromoDiscount("SAVE15", "percent", 15),
            LoyaltyDiscount(5, 30),
            FirstOrderDiscount(10),
        ]
        order = make_order(
            [item("1000")],
            promo="SAVE15",
            last_purchase=DEFAULT_CREATED - timedelta(days=12),
            first=True,
        )
        result = PricingEngine().calculate(order, strategies=strategies)

        self.assertEqual(Decimal("726.75"), result.finalTotal)
        self.assertEqual([Decimal("150.00"), Decimal("42.50"), Decimal("80.75")], [d.amount for d in result.appliedDiscounts])
        self.assertEqual(["Промокод SAVE15", "Лояльность", "Первый заказ"], [d.name for d in result.appliedDiscounts])

    def test_discount_never_goes_below_zero(self) -> None:
        strategies = [FixedDiscount(10000, 0, "Огромная скидка")]
        result = PricingEngine().calculate(make_order([item("500")]), strategies=strategies)

        self.assertEqual(Decimal("500.00"), result.appliedDiscounts[0].amount)
        self.assertEqual(Decimal("0.00"), result.finalTotal)

    def test_engine_rounds_half_to_even(self) -> None:
        result = PricingEngine().calculate(make_order([item("1.05")]), strategies=[PercentDiscount(50)])

        self.assertEqual(Decimal("0.52"), result.appliedDiscounts[0].amount)
        self.assertEqual(Decimal("0.53"), result.finalTotal)

    def test_fixed_threshold_is_inclusive(self) -> None:
        result = PricingEngine().calculate(
            make_order([item("3000")]), strategies=[FixedDiscount(500, 3000)]
        )
        self.assertEqual(Decimal("2500.00"), result.finalTotal)

    def test_free_delivery_threshold_is_strict(self) -> None:
        engine = PricingEngine()
        equal = engine.calculate(make_order([item("3000")], delivery="400"), strategies=[FreeDeliveryDiscount(3000)])
        greater = engine.calculate(make_order([item("3000.01")], delivery="400"), strategies=[FreeDeliveryDiscount(3000)])

        self.assertEqual(Decimal("3400.00"), equal.finalTotal)
        self.assertEqual([], equal.appliedDiscounts)
        self.assertEqual(Decimal("3000.01"), greater.finalTotal)
        self.assertEqual(Decimal("400.00"), greater.appliedDiscounts[0].amount)

    def test_empty_cart_keeps_delivery_only(self) -> None:
        strategies = [
            ThreeForTwoDiscount("Книги"),
            PercentDiscount(10),
            PromoDiscount("SAVE10", "percent", 10),
            FixedDiscount(500, 0),
            FreeDeliveryDiscount(0),
        ]
        result = PricingEngine().calculate(make_order(delivery="100", promo="SAVE10"), strategies=strategies)

        self.assertEqual(Decimal("100.00"), result.baseTotal)
        self.assertEqual(Decimal("100.00"), result.finalTotal)
        self.assertEqual([], result.appliedDiscounts)

    def test_unknown_promo_is_ignored_and_ordinary_percent_applies(self) -> None:
        strategies = [PercentDiscount(10, "Осенняя распродажа"), PromoDiscount("SAVE10", "percent", 15)]
        result = PricingEngine().calculate(make_order([item("1000")], promo="NOPE"), strategies=strategies)

        self.assertEqual(["Осенняя распродажа"], [d.name for d in result.appliedDiscounts])
        self.assertEqual(Decimal("900.00"), result.finalTotal)

    def test_full_breakdown_order_amounts_and_reasons(self) -> None:
        strategies = [
            ThreeForTwoDiscount("Книги"),
            PercentDiscount(10, "Осенняя распродажа"),
            PromoDiscount("SUMMER15", "percent", 15, validUntil=DEFAULT_CREATED),
            LoyaltyDiscount(5, 30),
            FixedDiscount(500, 3000, "500 рублей от 3000"),
            FirstOrderDiscount(10),
            FreeDeliveryDiscount(3000),
        ]
        order = make_order(
            [
                item("1000", 1, pid="b1"),
                item("500", 2, pid="b2"),
                item("3000", 1, category="Электроника", pid="e1"),
            ],
            delivery="400",
            promo="summer15",
            last_purchase=DEFAULT_CREATED - timedelta(days=12),
        )
        result = PricingEngine().calculate(order, strategies=strategies)

        self.assertEqual(Decimal("5400.00"), result.baseTotal)
        self.assertEqual(Decimal("3133.75"), result.finalTotal)
        self.assertEqual(
            ["3 по цене 2", "Промокод SUMMER15", "Лояльность", "500 рублей от 3000", "Бесплатная доставка"],
            [d.name for d in result.appliedDiscounts],
        )
        self.assertEqual(
            [Decimal("500.00"), Decimal("675.00"), Decimal("191.25"), Decimal("500.00"), Decimal("400.00")],
            [d.amount for d in result.appliedDiscounts],
        )
        self.assertTrue(all(d.reason for d in result.appliedDiscounts))
        self.assertIn("Книги", result.appliedDiscounts[0].reason)
        self.assertIn("12 дней назад", result.appliedDiscounts[2].reason)

    def test_config_provider_json_and_singletons(self) -> None:
        provider = ConfigProvider.instance()
        self.assertIs(provider, ConfigProvider.instance())
        self.assertIs(DiscountRegistry.instance(), DiscountRegistry.instance())

        original = provider.get_config()
        try:
            provider.set_config('[{"type": "percent", "value": 25, "name": "Распродажа"}]')
            strategies = provider.build_strategies()
            self.assertEqual(1, len(strategies))
            result = PricingEngine().calculate(make_order([item("200")]))
            self.assertEqual(Decimal("150.00"), result.finalTotal)
        finally:
            provider.set_config(original)

    def test_factory_rejects_invalid_configuration(self) -> None:
        factory = DiscountFactory()
        with self.assertRaises(ValueError):
            factory.create({"type": "unknown"})
        with self.assertRaises(ValueError):
            factory.create({"type": "threeForTwo"})
        with self.assertRaises(ValueError):
            factory.create({"type": "percent", "value": -10})
        with self.assertRaises(ValueError):
            factory.create(["percent", 10])  # type: ignore[arg-type]

    def test_new_discount_can_be_registered_without_changing_engine(self) -> None:
        class RublePerItemDiscount(Discount):
            stage = DiscountStage.FIXED
            role = DiscountRole.FIXED

            def __init__(self, name: str) -> None:
                super().__init__(name)

            def apply(self, context: DiscountContext):
                amount = context.reduce_goods(Decimal(len(context.order.items)))
                return context.record(self.name, amount, "Тестовая скидка")

        registry = DiscountRegistry.instance()
        registry.register("rublePerItem", lambda config: RublePerItemDiscount(config.get("name", "За единицу")))

        strategy = DiscountFactory(registry).create({"type": "rublePerItem", "name": "Скидка за позицию"})
        result = PricingEngine().calculate(make_order([item("100"), item("200")]), strategies=[strategy])

        self.assertIsInstance(strategy, RublePerItemDiscount)
        self.assertEqual(Decimal("298.00"), result.finalTotal)
        self.assertEqual(["Скидка за позицию"], [d.name for d in result.appliedDiscounts])


if __name__ == "__main__":
    unittest.main()
