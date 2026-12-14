import json
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'research'))
from refresh_public import prices

archive=json.loads((root/'dist/results.json').read_text())
rows=archive['ufc-saudi-arabia-20261205']['bouts']
for key in ('Serghei Spivac|Mario Pinto','Israel Adesanya|Shara Magomedov'):
    assert rows[key]['status']=='void' and rows[key]['winner'] is None
for key,w in [('Anvarbek Daniyalbekov|Robert Bryczek','Anvarbek Daniyalbekov'),('Israel Adesanya|Roman Kopylov','Roman Kopylov')]:
    assert rows[key]['winner']==w and rows[key]['issued'] is None and rows[key]['p_a'] is None and rows[key]['p_limited'] is None
assert sum(r['winner'] is not None for r in rows.values())==14
fighters=[{'id':'31','athlete':{'displayName':'Red'}},{'id':'45','athlete':{'displayName':'Blue'}}]
def side(athlete,price):
    return {'athlete':{'$ref':'https://example.org/athletes/'+athlete},'current':{'moneyLine':{'american':price}}}
book={'provider':{'name':'DraftKings'},'homeAthleteOdds':side('45','+120'),'awayAthleteOdds':side('31','-142')}
assert prices([book],fighters,['Red','Blue'])==[-142,120]
assert prices([dict(book,homeAthleteOdds=side('47','+120'))],fighters,['Red','Blue'])==[None,None]
assert prices([dict(book,homeAthleteOdds=side('45',''))],fighters,['Red','Blue'])==[None,None]
print('Verified Dec 5 replacements, all 14 decisions on winners, and fighter-specific paired odds.')

# UFC posts combined cards before main/prelim assignments. The viewing
# schedule has the actual first start. Promotional tiles repeat fight IDs.
from unittest.mock import patch
import refresh_public as refresh

fight = """
<div class="c-listing-fight" data-fmid="42">
  <span class="corner-name--red">Red</span>
  <span class="corner-name--blue">Blue</span>
  <span class="fight__class-text">Featherweight Bout</span>
  <span class="result-text method">Could Not Continue</span>
  <div class="c-listing-fight__outcome--no-contest">NC</div>
</div>
"""
combined = f"""
<html><head><title>UFC Fight Night: Red vs Blue | UFC</title></head><body>
<div class="view view-event-fights"><div class="broadcaster__time" data-timestamp=""></div>{fight}</div>
<div class="c-listing-viewing-option__time" data-timestamp="1800147600"></div>
<div class="c-listing-viewing-option__time" data-timestamp="1800136800"></div>
<div data-fmid="42">Promo</div></body></html>"""
section = f'<div id="main-card"><div class="broadcaster__time" data-timestamp="1800136800"></div>{fight}</div>'
bouts, start = refresh.official_card(combined)
assert start == refresh.instant('2027-01-16T22:00Z')
assert len(bouts)==1 and bouts[0]['group']=='unassigned'
assert refresh.official_card(section)[0][0]['group']=='main-card'
for broken in (combined.replace(fight,fight*2), combined.replace(fight,''), combined.replace('data-timestamp','data-other')):
    try:
        refresh.official_card(broken)
    except ValueError:
        pass
    else:
        raise AssertionError('Accepted an incomplete or duplicate official card')

bout = dict(id='7', date=start.isoformat(), competitors=[dict(c,winner=False) for c in fighters],
            status={'type':{'state':'pre','completed':False}},format={'regulation':{'periods':5}})
event = dict(id='10',date=bout['date'],name='UFC Fight Night',competitions=[bout],
             venues=[{'fullName':'Arena','address':{'city':'Dallas'}}],links=[{'href':'https://www.espn.com/'}],
             status={'type':{'completed':True}})
now = refresh.instant('2026-12-14T00:00Z')
with patch.object(refresh,'fetch',side_effect=[combined,b'{"items":[]}']):
    meta, card = refresh.current_card(event,{},now)
    assert meta['mainCount'] is None and card[0]['scheduled_rounds']==5 and not meta['moneylines']
with patch.object(refresh,'fetch',return_value=combined):
    for bad in (dict(event,competitions=[]),dict(event,date='2027-01-16T23:00Z')):
        try:
            refresh.current_card(bad,{},now)
        except ValueError:
            pass
        else:
            raise AssertionError('Accepted mismatched schedule or opponents')

def settle(page,completed,winner=False):
    bout['status']['type']['completed']=completed
    bout['competitors'][0]['winner']=winner
    output={}
    with patch.object(refresh,'fetch',return_value=page):
        refresh.settled_event(event,'test',[{'id':'test','asOf':start.isoformat()}],output)
    return output['test']['bouts']['Red|Blue']

void=settle(section,True)
assert void['status']=='void' and void['method']=='No Contest' and void['winner'] is None
for pending in (settle(section,False),settle(section,True,True),
                settle(section.replace('outcome--no-contest','unconfirmed'),True)):
    assert not pending.get('status') and not pending['method'] and not pending['winner']
print('Verified grouped and unassigned cards, first start, conflicts and no-contest settlement.')

sha = 'a' * 40
with patch.object(refresh.subprocess, 'check_output', return_value=sha+'\tHEAD\n'), \
     patch.object(refresh, 'fetch', side_effect=AssertionError('Unnecessary API request')):
    assert refresh.history_revision('owner/test') == sha
with patch.object(refresh.subprocess, 'check_output', side_effect=OSError()), \
     patch.object(refresh, 'fetch', return_value=json.dumps({'sha':sha})):
    assert refresh.history_revision('owner/test') == sha
for ref in ('invalid\tHEAD', sha+'\trefs/heads/other', ''):
    with patch.object(refresh.subprocess, 'check_output', return_value=ref):
        try:
            refresh.history_revision('owner/test')
        except ValueError:
            pass
        else:
            raise AssertionError('Accepted invalid history revision')
print('Verified Git-based history resolution, API fallback and revision checks.')

# Context-1 uses pre-bout values and an identical price rule on either corner.
from context_model import changed, consensus, factors, estimate, PARAMS
assert not changed({'division':'UFC Interim Heavyweight Title'},'Heavyweight')
assert changed({'division':'Featherweight'},'Lightweight')
assert consensus(.72,.6,[-350,275])
assert consensus(.28,.4,[275,-350])
for p,base,lines in [(.69,.55,[-350,275]),(.79,.49,[-350,275]),
                      (.77,.68,[-125,105]),(.77,.68,[None,None]),(None,.75,[-350,275])]:
    assert not consensus(p,base,lines)
a=dict(age=39,elo=1614,total=2,minutes=20,sl=5,sa=4,td=.2,sub=.1,kd=1,tda=.4,
       tdd=.8,history=[dict(date='2026-01-01',win=1)]*2,division='Heavyweight')
b=dict(a,age=31,elo=1530,sl=4)
prior=dict(quality=.1,minutes=10,margin=.2,damage=1,knockdowns=1,residual=8,
           finish=1,stopped=0,defended=2,faced=3,landed=1,attempted=2)
left,right=[prior]*2,[dict(prior,residual=-3,quality=.6)]*2
params=json.loads(PARAMS.read_text())
p=estimate(factors(a,b,left,right,start.date(),'Heavyweight'),params)
q=estimate(factors(b,a,right,left,start.date(),'UFC Heavyweight Title Bout'),params)
assert 0 < p < 1 and abs(p+q-1)<1e-12

# Issue both estimates from a pre-bout snapshot. Ignore a later revised pick.
import tempfile
with tempfile.TemporaryDirectory() as td, patch.object(refresh,'DIST',Path(td)):
    snaps=[]
    for i,(stamp,forecast) in enumerate([(now.isoformat(),.72),(start.isoformat(),.28)]):
        name=f'{i}.csv'
        (Path(td)/name).write_text('fighter_a,fighter_b,issued,p_a,p_context,consensus\n'
                                  f'Red,Blue,{stamp},0.61,{forecast},True\n')
        snaps.append(dict(id='trial',asOf=stamp,file=name))
    bout['competitors'][0]['winner']=False
    output={}
    with patch.object(refresh,'fetch',return_value=section):
        refresh.settled_event(event,'test',snaps,output)
    r=output['trial']['bouts']['Red|Blue']
    assert r['p_context']==.72 and r['p_a']==.61 and r['consensus'] and r['status']=='void'
print('Verified context symmetry, consensus gates, title normalization and pre-start cutoff.')
