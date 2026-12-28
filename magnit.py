"""Сбор цен одного магазина. Python 3.11+."""
import argparse
import csv
import hashlib
import json

import sys
import time
import tomllib
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
HISTORY = ROOT / 'magnit_prices.csv'
PARTIAL_HISTORY = ROOT / 'magnit_partial_prices.csv'
FIELDS = ['Дата', 'Магазин', 'Корзина', 'Категория', 'Группа', 'Товар',
          'Источник', 'Фасовка', 'Мера_измерения', 'Количество', 'Цена упаковки', 'Цена']


def catalog(path=ROOT / 'products.toml'):
    cfg = tomllib.loads(path.read_text(encoding='utf-8'))
    settings = cfg.pop('settings')
    items = {}
    seen = set()
    for category, groups in cfg.items():
        for group, product in groups.items():
            url = urlparse(product['url'])
            sku = url.path.split('/')[-1].split('-')[0]
            if (url.scheme != 'https' or url.netloc != 'magnit.ru'
                    or not url.path.startswith('/product/') or not sku.isdigit()
                    or parse_qs(url.query).get('shopCode') != [settings['shop_code']]
                    or group in items or sku in seen or product['unit'] not in ('кг', 'л')
                    or not 0 < product['qty'] < 1000 or not 0 < product['amount'] < 1000):
                raise ValueError(f'Некорректная позиция {group}')
            seen.add(sku)
            items[group] = dict(product, category=category, sku=sku)
    if not items:
        raise ValueError('Нет товаров')
    return settings, items


def version(items):
    return hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()[:16]


class OutOfStock(ValueError):
    pass


def price(html, item, shop):
    soup = BeautifulSoup(html, "html.parser")
    schema = soup.select_one('script#product-scheme')
    nuxt = soup.select_one('script#__NUXT_DATA__')
    if not schema or not nuxt:
        raise ValueError('Нет структурированных данных карточки')
    product = json.loads(schema.string)
    data = json.loads(nuxt.string)
    record = next((r for r in data if isinstance(r, dict)
                   and {'id', 'storeCode', 'weighted', 'price'} <= r.keys()
                   and str(data[r['id']]) == item['sku']), None)
    if not record or str(data[record['storeCode']]) != shop:
        raise ValueError('Не совпадает товар или магазин')
    if data[data[record['weighted']]['isWeighted']] is not False:
        raise ValueError('Ожидался фасованный товар')
    name = ' '.join(product['name'].split())
    # Название карточки может менять порядок слов без смены товара.
    # Принимаем только тот же набор слов (включая фасовку) и тот же SKU.
    same_name = sorted(name.casefold().split()) == sorted(item['name'].casefold().split())
    if (not same_name or not urlparse(product['url']).path.startswith('/product/' + item['sku'] + '-')):
        raise ValueError(f'Изменились артикул, название или фасовка: {name}')
    offer = product['offers']
    if offer['priceCurrency'] != 'RUB':
        raise ValueError('Валюта отличается от RUB')
    status = offer['availability'].rsplit('/', 1)[-1]
    if status in ('OutOfStock', 'SoldOut'):
        raise OutOfStock(f'Нет в наличии ({status})')
    if status != 'InStock':
        raise ValueError(f'Неизвестный статус наличия: {status}')
    value = float(offer['price'])
    if not 0 < value < 1000000 or abs(value * 100 - data[record['price']]) > .001:
        raise ValueError('Цена не прошла сверку с ценой магазина')
    return value


def collect(settings, items, day, fetch, errors=None):
    rows = []
    for group, item in items.items():
        try:
            cost = price(fetch(item['url']), item, settings['shop_code'])
        except OutOfStock as exc:
            message = f"{group} {item['url']} — {exc}"
            if errors is None:
                raise ValueError(message) from exc
            errors.append(message)
            print(message, file=sys.stderr)
            continue
        unit = round(cost / item['amount'], 6)
        print(f"{group}: {unit:.2f} руб./{item['unit']}")
        rows.append(dict(zip(FIELDS, [day, settings['shop_code'], version(items),
                    item['category'], group, item['name'], item['url'], item['amount'],
                    item['unit'], item['qty'], f'{cost:.2f}', f'{unit:.6f}'], strict=True)))
    return rows


def budget(rows, settings):
    total = round(sum(float(r['Цена']) * float(r['Количество']) for r in rows), 2)
    target = settings['mrot_rub'] * settings['basket_share']
    return total, target, abs(total - target) <= target * settings['tolerance']


def save(rows, settings, items, path=HISTORY):
    if (len(rows) != len(items) or {r['Группа'] for r in rows} != set(items)
            or len({r['Дата'] for r in rows}) != 1):
        raise ValueError('Неполная корзина')
    old = path.read_bytes() if path.exists() else b''
    if old:
        reader = csv.DictReader(old.decode('utf-8-sig').splitlines(), delimiter=';')
        if reader.fieldnames != FIELDS:
            raise ValueError('Неверные заголовки')
        history = list(reader)
        if any(r['Корзина'] != version(items) for r in history):
            raise ValueError('Состав изменился. Начните отдельную историю.')
        if any(r['Дата'] == rows[0]['Дата'] for r in history):
            print('Сегодняшнее наблюдение уже есть')
            return False
    if not budget(rows, settings)[2]:
        if not old:
            raise ValueError('Базовая корзина вне допуска. Проверьте qty.')
        print('Внимание: стоимость вышла за допуск, базовые количества сохранены')
    with path.open('a', encoding='utf-8' if old else 'utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, delimiter=';', lineterminator='\n')
        if not old:
            writer.writeheader()
        writer.writerows(rows)
    return True


def save_partial(rows, path=PARTIAL_HISTORY):
    """Keep valid prices separately; never treat an incomplete basket as full."""
    if not rows:
        return False
    old = path.read_bytes() if path.exists() else b''
    seen = set()
    if old:
        reader = csv.DictReader(old.decode('utf-8-sig').splitlines(), delimiter=';')
        if reader.fieldnames != FIELDS:
            raise ValueError('Неверные заголовки частичных цен')
        seen = {(r['Дата'], r['Магазин'], r['Корзина'], r['Группа']) for r in reader}
    new_rows = [r for r in rows
                if (r['Дата'], r['Магазин'], r['Корзина'], r['Группа']) not in seen]
    if not new_rows:
        return False
    with path.open('a', encoding='utf-8' if old else 'utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, delimiter=';', lineterminator='\n')
        if not old:
            writer.writeheader()
        writer.writerows(new_rows)
    return True


def complete_for_day(day, settings, items, path=HISTORY):
    if not path.exists():
        return False
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = [r for r in csv.DictReader(f, delimiter=';') if r['Дата'] == day]
    return (len(rows) == len(items)
            and {r['Группа'] for r in rows} == set(items)
            and all(r['Магазин'] == settings['shop_code'] and r['Корзина'] == version(items)
                    for r in rows))


def fetch_card(session, url):
    """Retry only temporary transport failures, never an HTTP response."""
    for attempt, delay in enumerate((1, 3, 8), start=1):
        time.sleep(delay)
        try:
            response = session.get(url, timeout=(10, 35), allow_redirects=False)
        except (requests.exceptions.SSLError, requests.exceptions.ProxyError):
            raise
        except (requests.ConnectionError, requests.Timeout,
                requests.exceptions.ChunkedEncodingError) as exc:
            print(f'{url} — попытка {attempt}/3: {exc}', file=sys.stderr)
            if attempt == 3:
                raise
            continue
        if response.status_code != 200:
            raise ValueError(f'{url} — HTTP {response.status_code}')
        return response.content.decode('utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    settings, items = catalog()
    day = datetime.now(timezone(timedelta(hours=3))).date().isoformat()
    with requests.Session() as session:
        def fetch(url):
            return fetch_card(session, url)
        try:
            errors = []
            rows = collect(settings, items, day, fetch, errors=errors)
            if datetime.now(timezone(timedelta(hours=3))).date().isoformat() != day:
                raise ValueError('Во время сбора сменилась дата МСК')
            if not rows:
                return 2
            if not args.dry_run:
                from database import append, read
                print('Добавлено в SQLite', append(rows))
                data = read()
                rows = data[data['Дата'] == day].to_dict('records')
            missing = set(items) - {r['Группа'] for r in rows}
            if missing:
                print('Нет цены за день:', ', '.join(sorted(missing)), file=sys.stderr)
                return 3
            total, target, ok = budget(rows, settings)
            print(f'Корзина {total:.2f} руб. Цель {target:.2f} руб. В допуске: {ok}')
        except (ValueError, OSError) as exc:
            print(exc, file=sys.stderr)
            return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
