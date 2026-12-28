import json
from magnit import ROOT


def render(history,items):
    folder = ROOT/'reports'
    folder.mkdir(exist_ok=True)
    data = history.to_json(orient='records',force_ascii=False).replace('<',r'\u003c')
    (folder/'prices.html').write_text(PAGE.replace('DATA_HERE',data).replace('ITEMS_HERE',json.dumps(items,ensure_ascii=False).replace('<',r'\u003c')),encoding='utf8')


PAGE = r"""<!doctype html><html lang=ru><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>История цен</title><style>
body{font:15px system-ui;background:#f3f6fa;color:#162942;margin:4% auto;width:92%;max-width:1200px}
small,a,b{color:#006961}h1{margin:6px 0 18px}input,select,button{padding:10px;border:1px solid #bbcdd4;border-radius:7px;background:white;color:inherit;font:inherit}
button{cursor:pointer}section{display:flex;gap:8px;flex-wrap:wrap}div{overflow:auto;background:white;border-radius:12px;max-height:65vh}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:12px;border-bottom:1px solid #e4ebef}
th{position:sticky;top:0;background:#12354b;color:white}tr:hover{background:#e6f6f2}td:first-child{white-space:nowrap}
</style><small>МАГНИТ · КРАСНОДАР · 992301</small><h1>История цен</h1>
<section><input id=q placeholder="Поиск по названию"><select id=day><option value="">Все даты</option></select>
<select id=cat><option value="">Все категории</option></select>
<select id=sort><option>Сначала новые</option><option>Сначала дешёвые</option><option>Сначала дорогие</option><option>По названию</option></select>
<select id=mode><option>Все цены</option><option>Только пропуски</option></select>
<button id=save>Скачать выборку CSV</button><button onclick="location.reload()">Сбросить</button></section>
<p><b id=count></b> · Исключение скрывает товар за все даты. В базе остаются все версии цен.</p>
<div><table><thead><tr><th>Дата<th>Товар и ссылка<th>Категория<th>Упаковка, ₽<th>За кг или л<th>Фильтр</tr></thead><tbody id=rows></tbody></table></div>
<script>
const data=DATA_HERE, hidden=new Set(), el=id=>document.getElementById(id);
const catalog=ITEMS_HERE, missing=[];
for(const date of new Set(data.map(r=>r.Дата))){
 const seen=new Set(data.filter(r=>r.Дата===date).map(r=>r.Группа));
 for(const [group,item] of Object.entries(catalog)){
  if(!seen.has(group))missing.push({Дата:date,Группа:group,Товар:item.name,Источник:item.url,Категория:item.category,Мера_измерения:item.unit,Цена:null,id:0});
 }
}
let visible=[];
function csvText(){
 const keys=['Дата','Группа','Товар','Категория','Цена упаковки','Цена','Мера_измерения','Источник','Запись'];
 const quote=v=>'"'+String(v??'').replaceAll('"','""')+'"';
 return '\uFEFF'+[keys,...visible.map(r=>keys.map(k=>r[k]))].map(row=>row.map(quote).join(';')).join('\r\n');
}
el('save').onclick=()=>{
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csvText()],{type:'text/csv;charset=utf-8'}));
 a.download='selection.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000);
};
for(const [id,key] of [['day','Дата'],['cat','Категория']]){
 for(const v of [...new Set(data.map(r=>r[key]))].sort())el(id).add(new Option(v,v))
}
function draw(){
const source=el("mode").selectedIndex===1?missing:data;
const a=visible=source.filter(r=>!hidden.has(r.Группа)&&(!el('day').value||r.Дата===el('day').value)&&(!el('cat').value||r.Категория===el('cat').value)&&r.Товар.toLowerCase().includes(el('q').value.toLowerCase()));
a.sort((x,y)=>[y.Дата.localeCompare(x.Дата)||y.id-x.id,x.Цена-y.Цена,y.Цена-x.Цена,x.Товар.localeCompare(y.Товар,'ru')][el('sort').selectedIndex]);
el('count').textContent='Записей '+a.length+' из '+source.length+' · Исключено товаров '+hidden.size;
el('rows').replaceChildren();
for(const r of a){
const tr=el('rows').insertRow();tr.insertCell().textContent=r.Дата;
const link=document.createElement('a');link.textContent=r.Товар;link.href=r.Источник;link.target='_blank';link.rel='noopener';tr.insertCell().append(link);
for(const v of r.Цена===null?[r.Категория,'Нет цены','—']:[r.Категория,r['Цена упаковки'].toFixed(2),r.Цена.toFixed(2)+' ₽/'+r.Мера_измерения])tr.insertCell().textContent=v;
const btn=document.createElement('button');btn.textContent='Исключить';btn.onclick=()=>{hidden.add(r.Группа);draw()};tr.insertCell().append(btn)
}}
document.oninput=draw;draw()
</script></html>"""
