import csv
import json
from datetime import date

import pandas as pd
import pytest

import magnit as m
from analyze import clean, reports
from filters.filters import filter_by_period, filter_by_group


settings, items = m.catalog()


def card(shop='992301', stock='InStock', price=9499, weighted=False):
    item = items['milk']
    schema = dict(name=item['name'], url=item['url'],
                  offers=dict(price=94.99, priceCurrency='RUB', availability='https://schema.org/'+stock))
    nuxt = [dict(id=1, storeCode=2, weighted=3, price=4), item['sku'],
            shop, dict(isWeighted=5), price, weighted]
    return (f'<script id="product-scheme">{json.dumps(schema)}</script>'
            f'<script id="__NUXT_DATA__">{json.dumps(nuxt)}</script>')


def test_card():
    assert m.price(card(), items['milk'], '992301') == 94.99


@pytest.mark.parametrize('bad', [card(shop='other'), card(stock='OutOfStock'),
                                 card(price=2), card(weighted=True), 'Blocked'])
def test_reject_card(bad):
    with pytest.raises(ValueError):
        m.price(bad, items['milk'], '992301')


def original():
    raw = pd.read_csv(m.HISTORY, sep=';')
    return raw[raw['Дата'] == '2026-12-19'].copy()


def test_reference_and_cleaning():
    raw = original()
    dup = pd.concat([raw,raw], ignore_index=True)
    before = dup.copy()
    d = clean(dup, settings, items)
    pd.testing.assert_frame_equal(before,dup)
    assert len(d) == 27 and d['Категория'].nunique() == 9
    assert round(d['Стоимость'].sum(),2) == 6774.93
    assert filter_by_group(d,'milk')['Цена'].iloc[0] == pytest.approx(94.99/.93)
    assert reports(d,settings)['weekly_inflation']['Изменение, %'].isna().all()


def test_changes():
    d = clean(original(), settings, items)
    following = d.copy()
    following['Дата'] += pd.Timedelta(days=7)
    following.loc[following['Категория']=='dairy','Стоимость'] *= 1.10
    following.loc[following['Категория']=='fish','Стоимость'] *= .8
    tables = reports(pd.concat([d,following]),settings)
    cats = tables['category_comparison'].dropna()
    assert cats.iloc[0]['Категория']=='dairy' and cats.iloc[-1]['Категория']=='fish'
    assert list(cats['Изменение, %'].iloc[[0,-1]]) == [10,-20]
    assert tables['weekly_inflation']['Изменение, %'].iloc[-1] == pytest.approx(
        (following['Стоимость'].sum()/d['Стоимость'].sum()-1)*100,abs=.0001)
    assert filter_by_group(tables['price_changes'],'milk')['Изменение, %'].iloc[-1]==10


def test_gap():
    d = clean(original(),settings,items)
    later = d.assign(Дата=d['Дата']+pd.Timedelta(days=14))
    assert reports(pd.concat([d,later]),settings)['weekly_inflation']['Изменение, %'].isna().all()


def test_append_only(tmp_path):
    with m.HISTORY.open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f,delimiter=';'))[:27]
    p = tmp_path/'ledger.csv'
    with pytest.raises(ValueError):
        m.save(rows[:-1],settings,items,p)
    assert not p.exists()
    assert m.save(rows,settings,items,p)
    original_bytes=p.read_bytes()
    assert not m.save(rows,settings,items,p)
    assert p.read_bytes()==original_bytes
    assert m.save([dict(r,Дата='2026-12-26') for r in rows],settings,items,p)
    assert p.read_bytes().startswith(original_bytes)


def test_invalid():
    raw=original()
    raw.loc[raw.index[0],'Цена']=None
    with pytest.raises(ValueError):
        clean(raw,settings,items)


def test_dates():
    d=pd.DataFrame({'Дата':['2026-02-01','2026-01-02']})
    assert filter_by_period(d,'2026-02-01',date(2026,2,1)).index.tolist()==[0]


def juice_card(name, url=None, sku=None):
    item = items['juice']
    schema = dict(name=name, url=url or item['url'],
                  offers=dict(price=99.99, priceCurrency='RUB', availability='https://schema.org/InStock'))
    nuxt = [dict(id=1, storeCode=2, weighted=3, price=4), sku or item['sku'],
            settings['shop_code'], dict(isWeighted=5), 9999, False]
    return (f'<script id="product-scheme">{json.dumps(schema)}</script>'
            f'<script id="__NUXT_DATA__">{json.dumps(nuxt)}</script>')


def test_juice_title_reordered():
    assert m.price(juice_card('Сок Яблоко Добрый 1л'), items['juice'], settings['shop_code']) == 99.99


@pytest.mark.parametrize('name', ['Сок Яблоко Добрый 0.95л', 'Сок Апельсин Добрый 1л'])
def test_juice_reject_changed_volume_or_flavour(name):
    with pytest.raises(ValueError):
        m.price(juice_card(name), items['juice'], settings['shop_code'])


def test_juice_reject_other_sku():
    with pytest.raises(ValueError):
        m.price(juice_card('Сок Яблоко Добрый 1л', sku='1234567890'), items['juice'], settings['shop_code'])
    with pytest.raises(ValueError):
        m.price(juice_card('Сок Яблоко Добрый 1л', url='https://magnit.ru/product/1234567890-other'), items['juice'], settings['shop_code'])


def test_basket_version_stays_frozen():
    assert m.version(items) == '28a6eaa3bd78ff6e'


def test_collect_keeps_valid_products_when_one_missing():
    subset = {'milk': items['milk'], 'juice': items['juice']}
    def fetch(url):
        if url == items['milk']['url']:
            return card()
        raise m.OutOfStock('Out of stock')
    errors = []
    rows = m.collect(settings, subset, '2026-12-25', fetch, errors=errors)
    assert len(rows) == 1 and rows[0]['Группа'] == 'milk'
    assert len(errors) == 1 and 'juice' in errors[0]


def test_partial_append_only(tmp_path):
    with m.HISTORY.open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f,delimiter=';'))[:27]
    p = tmp_path/'partial.csv'
    r = [dict(row,Дата='2026-12-25') for row in rows]
    assert m.save_partial(r[:25], p)
    first = p.read_bytes()
    assert not m.save_partial(r[:25], p)
    assert p.read_bytes() == first
    assert m.save_partial(r[24:26], p)
    assert p.read_bytes().startswith(first)
    with p.open(encoding='utf-8-sig') as f:
        saved = list(csv.DictReader(f,delimiter=';'))
    assert len(saved) == 26 and len({r['Группа'] for r in saved}) == 26


def test_skip_only_complete_day(tmp_path):
    with m.HISTORY.open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f,delimiter=';'))[:27]
    p = tmp_path/'ledger.csv'
    assert not m.complete_for_day('2026-12-19',settings,items,p)
    m.save(rows,settings,items,p)
    assert m.complete_for_day('2026-12-19',settings,items,p)
    assert not m.complete_for_day('2026-12-25',settings,items,p)


@pytest.mark.parametrize('reason', ['HTTP 401','HTTP 403','HTTP 429','HTTP 500'])
def test_stop_on_http(reason):
    calls = []
    def fetch(url):
        calls.append(url)
        raise ValueError(reason)
    with pytest.raises(ValueError, match=reason):
        m.collect(settings, items, '2026-12-25', fetch, [])
    assert len(calls) == 1


def test_currency_is_fatal():
    with pytest.raises(ValueError, match='RUB'):
        m.collect(settings, {'milk':items['milk']}, '2026-12-25',
                  lambda url: card().replace('RUB','USD'), [])
