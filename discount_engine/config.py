"""Singleton configuration provider (in-memory only)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from copy import deepcopy
from typing import Any

from .discounts import Discount
from .factory import DiscountFactory

DEFAULT_CONFIG: list[dict[str, Any]] = [
    {"type": "threeForTwo", "category": "Книги", "name": "3 по цене 2"},
    {"type": "percent", "value": 10, "name": "Осенняя распродажа"},
    {
        "type": "promo",
        "code": "WELCOME10",
        "kind": "percent",
        "value": 10,
        "active": True,
        "name": "Промокод WELCOME10",
    },
    {"type": "loyalty", "percent": 5, "days": 30, "name": "Лояльность"},
    {"type": "fixed", "value": 500, "threshold": 3000, "name": "500 рублей от 3000"},
    {"type": "firstOrder", "percent": 10, "name": "Первый заказ"},
    {"type": "freeDelivery", "threshold": 5000, "name": "Бесплатная доставка"},
]


class ConfigProvider:
    """Singleton holding discount configuration. No per-order state here."""

    _instance: "ConfigProvider | None" = None

    def __new__(cls) -> "ConfigProvider":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @classmethod
    def instance(cls) -> "ConfigProvider":
        return cls()

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        self._initialized = True
        self._config: list[dict[str, Any]] = deepcopy(DEFAULT_CONFIG)
        self._factory = DiscountFactory()

    def get_config(self) -> list[dict[str, Any]]:
        return deepcopy(self._config)

    def set_config(self, configs: list[Mapping[str, Any]] | str) -> None:
        """Accept a list of dicts or a JSON string."""
        if isinstance(configs, str):
            configs = json.loads(configs)
        if not isinstance(configs, list) or not all(isinstance(c, Mapping) for c in configs):
            raise ValueError("конфигурация должна быть списком словарей или JSON-строкой")
        self._config = deepcopy(list(configs))

    def build_strategies(self) -> list[Discount]:
        return self._factory.create_all(self._config)
