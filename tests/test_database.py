import sqlite3
import pytest
from database import append,read


def test_history(tmp_path):
    path = tmp_path/'demo.sqlite'
    append(path=path)
    before = read(True,path)
    assert len(before)>=52 and append(path=path)==0
    row = before.iloc[0].to_dict()
    row['Цена упаковки'] += 1
    row['Цена'] = round(row['Цена упаковки']/row['Фасовка'],6)
    assert append([row],path)==1
    assert append([row],path)==0
    assert len(read(True,path))==len(before)+1
    assert read(True,path).iloc[:-1].equals(before)
    assert len(read(False,path))==len(read(True,path).drop_duplicates(['Дата','Группа']))
    with sqlite3.connect(path) as db:
        for sql in ['DELETE FROM prices','UPDATE prices SET Цена=1']:
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(sql)
