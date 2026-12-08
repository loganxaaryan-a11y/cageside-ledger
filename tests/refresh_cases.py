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
