"""Расширяемый движок скидок для маркетплейса «Штучки-Дрючки»."""

from .config import ConfigProvider, DEFAULT_CONFIG
from .discounts import (
    Discount,
    DiscountRole,
    DiscountStage,
    FirstOrderDiscount,
    FixedDiscount,
    FreeDeliveryDiscount,
    LoyaltyDiscount,
    PercentDiscount,
    PromoDiscount,
    ThreeForTwoDiscount,
)
from .engine import PricingEngine, STAGE_ORDER
from .factory import DiscountFactory, DiscountRegistry, normalize_type
from .models import (
    AppliedDiscount,
    CartItem,
    Customer,
    DiscountContext,
    Order,
    PricingResult,
    Product,
    as_date,
    money,
    normalize_promo_code,
)

__all__ = [
    "AppliedDiscount",
    "CartItem",
    "ConfigProvider",
    "Customer",
    "DEFAULT_CONFIG",
    "Discount",
    "DiscountContext",
    "DiscountFactory",
    "DiscountRegistry",
    "DiscountRole",
    "DiscountStage",
    "FirstOrderDiscount",
    "FixedDiscount",
    "FreeDeliveryDiscount",
    "LoyaltyDiscount",
    "Order",
    "PercentDiscount",
    "PricingEngine",
    "PricingResult",
    "Product",
    "PromoDiscount",
    "STAGE_ORDER",
    "ThreeForTwoDiscount",
    "as_date",
    "money",
    "normalize_promo_code",
    "normalize_type",
]
