"""Командный пример аналитики для экзамена и проверки CSV."""
from pathlib import Path
import pandas as pd
import yaml

from analytics.inflation import wide_to_long, add_price_changes, weekly_inflation, laspeyres_index, compare_categories
from filters.filters import filter_by_group, filter_by_category, filter_by_period

ROOT = Path(__file__).resolve().parent


def main() -> None:
    with (ROOT / "archive_vkusvill.yaml").open(encoding="utf-8") as file:
        config = yaml.safe_load(file)
    wide = pd.read_csv(ROOT / "food_inflation.csv", sep=";", encoding="utf-8-sig")
    long = wide_to_long(wide, config)
    # Исторические строки сторонних источников сохраняются в CSV, но для
    # динамики ВкусВилл сравниваем только одинаковый источник наблюдений.
    store_domain = str(config.get("Магазин", "vkusvill.ru"))
    long = long[long["Источник"].astype(str).str.contains(store_domain, case=False, na=False)]
    long = long.dropna(subset=["Цена"])

    output = ROOT / "reports" / "archive"
    output.mkdir(exist_ok=True)
    add_price_changes(long).to_csv(output / "price_changes.csv", index=False, encoding="utf-8-sig")
    weekly_inflation(long).to_csv(output / "weekly_inflation.csv", index=False, encoding="utf-8-sig")
    laspeyres_index(long).to_csv(output / "basket_index.csv", index=False, encoding="utf-8-sig")
    compare_categories(long).to_csv(output / "category_comparison.csv", index=False, encoding="utf-8-sig")

    print(f"Загружено наблюдений: {len(long)}")
    print("\nНедельная динамика:")
    print(weekly_inflation(long).to_string(index=False))
    print("\nПример фильтра по группе (молоко):")
    example = filter_by_group(long, "Молочные продукты")
    print(example[["Дата", "Группа", "Категория", "Цена"]].to_string(index=False))
    print(f"\nОтчёты сохранены в: {output}")


if __name__ == "__main__":
    main()
