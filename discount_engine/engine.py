"""PricingEngine: process only, no knowledge of concrete discount formulas."""

from __future__ import annotations

from decimal import Decimal

from .config import ConfigProvider
from .discounts import Discount, DiscountRole, DiscountStage
from .models import DiscountContext, Order, PricingResult, money

STAGE_ORDER = (
    DiscountStage.ITEMS,
    DiscountStage.PERCENT,
    DiscountStage.FIXED,
    DiscountStage.DELIVERY,
)


class PricingEngine:
    """Runs strategies in a fixed stage order and produces a breakdown.

    The engine sees only the ``Discount`` abstraction.  It reads ``stage`` and
    ``role`` metadata declared by that abstraction; it never checks a concrete
    class or parses a ``type`` string.
    """

    def __init__(self, strategies: list[Discount] | None = None) -> None:
        self._strategies = strategies

    def calculate(self, order: Order, strategies: list[Discount] | None = None) -> PricingResult:
        if not isinstance(order, Order):
            raise TypeError("calculate() ожидает Order")
        if strategies is None:
            strategies = self._strategies
        if strategies is None:
            strategies = ConfigProvider.instance().build_strategies()

        context = DiscountContext(order)
        base_total = money(context.goods_total + context.delivery_cost)

        grouped: dict[DiscountStage, list[Discount]] = {stage: [] for stage in STAGE_ORDER}
        for strategy in strategies:
            grouped[strategy.stage].append(strategy)

        for stage in STAGE_ORDER:
            if stage is DiscountStage.PERCENT:
                self._run_percent_stage(grouped[stage], context)
            else:
                for strategy in grouped[stage]:
                    strategy.apply(context)

        final_total = money(context.goods_total + context.delivery_cost)
        if final_total < 0:
            final_total = money(0)
        return PricingResult(
            baseTotal=base_total,
            appliedDiscounts=list(context.applied_discounts),
            finalTotal=final_total,
        )

    def _run_percent_stage(self, strategies: list[Discount], context: DiscountContext) -> None:
        """Resolve 'percent promo vs ordinary percent' before applying anything.

        Benefits are computed on snapshots starting from the same current
        goods subtotal.  A tie is won by the promo code.  Loyalty and first
        order discounts carry their own roles and are never skipped.
        """
        ordinary = [s for s in strategies if s.role is DiscountRole.ORDINARY_PERCENT]
        promos = [s for s in strategies if s.role is DiscountRole.PROMO_PERCENT]

        promo = None
        promo_benefit = Decimal("0")
        for candidate in promos:
            snapshot = context.clone()
            entry = candidate.apply(snapshot)
            if entry is not None:
                promo = candidate
                promo_benefit = entry.amount
                break

        ordinary_benefit = Decimal("0")
        if ordinary:
            snapshot = context.clone()
            for strategy in ordinary:
                entry = strategy.apply(snapshot)
                if entry is not None:
                    ordinary_benefit += entry.amount

        skipped: set[int] = set()
        if promo is not None:
            if promo_benefit >= ordinary_benefit:
                skipped.update(id(s) for s in ordinary)
            else:
                skipped.add(id(promo))

        for strategy in strategies:
            if id(strategy) in skipped:
                continue
            strategy.apply(context)
