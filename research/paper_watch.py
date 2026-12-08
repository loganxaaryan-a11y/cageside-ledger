"""First observed signals per event, pair and hypothesis. Public research only."""
import csv
import datetime as dt
import json
from collections import defaultdict
from pathlib import Path
from identity import fighter_key


def record_watch(root, inputs, now):
    data=json.loads((root/'dist/data.json').read_text())
    e=data['event']
    if now >= dt.datetime.fromisoformat(e['firstBoutAt']):
        return
    ref=root/'dist/journal/paper-watch.json'
    saved=json.loads(ref.read_text()) if ref.exists() else {}
    with (inputs/'events.csv').open() as f:
        dates={r['EVENT'].strip():dt.datetime.strptime(r['DATE'],'%B %d, %Y').date() for r in csv.DictReader(f) if r.get('DATE')}
    history=defaultdict(list)
    with (inputs/'greco.csv').open() as f:
        used=set()
        for r in csv.DictReader(f):
            day=dates.get(r['EVENT'].strip())
            if not day or day>=dt.date.fromisoformat(e['date']) or r['URL'].strip() in used:
                continue
            used.add(r['URL'].strip())
            for name in r['BOUT'].split(' vs. '):
                history[fighter_key(name)].append((day,r['METHOD'].strip()))
    for fight in data['card']:
        a,b=fight['a'],fight['b']
        names=[a['name'],b['name']]
        quote=e.get('moneylines',{}).get('|'.join(names))
        if not quote or quote['lines'][0]==quote['lines'][1]:
            continue
        fav=int(quote['lines'][1]<quote['lines'][0])
        h=[sorted(history[fighter_key(n)],reverse=True) for n in names]
        hits={}
        if all(len(s)>=3 and sum(m in ('KO/TKO','Submission') for _,m in s[:3])<=1 for s in h):
            hits['low-finish favorite']=fav
        if h[fav] and (dt.date.fromisoformat(e['date'])-h[fav][0][0]).days<=90:
            hits['quick-return favorite']=fav
        p=fight['p']
        if p is not None and p!=.5:
            pick=int(p<.5)
            if max(p,1-p)>=.7 and pick==fav:
                hits['70% model and market agree']=pick
            if pick!=fav:
                hits['model picks underdog']=pick
        if fight['vet']:
            hits['younger vs declining veteran']=int(a['age']>b['age'])
        for idx,(g,s) in enumerate(((a,b),(b,a))):
            if min(g['minutes'],s['minutes'])<30 or p is None:
                continue
            if g['tda']>=4 and g['td']>=1.5 and s['tda']<=2 and s['sl']-s['sa']>=.5 and (s['tdd'] or 0)>=.75:
                hits['striker with 75% takedown defense']=1-idx
        for rule,idx in hits.items():
            key='|'.join([e['id'],*sorted(names),rule])
            saved.setdefault(key,dict(event=e['id'],date=e['date'],names=names,rule=rule,pick=names[idx],
                line=quote['lines'][idx],book=quote['book'],source=quote['source'],observed=quote['observed'],
                recorded=now.isoformat(),statsThrough=data['statsThrough']))
    ref.write_text(json.dumps(saved,indent=2,ensure_ascii=False)+'\n')
