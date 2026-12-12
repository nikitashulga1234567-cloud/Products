import json
import sys
from pathlib import Path

import inflation_parser


def make_config(path: Path):
    path.write_text(
        "МРОТ_Москва_2026: 39730\n"
        "Допуск_процентов: 5\n"
        "ITEMS:\n"
        "  - Категория: Молочные продукты\n"
        "    Группа: Молоко (1 л)\n"
        "    Мера_измерения: л\n"
        "    Ссылка: https://example.test/milk\n",
        encoding="utf-8",
    )


def test_incomplete_collection_does_not_write_csv(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    csv_file = tmp_path / "history.csv"
    make_config(config)
    monkeypatch.setattr(inflation_parser, "csv_path", lambda: csv_file)
    monkeypatch.setattr(inflation_parser, "fetch_html", lambda *_: (_ for _ in ()).throw(
        __import__("requests").HTTPError("401 Unauthorized")
    ))
    monkeypatch.setattr(sys, "argv", ["inflation_parser.py", "--config", str(config)])

    assert inflation_parser.main() == 2
    assert not csv_file.exists()


def test_successful_collection_appends_csv(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    csv_file = tmp_path / "history.csv"
    make_config(config)
    html = '<script type="application/ld+json">' + json.dumps({
        "@type": "Product", "name": "Молоко 1 л", "offers": {"price": "100"}
    }, ensure_ascii=False) + "</script>"
    monkeypatch.setattr(inflation_parser, "csv_path", lambda: csv_file)
    monkeypatch.setattr(inflation_parser, "fetch_html", lambda *_: html)
    monkeypatch.setattr(sys, "argv", ["inflation_parser.py", "--config", str(config)])

    assert inflation_parser.main() == 0
    assert csv_file.exists()
    assert "100.00" in csv_file.read_text(encoding="utf-8-sig")


def test_base_row_uses_same_store_and_complete_basket():
    names = ["Молоко", "Кефир"]
    rows = [
        {"Молоко цена": "80", "Кефир цена": "90", "Молоко источник": "rosstat.ru", "Кефир источник": "rosstat.ru"},
        {"Молоко цена": "81", "Кефир цена": "91", "Молоко источник": "https://vkusvill.ru/a", "Кефир источник": "https://vkusvill.ru/b"},
        {"Молоко цена": "82", "Кефир цена": "", "Молоко источник": "https://vkusvill.ru/a", "Кефир источник": "https://vkusvill.ru/b"},
    ]
    assert inflation_parser.find_base_row(rows, names, "vkusvill.ru") == rows[1]
