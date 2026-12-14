"""Pre-bout features for the independent context forecast. Read prior dates only."""
import datetime as dt
import json
import math
from pathlib import Path

from props import division as normalize

ROOT = Path(__file__).resolve().parent
PARAMS = ROOT / 'context-v1.json'


def division(name):
    # Fight history drops the trailing " Bout", including on title bouts.
    return normalize(name or '').removesuffix(' title').strip()


def changed(side, current):
    old, new = division(side['division']), division(current)
    return bool(old and new and old != new and 'bmf' not in old + new)


def sign_probability(z):
    return 1 / (1 + math.exp(-z))


def prior_record(side, opponent, stats, other, win, method):
    """All rates used as expectations are from before this bout."""
    minutes = stats['secs'] / 60
    expected = (opponent['sa'] or 0) - (opponent['sl'] or 0)
    expected *= opponent['minutes'] / (opponent['minutes'] + 15)
    return dict(quality=(opponent['elo']-1500)/100, minutes=minutes,
                residual=stats['sl']-stats['sa']-minutes*expected,
                damage=other['kd'], knockdowns=stats['kd'],
                defended=stats['stuff'], faced=stats['opp_tda'],
                landed=stats['td'], attempted=stats['tda'],
                stopped=int(not win and method.startswith('KO')),
                finish=int(win and (method.startswith('KO') or method=='Submission')),
                margin=win-1/(1+10**((opponent['elo']-side['elo'])/400)))


def factors(a,b,ha,hb,day,current):
    def side(s,opp,h,other):
        last=h[-3:]
        recent=h[-5:]
        days=(day-dt.date.fromisoformat(s['history'][-1]['date'])).days
        def total(key, history=h):
            return sum(r[key] for r in history)
        m=s['minutes']
        defn=(total('defended',other)+3)/(total('faced',other)+5)
        pressure=15*total('attempted')/(m+20)
        return {
            'base': [(s['elo']-1500)/100, (s['age']-30)/5, max(0,s['age']-32)/5,
                     math.log1p(s['total']), sum(v['win'] for v in s['history'][-3:])/len(last),
                     s['sl']-s['sa'],s['td'],s['sub'],s['kd'],
                     s['tda']*(1-(opp['tdd'] if opp['tdd'] is not None else .6))],
            'experience': [(s['sl']-s['sa'])*20/(m+20), math.log1p(m/15), min(1,m/45)],
            'opposition': [total('quality',recent)/len(recent),total('margin',last)/3],
            'recent_striking': [total('residual',last)/(10+total('minutes',last))],
            'damage': [total('stopped',last),total('damage')*15/(m+30),
                       total('knockdowns')*15/(m+30),total('finish',last)],
            'wrestling': [pressure*(1-defn),15*(total('landed')+1)/(20+m),
                          pressure/math.sqrt(1+total('faced',other)),
                          (total('defended')+3)/(total('faced')+5)],
            'inactivity': [math.log1p(days/180), int(days>365),int(days<=60)],
            'division': [int(changed(s,current))],
            'age_by_division': [(s['age']-30)/5 * int(division(current)==d)
                                for d in ('heavyweight','light heavyweight')],
        }
    x,y=side(a,b,ha,hb),side(b,a,hb,ha)
    return {k:[i-j for i,j in zip(x[k],y[k])] for k in x}


def vector(groups,keys):
    return [v for k in keys for v in groups[k]]


def estimate(groups,params):
    values=vector(groups,params['groups'])
    return sign_probability(sum(a*b for a,b in zip(values,params['coef'],strict=True)))


def consensus(p, base, prices):
    """Require two independent sources of confidence plus CL-1 direction."""
    if p is None or base is None or any(v is None or abs(v)<100 for v in prices):
        return False
    a,b = [100/(100+v) if v>0 else -v/(100-v) for v in prices]
    fair = a/(a+b)
    return (p>=.70 and base>.5 and fair>=.70) or (p<=.30 and base<.5 and fair<=.30)
