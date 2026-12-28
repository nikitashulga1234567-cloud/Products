"""Индексы цен фиксированной корзины. История открывается только на чтение."""
import argparse
import pandas as pd
from magnit import ROOT, HISTORY, catalog, version
from filters.filters import filter_by_group, filter_by_period, remove_duplicates


def clean(raw, settings, items):
    df = remove_duplicates(raw)
    df['Дата'] = pd.to_datetime(df['Дата'], format='%Y-%m-%d', errors='raise')
    for field in ['Цена', 'Количество', 'Цена упаковки', 'Фасовка']:
        df[field] = pd.to_numeric(df[field], errors='raise')
        if not df[field].between(0, 1e9, inclusive='neither').all():
            raise ValueError(f'Некорректное поле {field}')
    if (df.isna().any().any() or df.duplicated(['Дата','Группа']).any()
            or not df['Магазин'].astype(str).eq(settings['shop_code']).all()
            or not df['Корзина'].eq(version(items)).all()):
        raise ValueError('Пропуски, конфликтующие дубликаты или другая корзина')
    for day, obs in df.groupby('Дата'):
        if set(obs['Группа']) != set(items):
            raise ValueError(f'Неполное наблюдение {day}')
    for row in df.to_dict('records'):
        item = items[row['Группа']]
        if (row['Источник'] != item['url'] or row['Количество'] != item['qty']
                or row['Фасовка'] != item['amount'] or row['Категория'] != item['category']
                or row['Мера_измерения'] != item['unit'] or row['Товар'] != item['name']
                or abs(row['Цена упаковки']/item['amount'] - row['Цена']) > 1e-6):
            raise ValueError(f"Расхождение с TOML: {row['Группа']}")
    df['Стоимость'] = df['Цена'] * df['Количество']
    return df.sort_values(['Группа', 'Дата']).reset_index(drop=True)


def dynamics(df, by):
    keys = [by] if by else []
    result = df.groupby(keys + ['Дата'], as_index=False)['Стоимость'].sum()
    series = result.groupby(by)['Стоимость'] if by else result['Стоимость']
    base = series.transform('first') if by else result['Стоимость'].iloc[0]
    result['Индекс, база 100'] = 100 * result['Стоимость'] / base
    prior = result[keys + ['Дата','Стоимость']].copy()
    prior['Дата'] += pd.Timedelta(days=7)
    result = result.merge(prior.rename(columns={'Стоимость':'Неделю назад'}),
                          how='left', on=keys + ['Дата'])
    result['Изменение, %'] = (result['Стоимость']/result['Неделю назад'] - 1)*100
    return result.round({k: 4 for k in result.select_dtypes('number')})


def reports(df, settings):
    if df.empty:
        raise ValueError('Пустой период')
    group = dynamics(df, 'Группа')
    categories = dynamics(df, 'Категория').sort_values(
        ['Дата','Изменение, %'], ascending=[True,False])
    weekly = dynamics(df, None)
    target = settings['mrot_rub'] * settings['basket_share']
    weekly['Отклонение от цели, %'] = ((weekly['Стоимость']/target - 1)*100).round(3)
    weekly['В допуске'] = (weekly['Стоимость']-target).abs() <= settings['tolerance']*target
    changes = df.merge(group[['Дата','Группа','Изменение, %']], on=['Дата','Группа'])
    wide = df.pivot(index='Дата', columns='Группа', values='Цена').reset_index()
    return {'weekly_inflation':weekly, 'group_inflation':group,
            'category_comparison':categories, 'price_changes':changes,
            'basket_index':weekly[['Дата','Индекс, база 100']], 'prices_wide':wide}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--start', type=pd.Timestamp)
    parser.add_argument('--end', type=pd.Timestamp)
    parser.add_argument('--group', nargs='+')
    parser.add_argument('--exclude', nargs='+', default=[])
    parser.add_argument('--category', nargs='+')
    parser.add_argument('--sort', choices=['Цена','Дата','Товар','Группа'], default='Дата')
    parser.add_argument('--desc',action='store_true')
    parser.add_argument('--history',action='store_true')
    args = parser.parse_args()
    settings, items = catalog()
    from database import append, read
    from dashboard import render
    append()
    daily = read()
    history = read(True)
    render(history,items)
    full = daily.groupby('Дата')['Группа'].transform('size') == len(items)
    df = clean(daily.loc[full], settings, items)
    result = reports(df, settings)
    folder = ROOT / 'reports'
    folder.mkdir(exist_ok=True)
    for name, table in result.items():
        table.to_csv(folder / (name+'.csv'), sep=';', index=False, encoding='utf-8-sig')
    print(result['weekly_inflation'].to_string(index=False))
    view = (history if args.history else daily).copy()
    view['Дата'] = pd.to_datetime(view['Дата'])
    view = filter_by_period(view,args.start or view['Дата'].min(),args.end or view['Дата'].max())
    if args.group:
        view = filter_by_group(view,args.group)
    if args.category:
        view = view[view['Категория'].isin(args.category)]
    view = view[~view['Группа'].isin(args.exclude)].sort_values(args.sort,ascending=not args.desc)
    view.to_csv(folder/'filtered.csv',sep=';',index=False,encoding='utf-8-sig')
    print(view[['Дата','Группа','Товар','Цена']].to_string(index=False))


if __name__ == '__main__':
    main()
