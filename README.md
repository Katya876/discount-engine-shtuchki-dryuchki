# Движок скидок маркетплейса «Штучки-Дрючки»

Учебный проект по ООП и паттернам проектирования. Язык — **Python 3.10+**, только стандартная библиотека (внешние пакеты не нужны).

Цель: вынести бизнес-правила скидок из ядра расчёта заказа. `PricingEngine` отвечает только за *процесс* (порядок этапов и выбор между конфликтующими скидками), а формулы живут в отдельных классах-стратегиях.

---

## 1. Структура проекта

```
.
├── discount_engine/
│   ├── __init__.py       # публичный API пакета
│   ├── models.py         # Product, CartItem, Customer, Order, DiscountContext,
│   │                     # AppliedDiscount, PricingResult + работа с Decimal/датами
│   ├── discounts.py      # абстракция Discount и 7 конкретных стратегий
│   ├── factory.py        # DiscountFactory + Singleton DiscountRegistry
│   ├── config.py         # Singleton ConfigProvider (конфигурация в памяти)
│   └── engine.py         # PricingEngine (только абстракция Discount)
├── tests/
│   ├── helpers.py
│   ├── test_strategies.py
│   └── test_engine.py
├── demo.py               # демонстрационный пример
├── main.py               # python main.py
└── README.md
```

---

## 2. Схема классов

```mermaid
classDiagram
    class Discount {
        <<abstract>>
        +name: str
        +stage: DiscountStage
        +role: DiscountRole
        +apply(context: DiscountContext) AppliedDiscount?
    }
    class PercentDiscount
    class FixedDiscount
    class ThreeForTwoDiscount
    class PromoDiscount
    class LoyaltyDiscount
    class FreeDeliveryDiscount
    class FirstOrderDiscount

    Discount <|-- PercentDiscount
    Discount <|-- FixedDiscount
    Discount <|-- ThreeForTwoDiscount
    Discount <|-- PromoDiscount
    Discount <|-- LoyaltyDiscount
    Discount <|-- FreeDeliveryDiscount
    Discount <|-- FirstOrderDiscount

    class DiscountRegistry {
        <<Singleton>>
        +register(type, creator)
        +get(type) Creator?
    }
    class DiscountFactory {
        +create(config) Discount
        +create_all(configs) list
    }
    class ConfigProvider {
        <<Singleton>>
        +get_config() list
        +set_config(configs)
        +build_strategies() list
    }
    class PricingEngine {
        +calculate(order, strategies?) PricingResult
    }
    class DiscountContext {
        +order: Order
        +goods_total: Decimal
        +delivery_cost: Decimal
        +applied_discounts: list
        +entered_promo_code: str?
        +applied_promo_code: str?
        +reduce_goods(amount) Decimal
        +record(name, amount, reason) AppliedDiscount?
        +clone() DiscountContext
    }

    DiscountRegistry --> DiscountFactory : создаёт стратегии
    ConfigProvider --> DiscountFactory : build_strategies()
    PricingEngine --> Discount : вызывает apply()
    PricingEngine --> DiscountContext : единственный изменяемый объект расчёта
    Discount ..> DiscountContext : читает/изменяет
    DiscountContext --> Order
    PricingResult "1" *-- "0..*" AppliedDiscount
```

### Где какие паттерны

| Паттерн | Реализация |
| --- | --- |
| **Стратегия** | `Discount` — единый контракт; каждый вид скидки — отдельный класс в `discounts.py`. |
| **Фабрика** | `DiscountFactory.create(type, config)` превращает словарь конфигурации в стратегию. |
| **Синглтон** | `DiscountRegistry` (реестр создателей) и `ConfigProvider` (конфигурация). Ни один из них не хранит корзину, клиента или breakdown конкретного заказа. |
| **Инкапсуляция** | Движок работает только с `Discount` и `DiscountContext`; формулы акций спрятаны в стратегиях. |
| **Полиморфизм** | Движок вызывает `strategy.apply(context)` для всех стратегий, не проверяя конкретный класс. |
| **Chain of Responsibility (упрощённо)** | `STAGE_ORDER` задаёт явную цепочку этапов: товары → проценты → фиксированные → доставка. |

> В `PricingEngine` **нет** цепочки `if type == ...`. Разбор `type` происходит только в фабрике/реестре. Движок читает лишь метаданные абстракции — `stage` и `role`.

---

## 3. Модели данных

Реализованы все обязательные модели из задания: `Product`, `CartItem`, `Customer`, `Order`, `DiscountContext`, `AppliedDiscount`, `PricingResult`. Поля названы так же, как в ТЗ (`basePrice`, `createdAt`, `promoCode` и т.д.).

* `DiscountContext` — единственный изменяемый объект одного расчёта. Он хранит текущую сумму товаров, текущую стоимость доставки, уже применённые скидки и информацию о промокоде. Метод `clone()` делает снимок для предварительного сравнения выгоды скидок.
* `AppliedDiscount` попадает в breakdown **только** при строго положительной сумме.
* `PricingResult.to_json()` возвращает готовый JSON вида из задания.

---

## 4. Порядок применения скидок

Этапы выполняются строго в этом порядке:

1. **`ITEMS`** — «3 по цене 2».
2. **`PERCENT`** — обычные процентные скидки, процентный промокод, лояльность, первый заказ.
3. **`FIXED`** — фиксированные скидки и фиксированный промокод.
4. **`DELIVERY`** — бесплатная доставка.

Внутри этапа стратегии идут **в порядке из конфигурации**. Каждая следующая скидка считается от уже уменьшенной суммы.

### Конфликт «процентный промокод vs обычная процентная скидка»

* Перед применением движок делает снимок контекста **до** процентного этапа и считает выгоду:
  * выгода промокода — сколько он снял бы с текущей суммы товаров;
  * выгода обычных процентных скидок — сколько они сняли бы последовательно, начиная с **той же текущей суммы**.
* Выигрывает бо́льшая выгода. **При равенстве выигрывает промокод** (`>=`).
* Проигравшая сторона полностью пропускается. Лояльность и «первый заказ» имеют собственные роли и **никогда** не пропускаются — они сочетаются с победителем.
* Фиксированный промокод не конфликтует с процентной скидкой и применяется на этапе `FIXED`.
* Промокод одноразов в рамках одного расчёта (`context.promo_used`).

---

## 5. Округление

* Все деньги — `decimal.Decimal`, никаких `float` во внутренних расчётах.
* Каждый денечный результат округляется **сразу** до копеек (`0.01`) банковским способом `ROUND_HALF_EVEN`.
  * процент: `amount = q(current * percent / 100)`, затем `current = q(current - amount)`;
  * фиксированная скидка: `amount = min(q(value), current)`;
  * «3 по цене 2»: сумма бесплатных единиц округляется перед вычитанием;
  * доставка: обнуляется целиком, `amount` равен прежней стоимости доставки.
* Момент округления зафиксирован: **округляем после каждого денечного результата**, а не только в конце.
* Пример half-to-even: `1.05 × 50% = 0.525 → 0.52`; `1.15 × 50% = 0.575 → 0.58`.

---

## 6. Границы и некорректный ввод

| Ситуация | Поведение |
| --- | --- |
| `quantity <= 0`, отрицательная цена/доставка, пустое название/категория | `ValueError` в конструкторе модели. |
| Невалидная дата / дата в неверном формате | `ValueError`/`TypeError` при преобразовании. |
| Некорректная конфигурация фабрики (неизвестный `type`, отсутствует поле, отрицательное значение) | `ValueError` с пояснением. |
| `calculate()` получен не `Order` | `TypeError`. |
| Правило не применилось | Стратегия возвращает `None`, записи в breakdown нет. |
| Пустая корзина | Скидки не применяются; `baseTotal == finalTotal == deliveryCost`. |
| Сумма товаров закончилась | Дальнейшие денежные скидки дают `0` и в breakdown не попадают. |
| Скидка больше текущей суммы | Ограничивается текущей суммой (`min`); итог никогда не меньше 0. |

### Трактовка промокодов

* Сравнение кодов: `strip()` + `UPPER()`, то есть регистр и краевые пробелы не важны (`" summer15 "` == `"SUMMER15"`).
* `validUntil` / `valid_until` / `expiresAt` — **включительно**: код действителен в саму дату окончания.
* `active: false` → код не применяется. Неизвестный код просто игнорируется (и тогда обычная процентная скидка может примениться).
* Глобальный учёт одноразовых кодов между заказами не требуется по ТЗ; достаточно запрета повторного применения внутри одного расчёта.

---

## 7. Конфигурация

`ConfigProvider` хранит список словарей в памяти. Можно передать и JSON-строку:

```python
from discount_engine import ConfigProvider, PricingEngine

ConfigProvider.instance().set_config([
    {"type": "percent", "value": 10, "name": "Осенняя распродажа"},
    {"type": "fixed", "value": 500, "threshold": 3000, "name": "500 рублей от 3000"},
    {"type": "threeForTwo", "category": "Книги", "name": "3 по цене 2"},
    {"type": "loyalty", "percent": 5, "days": 30, "name": "Лояльность"},
    {"type": "freeDelivery", "threshold": 5000, "name": "Бесплатная доставка"},
    {
        "type": "promo",
        "code": "SUMMER15",
        "kind": "percent",   # "percent" или "fixed"
        "value": 15,
        "validUntil": "2026-12-31",
        "active": True,
        "name": "Промокод SUMMER15",
    },
])

result = PricingEngine().calculate(order)
print(result.to_json())
```

Поддерживаемые `type`: `percent`, `fixed`, `threeForTwo`, `promo`, `loyalty`, `freeDelivery`, `firstOrder` (есть также snake_case и русскоязычные алиасы).

Значения акций **не захардкожены в движке** — он получает уже созданный список стратегий из конфигурации.

---

## 8. Как расширять

1. Создать класс, наследующий `Discount`, указать `stage` и `role`, реализовать `apply()`.
2. Зарегистрировать создателя в `DiscountRegistry`:

```python
DiscountRegistry.instance().register("myDiscount", lambda cfg: MyDiscount(cfg["value"]))
```

3. Добавить запись в конфигурацию. `PricingEngine` менять **не нужно** — он вызывает новый класс полиморфно.

Пример такого расширения есть в `tests/test_engine.py::test_new_discount_can_be_registered_without_changing_engine`.

---

## 9. Запуск в Visual Studio Code

1. Открыть эту папку в VS Code (`Файл → Открыть папку…`).
2. Выбрать интерпретатор Python 3.10+ (`Ctrl+Shift+P → Python: Select Interpreter`).
3. Запустить демо:

   ```bash
   python main.py
   ```

4. Запустить тесты:

   ```bash
   python -m unittest discover -s tests -v
   ```

   Либо через встроенный VS Code Test Explorer: тесты написаны на `unittest`, 39 штук.

Демо выводит `PricingResult` для заказа с пятью применёнными скидками: «3 по цене 2», промокод, лояльность, фиксированная скидка и бесплатная доставка.

---

## 10. Покрытие тестами

| Группа | Что проверяется |
| --- | --- |
| Каждая стратегия | Позитивный сценарий + сценарий «не применилось». |
| `3 по цене 2` + процент | Количественная скидка первая, процент считается от остатка; самые дешёвые единицы бесплатны. |
| Промокод + процент | Выбор большей выгоды, равенство → промокод, фиксированный промокод не конфликтует. |
| Нижняя граница | Большая фиксированная скидка не уводит итог ниже нуля. |
| Округление | Ровно полкопейки: `0.525 → 0.52`, `0.575 → 0.58`. |
| Границы | Порог фиксированной скидки, ровно 30 дней лояльности, дата окончания промокода, строгое условие доставки. |
| Breakdown | Названия, суммы, причины и порядок записей. |
| Дополнительно | Пустая корзина, неизвестный/просроченный/неактивный промокод, все совместимые скидки вместе, некорректная конфигурация фабрики, регистрация новой скидки. |
