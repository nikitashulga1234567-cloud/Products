"""Преобразование истории и расчёты инфляции продуктовой корзины."""
from __future__ import annotations

from pathlib import Path
import pandas as pd


def wide_to_long(data: pd.DataFrame, config: dict) -> pd.DataFrame:
    """Преобразует исходный CSV (одна строка на дату) в таблицу наблюдений.

    В длинном формате одна строка соответствует одному товару в одну дату.
    Категории и группы берутся из config.yaml, цены и источники — из CSV.
    """
    if "Дата" not in data.columns:
        raise ValueError("В CSV отсутствует столбец 'Дата'")
    rows = []
    for item in config.get("ITEMS", []):
        group = str(item["Группа"])
        price_column = f"{group} цена"
        source_column = f"{group} источник"
        if price_column not in data.columns:
            continue
        for _, record in data.iterrows():
            rows.append({
                "Дата": record["Дата"],
                "Группа": group,
                "Категория": str(item.get("Категория", "Без категории")),
                "Цена": pd.to_numeric(record[price_column], errors="coerce"),
                "Источник": record.get(source_column, ""),
                "Мера_измерения": item.get("Мера_измерения", ""),
            })
    result = pd.DataFrame(rows, columns=["Дата", "Группа", "Категория", "Цена", "Источник", "Мера_измерения"])
    if not result.empty:
        result["Дата"] = pd.to_datetime(result["Дата"], dayfirst=True, errors="coerce")
        result["Цена"] = pd.to_numeric(result["Цена"], errors="coerce")
    return result


def add_price_changes(data: pd.DataFrame) -> pd.DataFrame:
    """Добавляет предыдущую цену и процент изменения для каждого товара."""
    required = {"Дата", "Группа", "Цена"}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Не хватает столбцов: {', '.join(sorted(missing))}")
    result = data.copy()
    result["Дата"] = pd.to_datetime(result["Дата"], dayfirst=True, errors="coerce")
    result["Цена"] = pd.to_numeric(result["Цена"], errors="coerce")
    result = result.sort_values(["Группа", "Дата"])
    # Пропущенная цена не должна обнулять сравнение для следующей доступной даты:
    # предыдущей считается последняя реально наблюдавшаяся цена этого товара.
    valid_prices = result.dropna(subset=["Цена"]).groupby("Группа")["Цена"].shift(1)
    result["Предыдущая цена"] = valid_prices.reindex(result.index)
    previous = result["Предыдущая цена"]
    result["Изменение, %"] = ((result["Цена"] - previous) / previous * 100).where(previous > 0)
    return result.reset_index(drop=True)


def weekly_inflation(data: pd.DataFrame) -> pd.DataFrame:
    """Среднее изменение цен товаров между соседними датами наблюдений."""
    changed = add_price_changes(data)
    valid = changed.dropna(subset=["Изменение, %"])
    if valid.empty:
        return pd.DataFrame(columns=["Дата", "Инфляция корзины, %", "Товаров в расчёте"])
    return (valid.groupby("Дата", as_index=False)
            .agg(**{"Инфляция корзины, %": ("Изменение, %", "mean"),
                    "Товаров в расчёте": ("Изменение, %", "count")}))


def laspeyres_index(data: pd.DataFrame, base_date=None) -> pd.DataFrame:
    """Индекс Ласпейреса для фиксированной корзины товаров.

    q0 задаётся равным одной условной единице каждого товара, поскольку
    исходный проект не хранит физические количества в базовой корзине.
    Это индекс равновзвешенной корзины, а не официальный ИПЦ.
    """
    required = {"Дата", "Группа", "Цена"}
    if required - set(data.columns):
        raise ValueError("Нужны столбцы Дата, Группа, Цена")
    frame = data.copy()
    frame["Дата"] = pd.to_datetime(frame["Дата"], dayfirst=True, errors="coerce")
    frame["Цена"] = pd.to_numeric(frame["Цена"], errors="coerce")
    dates = sorted(frame["Дата"].dropna().unique())
    if not dates:
        return pd.DataFrame(columns=["Дата", "Индекс корзины", "Изменение к базе, %"])
    base = pd.Timestamp(base_date) if base_date is not None else pd.Timestamp(dates[0])
    base_prices = (frame[frame["Дата"] == base].dropna(subset=["Цена"])
                   .set_index("Группа")["Цена"])
    output = []
    for current_date in dates:
        current = (frame[frame["Дата"] == current_date].dropna(subset=["Цена"])
                   .set_index("Группа")["Цена"])
        common = base_prices.index.intersection(current.index)
        if len(common) == 0:
            continue
        index = current[common].sum() / base_prices[common].sum() * 100
        output.append({"Дата": current_date, "Индекс корзины": index,
                       "Изменение к базе, %": index - 100,
                       "Товаров в расчёте": len(common)})
    return pd.DataFrame(output)


def compare_categories(data: pd.DataFrame) -> pd.DataFrame:
    """Сравнивает среднее изменение цен по категориям между соседними датами."""
    required = {"Категория", "Группа", "Дата", "Цена"}
    if required - set(data.columns):
        raise ValueError("Нужны столбцы Категория, Группа, Дата, Цена")
    changed = add_price_changes(data)
    valid = changed.dropna(subset=["Изменение, %"])
    return (valid.groupby(["Дата", "Категория"], as_index=False)
            .agg(**{"Изменение категории, %": ("Изменение, %", "mean"),
                    "Товаров в расчёте": ("Изменение, %", "count")}))
