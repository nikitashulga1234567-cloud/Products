# Защита проекта. Фильтры и отчёты

Запускайте Python из корня проекта. Для показа без интернета достаточно сохранённых цен и установленных зависимостей.

~~~python
from analyze import clean, reports
from magnit import HISTORY, catalog
from filters.filters import (filter_by_group, filter_by_period, filter_by_category,
    filter_by_price_range, filter_by_source, filter_by_product, filter_by_missing_data,
    filter_by_price_increase, filter_by_price_decrease, filter_by_price_change,
    filter_by_price_change_direction, remove_duplicates)
import pandas as pd

settings, items = catalog()
raw = pd.read_csv(HISTORY, sep=";", encoding="utf-8-sig")
df = clean(raw, settings, items)
out = reports(df, settings)
prices = out["price_changes"]
print(filter_by_group(df, ["milk", "rice"])[["Товар", "Цена"]])
print(filter_by_period(df, "2026-12-01", "2026-12-31").shape)
print(filter_by_category(df, "dairy")["Стоимость"].sum())
print(filter_by_price_range(df, 50, 150)["Товар"])
print(filter_by_product(df, "coffee"))
print(filter_by_source(df, items["milk"]["url"]))
print(filter_by_missing_data(df, ["Цена"]))
print(filter_by_price_increase(prices, 2))
print(filter_by_price_decrease(prices, -2))
print(filter_by_price_change(prices, 5))
print(filter_by_price_change_direction(prices, "рост"))
print(out["category_comparison"].dropna(subset=["Изменение, %"]))
~~~

- Категория dairy объединяет молоко, кефир, творог и масло. Группа milk соответствует одному артикулу. Старый filter_by_group принимает также имя категории для совместимости.
- Все 11 фильтров возвращают отдельную таблицу. remove_duplicates устраняет полные повторы. clean проверяет типы, полноту корзины и конфликты по паре дата–группа. Конфликтующие строки требуют проверки.
- Пример расчёта для молока. 94,99 ₽ за 930 мл дают 94,99 / 0,93 = 102,139785 ₽/л. Пять бутылок дают 4,65 л и стоят 474,95 ₽.
- Цена за единицу и стоимость позиции различаются. Для группы сравниваем стоимость фиксированного количества одного товара. Для категории суммируем стоимости всех её позиций. Недельная динамика равна (сумма сегодня / сумма ровно 7 дней назад − 1) × 100 %.
- Сравнение категорий сортируется внутри даты по убыванию темпа. Например, рост на 10 % у молочной продукции и снижение на 20 % у рыбы различаются на 30 процентных пунктов. Это тестовый пример из test_changes, не данные магазина.
- Если нет пары наблюдений, поле изменения пустое. В первом срезе индекс равен 100. На экзамене можно показать расчёт командой python -m pytest -v tests/test_magnit.py -k test_changes.
