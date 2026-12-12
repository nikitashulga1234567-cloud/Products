from datetime import date
import pandas as pd
import pytest

from filters.filters import (
    filter_by_group, filter_by_category, filter_by_period,
    filter_by_price_range, filter_by_source, filter_by_price_increase,
    filter_by_price_decrease, filter_by_missing_data,
    filter_by_price_change, remove_duplicates,
)
from analytics.inflation import add_price_changes, weekly_inflation, laspeyres_index


@pytest.fixture
def sample():
    return pd.DataFrame([
        {"Дата": "01.12.2026", "Группа": "Молоко", "Категория": "Молочные", "Цена": 90.0, "Источник": "A", "Изменение, %": None},
        {"Дата": "08.12.2026", "Группа": "Молоко", "Категория": "Молочные", "Цена": 99.0, "Источник": "A", "Изменение, %": 10.0},
        {"Дата": "08.12.2026", "Группа": "Яблоки", "Категория": "Фрукты", "Цена": 80.0, "Источник": "B", "Изменение, %": -5.0},
        {"Дата": "08.12.2026", "Группа": "Соль", "Категория": "Бакалея", "Цена": None, "Источник": "A", "Изменение, %": None},
    ])


def test_filter_by_group(sample):
    assert set(filter_by_group(sample, "Молоко")["Группа"]) == {"Молоко"}


def test_filter_by_category(sample):
    assert len(filter_by_category(sample, ["Фрукты", "Бакалея"])) == 2


def test_filter_by_period_inclusive(sample):
    assert len(filter_by_period(sample, date(2026, 12, 8), date(2026, 12, 8))) == 3


def test_filter_by_price_range(sample):
    assert list(filter_by_price_range(sample, 80, 90)["Группа"]) == ["Молоко", "Яблоки"]


def test_filter_by_source(sample):
    assert len(filter_by_source(sample, "B")) == 1


def test_filter_by_price_increase(sample):
    assert list(filter_by_price_increase(sample, 5)["Группа"]) == ["Молоко"]


def test_filter_by_price_decrease(sample):
    assert list(filter_by_price_decrease(sample, -2)["Группа"]) == ["Яблоки"]


def test_filter_by_missing_data(sample):
    assert len(filter_by_missing_data(sample, ["Цена"])) == 1


def test_filter_by_price_change(sample):
    assert len(filter_by_price_change(sample, 8)) == 1


def test_remove_duplicates(sample):
    duplicated = pd.concat([sample, sample.iloc[[0]]], ignore_index=True)
    assert len(remove_duplicates(duplicated)) == len(sample)
    assert len(duplicated) == len(sample) + 1  # оригинал не меняется


def test_add_price_changes():
    data = pd.DataFrame([
        {"Дата": "01.12.2026", "Группа": "Молоко", "Цена": 100},
        {"Дата": "08.12.2026", "Группа": "Молоко", "Цена": 110},
    ])
    result = add_price_changes(data)
    assert result.iloc[1]["Изменение, %"] == pytest.approx(10.0)


def test_weekly_inflation():
    data = pd.DataFrame([
        {"Дата": "01.12.2026", "Группа": "Молоко", "Цена": 100},
        {"Дата": "08.12.2026", "Группа": "Молоко", "Цена": 110},
    ])
    assert weekly_inflation(data).iloc[0]["Инфляция корзины, %"] == pytest.approx(10.0)


def test_laspeyres_index():
    data = pd.DataFrame([
        {"Дата": "01.12.2026", "Группа": "Молоко", "Цена": 100},
        {"Дата": "08.12.2026", "Группа": "Молоко", "Цена": 120},
    ])
    result = laspeyres_index(data)
    assert result.iloc[-1]["Индекс корзины"] == pytest.approx(120.0)


def test_filter_by_group_accepts_category(sample):
    assert len(filter_by_group(sample, "Молочные")) == 2


def test_price_change_skips_intermediate_missing_observation():
    data = pd.DataFrame([
        {"Дата": "01.12.2026", "Группа": "Молоко", "Цена": 100.0},
        {"Дата": "08.12.2026", "Группа": "Молоко", "Цена": None},
        {"Дата": "15.12.2026", "Группа": "Молоко", "Цена": 110.0},
    ])
    result = add_price_changes(data)
    last = result[result["Дата"] == pd.Timestamp("2026-12-15")].iloc[0]
    assert last["Предыдущая цена"] == 100.0
    assert last["Изменение, %"] == pytest.approx(10.0)
