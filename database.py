"""Одна история цен Магнита. CSV служат только для начального импорта."""
import csv
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta
from magnit import ROOT, HISTORY, PARTIAL_HISTORY, FIELDS, catalog, version

DB = ROOT / 'prices.sqlite'
KEY = 'Дата,Магазин,Корзина,Группа'
COLUMNS = ','.join(f'"{x}"' for x in FIELDS)


def append(rows=(), path=DB, sources=(PARTIAL_HISTORY, HISTORY)):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS prices (
          id INTEGER PRIMARY KEY, Дата TEXT NOT NULL, Магазин TEXT NOT NULL,
          Корзина TEXT NOT NULL, Категория TEXT NOT NULL, Группа TEXT NOT NULL,
          Товар TEXT NOT NULL, Источник TEXT NOT NULL, Фасовка REAL NOT NULL CHECK(Фасовка>0),
          Мера_измерения TEXT NOT NULL, Количество REAL NOT NULL CHECK(Количество>0),
          "Цена упаковки" REAL NOT NULL CHECK("Цена упаковки">0),
          Цена REAL NOT NULL CHECK(Цена>0), Запись TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS lookup ON prices(Дата,Магазин,Корзина,Группа,id);
        CREATE TRIGGER IF NOT EXISTS protect_update BEFORE UPDATE ON prices
        BEGIN SELECT RAISE(ABORT,'История защищена'); END;
        CREATE TRIGGER IF NOT EXISTS protect_delete BEFORE DELETE ON prices
        BEGIN SELECT RAISE(ABORT,'История защищена'); END;
        CREATE VIEW IF NOT EXISTS daily AS SELECT * FROM prices WHERE id IN
          (SELECT max(id) FROM prices GROUP BY Дата,Магазин,Корзина,Группа);
        """)
        db.execute('BEGIN IMMEDIATE')
        def insert(row, origin, legacy):
            values = tuple(row[k] for k in FIELDS)
            where = ' AND '.join(f'"{k}"=?' for k in KEY.split(','))
            keys = tuple(row[k] for k in KEY.split(','))
            sql = f'SELECT {COLUMNS} FROM prices WHERE {where} ORDER BY id DESC'
            previous = db.execute(sql if legacy else sql+' LIMIT 1', keys)
            normalized = values[:7]+(float(values[7]),values[8],*map(float,values[9:]))
            if normalized not in previous:
                db.execute(f'INSERT INTO prices ({COLUMNS},Запись) VALUES ({",".join(["?"]*13)})',
                           (*normalized, origin))
        for source in sources:
            if source.exists():
                with source.open(encoding='utf-8-sig',newline='') as f:
                    reader = csv.DictReader(f,delimiter=';')
                    if reader.fieldnames != FIELDS:
                        raise ValueError(source.name)
                    for row in reader:
                        insert(row,source.name,True)
        stamp = datetime.now(timezone(timedelta(hours=3))).isoformat(timespec='seconds')
        for row in rows:
            insert(row,stamp,False)
        return db.total_changes


def read(history=False, path=DB):
    import pandas as pd
    settings, items = catalog()
    table = 'prices' if history else 'daily'
    with closing(sqlite3.connect(path)) as db:
        return pd.read_sql_query(f'SELECT * FROM {table} WHERE Магазин=? AND Корзина=? ORDER BY id',
                                 db,params=(settings['shop_code'],version(items)))


if __name__ == '__main__':
    print('Добавлено', append())
