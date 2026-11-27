"""Factory + Singleton registry: configuration data becomes strategies."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from .discounts import (
    Discount,
    FirstOrderDiscount,
    FixedDiscount,
    FreeDeliveryDiscount,
    LoyaltyDiscount,
    PercentDiscount,
    PromoDiscount,
    ThreeForTwoDiscount,
)

Creator = Callable[[Mapping[str, Any]], Discount]

_TYPE_ALIASES = {
    "percent": "percent",
    "percentage": "percent",
    "процент": "percent",
    "fixed": "fixed",
    "фиксированная": "fixed",
    "threefortwo": "threeForTwo",
    "three_for_two": "threeForTwo",
    "3for2": "threeForTwo",
    "promo": "promo",
    "промокод": "promo",
    "loyalty": "loyalty",
    "лояльность": "loyalty",
    "freedelivery": "freeDelivery",
    "free_delivery": "freeDelivery",
    "firstorder": "firstOrder",
    "first_order": "firstOrder",
}


def normalize_type(type_name: Any) -> str:
    key = str(type_name).strip().lower().replace(" ", "")
    return _TYPE_ALIASES.get(key, str(type_name).strip())


def _require(config: Mapping[str, Any], key: str) -> Any:
    if key not in config:
        raise KeyError(f"отсутствует обязательное поле {key!r}")
    return config[key]


def _create_percent(config: Mapping[str, Any]) -> Discount:
    value = config.get("value", config.get("percent"))
    if value is None:
        raise KeyError("отсутствует обязательное поле 'value'")
    return PercentDiscount(value, name=config.get("name") or "Процентная скидка")


def _create_fixed(config: Mapping[str, Any]) -> Discount:
    return FixedDiscount(
        value=_require(config, "value"),
        threshold=config.get("threshold", 0),
        name=config.get("name") or "Фиксированная скидка",
    )


def _create_three_for_two(config: Mapping[str, Any]) -> Discount:
    return ThreeForTwoDiscount(
        category=_require(config, "category"),
        name=config.get("name") or "3 по цене 2",
    )


def _create_promo(config: Mapping[str, Any]) -> Discount:
    valid_until = config.get("validUntil", config.get("valid_until", config.get("expiresAt")))
    return PromoDiscount(
        code=_require(config, "code"),
        kind=_require(config, "kind"),
        value=_require(config, "value"),
        validUntil=valid_until,
        active=config.get("active", True),
        name=config.get("name"),
    )


def _create_loyalty(config: Mapping[str, Any]) -> Discount:
    return LoyaltyDiscount(
        percent=config.get("percent", 5),
        days=config.get("days", 30),
        name=config.get("name") or "Лояльность",
    )


def _create_free_delivery(config: Mapping[str, Any]) -> Discount:
    return FreeDeliveryDiscount(
        threshold=_require(config, "threshold"),
        name=config.get("name") or "Бесплатная доставка",
    )


def _create_first_order(config: Mapping[str, Any]) -> Discount:
    return FirstOrderDiscount(
        percent=config.get("percent", 10),
        name=config.get("name") or "Первый заказ",
    )


DEFAULT_CREATORS: dict[str, Creator] = {
    "percent": _create_percent,
    "fixed": _create_fixed,
    "threeForTwo": _create_three_for_two,
    "promo": _create_promo,
    "loyalty": _create_loyalty,
    "freeDelivery": _create_free_delivery,
    "firstOrder": _create_first_order,
}


class DiscountRegistry:
    """Singleton registry of factory creators. Never stores order state."""

    _instance: "DiscountRegistry | None" = None

    def __new__(cls) -> "DiscountRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @classmethod
    def instance(cls) -> "DiscountRegistry":
        return cls()

    def __init__(self) -> None:
        if getattr(self, "_creators", None) is None:
            self._creators: dict[str, Creator] = dict(DEFAULT_CREATORS)

    def register(self, type_name: str, creator: Creator) -> None:
        if not callable(creator):
            raise TypeError("creator должен быть вызываемым объектом")
        self._creators[normalize_type(type_name)] = creator

    def get(self, type_name: Any) -> Creator | None:
        return self._creators.get(normalize_type(type_name))

    @property
    def types(self) -> tuple[str, ...]:
        return tuple(sorted(self._creators))


class DiscountFactory:
    """Turns configuration dictionaries into strategy objects."""

    def __init__(self, registry: DiscountRegistry | None = None) -> None:
        self.registry = registry or DiscountRegistry.instance()

    def create(self, config: Mapping[str, Any]) -> Discount:
        if not isinstance(config, Mapping):
            raise ValueError(f"конфигурация скидки должна быть словарём: {config!r}")
        type_name = config.get("type")
        creator = self.registry.get(type_name)
        if creator is None:
            raise ValueError(f"Неизвестный тип скидки: {type_name!r}")
        try:
            return creator(config)
        except (KeyError, ValueError, TypeError, ArithmeticError) as exc:
            raise ValueError(f"Некорректная конфигурация скидки {type_name!r}: {exc}") from exc

    def create_all(self, configs: list[Mapping[str, Any]]) -> list[Discount]:
        return [self.create(config) for config in configs]
