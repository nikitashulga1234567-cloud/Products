"""Независимые фильтры для таблицы наблюдений в длинном формате.

Ожидаемые столбцы: Дата, Группа, Категория, Цена, Источник.
Функции не изменяют исходный DataFrame: каждая возвращает копию/результат.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Iterable

import pandas as pd

DATE = "Дата"
PRICE = "Цена"


def _copy(data: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(data, pd.DataFrame):
        raise TypeError("data должен быть pandas.DataFrame")
    return data.copy()


def _require(data: pd.DataFrame, *columns: str) -> None:
    missing = [column for column in columns if column not in data.columns]
    if missing:
        raise ValueError(f"В данных отсутствуют столбцы: {', '.join(missing)}")


def _as_list(values: str | Iterable[str]) -> list[str]:
    return [values] if isinstance(values, str) else list(values)


def filter_by_group(data: pd.DataFrame, groups: str | list[str]) -> pd.DataFrame:
    """Оставляет строки выбранных товарных групп (столбец «Группа»)."""
    # В проекте «Группа» — товарная позиция, а «Категория» — укрупнённая
    # группа (например, «Молочные продукты»). Поддерживаем оба варианта,
    # чтобы функция была удобна и для экзаменационной формулировки, и для CSV.
    values = _as_list(groups)
    masks = []
    if "Группа" in data.columns:
        masks.append(data["Группа"].isin(values))
    if "Категория" in data.columns:
        masks.append(data["Категория"].isin(values))
    if not masks:
        raise ValueError("Нужен столбец 'Группа' или 'Категория'")
    mask = masks[0]
    for extra in masks[1:]:
        mask = mask | extra
    return data[mask].copy()


def filter_by_category(data: pd.DataFrame, categories: str | list[str]) -> pd.DataFrame:
    """Оставляет строки выбранных категорий товаров."""
    _require(data, "Категория")
    return data[data["Категория"].isin(_as_list(categories))].copy()


def filter_by_period(data: pd.DataFrame, start: date | datetime | str,
                     end: date | datetime | str) -> pd.DataFrame:
    """Отбирает наблюдения за период включительно, включая обе граничные даты."""
    _require(data, DATE)
    start_date = pd.Timestamp(start) if isinstance(start, str) and start[4:5] == "-" else pd.to_datetime(start, dayfirst=True)
    end_date = pd.Timestamp(end) if isinstance(end, str) and end[4:5] == "-" else pd.to_datetime(end, dayfirst=True)
    if start_date > end_date:
        raise ValueError("start не может быть позже end")
    result = _copy(data)
    dates = pd.to_datetime(result[DATE], format="mixed", dayfirst=True, errors="coerce")
    iso = result[DATE].astype(str).str.match(r"^\d{4}-\d{2}-\d{2}")
    dates.loc[iso] = pd.to_datetime(result.loc[iso, DATE], errors="coerce")
    return result[dates.between(start_date, end_date, inclusive="both")].copy()


def filter_by_price_range(data: pd.DataFrame, min_price: float,
                          max_price: float) -> pd.DataFrame:
    """Оставляет цены в заданном диапазоне включительно."""
    _require(data, PRICE)
    if min_price > max_price:
        raise ValueError("min_price не может быть больше max_price")
    prices = pd.to_numeric(data[PRICE], errors="coerce")
    return data[prices.between(min_price, max_price, inclusive="both")].copy()


def filter_by_source(data: pd.DataFrame, sources: str | list[str]) -> pd.DataFrame:
    """Оставляет наблюдения выбранных источников."""
    _require(data, "Источник")
    return data[data["Источник"].isin(_as_list(sources))].copy()


def filter_by_price_increase(data: pd.DataFrame, min_change: float = 0.0) -> pd.DataFrame:
    """Находит товары, подорожавшие не менее чем на min_change процентов."""
    _require(data, "Изменение, %")
    change = pd.to_numeric(data["Изменение, %"], errors="coerce")
    return data[change >= min_change].copy()


def filter_by_price_decrease(data: pd.DataFrame, max_change: float = 0.0) -> pd.DataFrame:
    """Находит товары, подешевевшие не менее чем на abs(max_change) процентов.

    max_change обычно отрицательное число, например -2 означает падение на 2% и более.
    """
    _require(data, "Изменение, %")
    if max_change > 0:
        raise ValueError("max_change должен быть <= 0, например -2")
    change = pd.to_numeric(data["Изменение, %"], errors="coerce")
    return data[change <= max_change].copy()


def filter_by_missing_data(data: pd.DataFrame, columns: list[str] | None = None) -> pd.DataFrame:
    """Возвращает строки с пропусками в указанных столбцах или во всей таблице."""
    result = _copy(data)
    subset = columns if columns is not None else list(result.columns)
    _require(result, *subset)
    return result[result[subset].isna().any(axis=1)].copy()


def filter_by_price_change(data: pd.DataFrame, min_abs_change: float) -> pd.DataFrame:
    """Оставляет строки, где абсолютное изменение цены >= заданного процента."""
    _require(data, "Изменение, %")
    change = pd.to_numeric(data["Изменение, %"], errors="coerce")
    return data[change.abs() >= abs(min_abs_change)].copy()


def remove_duplicates(data: pd.DataFrame,
                      subset: list[str] | None = None) -> pd.DataFrame:
    """Удаляет дубликаты, сохраняя первое вхождение; исходные данные не меняет."""
    result = _copy(data)
    return result.drop_duplicates(subset=subset, keep="first").reset_index(drop=True)


def filter_by_product(data: pd.DataFrame, products: str | list[str]) -> pd.DataFrame:
    """Фильтр по одному или нескольким товарам (столбец «Группа»)."""
    _require(data, "Группа")
    return data[data["Группа"].isin(_as_list(products))].copy()


def filter_by_price_change_direction(data: pd.DataFrame, direction: str) -> pd.DataFrame:
    """Фильтр направления изменения: 'рост', 'падение' или 'без изменений'."""
    _require(data, "Изменение, %")
    change = pd.to_numeric(data["Изменение, %"], errors="coerce")
    if direction == "рост":
        mask = change > 0
    elif direction == "падение":
        mask = change < 0
    elif direction == "без изменений":
        mask = change == 0
    else:
        raise ValueError("direction: 'рост', 'падение' или 'без изменений'")
    return data[mask].copy()
