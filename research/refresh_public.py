"""Refresh the public projection. Run in a clean checkout; publish only on success."""
import concurrent.futures
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from lxml import html
from identity import fighter_key
from context_model import consensus

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / 'research'
DIST = ROOT / 'dist'
UTC = dt.timezone.utc
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard?dates='
CORE = 'https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc/events'
GROUPS = ('main-card', 'prelims-card', 'early-prelims')
FIELDS = ('fighter_a', 'fighter_b', 'division', 'odds_a', 'odds_b', 'scheduled_rounds')


def fetch(url):
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={'User-Agent': 'Cageside-Ledger/1.0'}), timeout=35) as response:
                return response.read()
        except HTTPError as exc:
            if exc.code < 500 and exc.code != 429:
                raise
        except OSError:
            pass
        if attempt < 2:
            time.sleep(2 ** attempt)
    raise RuntimeError(f'Upstream unavailable: {url}')


def save(path, data):
    path.write_text(json.dumps(data, allow_nan=False, indent=2) + '\n')


def instant(value):
    return dt.datetime.fromisoformat(value.replace('Z', '+00:00'))


def pair(names):
    return tuple(sorted(fighter_key(n) for n in names))


def official_url(event):
    title = event['name']
    numbered = re.match(r'UFC (\d+)\b', title)
    date = instant(event['date'])
    slug = 'ufc-' + numbered[1] if numbered else date.strftime('ufc-fight-night-%B-%d-%Y').lower()
    return 'https://www.ufc.com/event/' + slug


def official_card(page):
    doc = html.fromstring(page)
    bouts, starts = [], []
    sections = [(group, doc.xpath('//*[@id=$group]//*[@data-fmid]', group=group))
                for group in GROUPS]
    if not any(nodes for _, nodes in sections):
        # Before broadcast groups are assigned UFC posts one combined list.
        # Exclude promotional tiles elsewhere on the page with the same IDs.
        nodes = doc.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," view-event-fights ")]//*[@data-fmid]')
        sections = [('unassigned', nodes)]
    for group, nodes in sections:
        if not nodes:
            continue
        if group == 'unassigned':
            times = doc.xpath('//*[contains(@class,"listing-viewing-option__time")]/@data-timestamp')
        else:
            times = doc.xpath('//*[@id=$group]//*[contains(@class,"broadcaster__time")]/@data-timestamp', group=group)
        times = [int(t) for t in times if t.isdigit() and int(t)>0]
        if not times:
            raise ValueError(f'Missing start time for {group}')
        starts.append(min(times))
        for node in nodes:
            names = [' '.join(n.text_content().split()) for n in node.xpath('.//*[contains(@class,"corner-name--")]')]
            if len(names) != 2 or not all(names):
                raise ValueError('Incomplete official fighter names')
            division = node.xpath('string(.//*[contains(@class,"__class-text")])').strip().removesuffix(' Bout')
            winner = None
            for side, name in zip(('red','blue'), names):
                if node.xpath('.//*[contains(@class,$side)]//*[contains(@class,"outcome--win")]',side='corner-body--'+side):
                    winner = name
            method = node.xpath('string(.//*[contains(@class,"result-text method")])').strip()
            # The stoppage reason (e.g. "Could Not Continue") is not the ruling.
            if not winner and node.xpath('.//*[contains(@class,"outcome--no-contest")]'):
                method = 'No Contest'
            elif not winner and node.xpath('.//*[contains(@class,"outcome--draw")]'):
                method = 'Draw'
            bouts.append(dict(names=names, group=group, division=division, winner=winner, method=method))
    if not bouts or len({pair(b['names']) for b in bouts}) != len(bouts):
        raise ValueError('Missing or duplicate UFC bouts')
    return bouts, dt.datetime.fromtimestamp(min(starts), UTC)


def scoreboard_bouts(event):
    return {pair(c['athlete']['displayName'] for c in b['competitors']): b for b in event['competitions'] if len(b['competitors']) == 2}


def prices(items, fighters, names):
    ids = {fighter_key(c['athlete']['displayName']): c['id'] for c in fighters}
    for item in items:
        if item.get('provider', {}).get('name') != 'DraftKings':
            continue
        by_id = {}
        for side in ('homeAthleteOdds', 'awayAthleteOdds'):
            data = item.get(side, {})
            price = data.get('current', {}).get('moneyLine', {}).get('american', '')
            if not re.fullmatch(r'[+-]?\d+', str(price)) or abs(int(price)) < 100:
                break
            athlete = urlparse(data.get('athlete', {}).get('$ref', '')).path.rsplit('/', 1)[-1]
            by_id[athlete] = int(price)
        if len(by_id) == 2 and set(by_id) == set(ids.values()):
            return [by_id[ids[fighter_key(n)]] for n in names]
    return [None, None]


def current_card(event, old, now):
    url = official_url(event)
    page = fetch(url)
    fights, start = official_card(page)
    title = html.fromstring(page).xpath('string(//head/title)').split('|')[0].strip()
    if abs(start - instant(event['date'])) > dt.timedelta(hours=8) or start <= now:
        raise ValueError('Unverified future start')
    matches = scoreboard_bouts(event)
    unassigned = fights[0]['group'] == 'unassigned'
    if unassigned and (start != instant(event['date']) or
                       {pair(f['names']) for f in fights} != set(matches)):
        raise ValueError('Combined UFC card does not match ESPN start or matchups')
    old_quotes = old.get('moneylines', {}) if old.get('espnId') == event['id'] else {}
    divisions = {'Flyweight','Bantamweight','Featherweight','Lightweight','Welterweight',
                 'Middleweight','Light Heavyweight','Heavyweight','Catchweight',
                 "Women's Strawweight","Women's Flyweight","Women's Bantamweight","Women's Featherweight"}
    def read_fight(f):
        names = f['names']
        match = matches.get(pair(names))
        lines, rounds, quote = [None, None], None, None
        if match:
            if match['status']['type']['state'] != 'pre':
                raise ValueError('ESPN reports a started bout')
            rounds = match.get('format', {}).get('regulation', {}).get('periods')
            source = f"{CORE}/{event['id']}/competitions/{match['id']}/odds"
            try:
                items = json.loads(fetch(source))['items']
            except HTTPError as exc:
                if exc.code != 404:
                    raise
                items = []
            lines = prices(items, match['competitors'], names)
            if lines[0] is not None:
                quote = dict(book='DraftKings', lines=lines, source=source, observed=now.isoformat())
                prev = old_quotes.get('|'.join(names), {})
                if all(prev.get(k) == quote[k] for k in ('source','book','lines')):
                    quote['observed'] = prev['observed']
        division = f['division']
        if division not in divisions:
            label = (match or {}).get('type', {}).get('abbreviation', '')
            if label.startswith('W '):
                label = "Women's " + label[2:]
            division = 'Catchweight' if label == 'Catch Weight' else label
            if division not in divisions:
                raise ValueError(f"Unrecognized division for {names}: {f['division']}")
        return dict(zip(FIELDS, [*names, division, *lines, rounds if rounds in (3,5) else None])), quote
    if not title.startswith('UFC') or sum(pair(f['names']) in matches for f in fights) < len(fights)/2:
        raise ValueError('Insufficient agreement on the event identity')
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        parsed = list(pool.map(read_fight, fights))
    venue = event['venues'][0]
    meta = dict(id=old['id'] if old.get('date') == start.date().isoformat() else 'ufc-'+event['id'],
                espnId=event['id'], event=title, date=start.date().isoformat(),
                firstBoutAt=start.isoformat(), venue=venue['fullName']+' · '+venue['address']['city'],
                mainCount=None if unassigned else sum(f['group']=='main-card' for f in fights), oddsLabel='DraftKings via ESPN · paired current moneylines',
                sources=[['Official card and start',url],['ESPN event',event['links'][0]['href']]],
                moneylines={'|'.join(f['names']):q for f,(_,q) in zip(fights,parsed) if q}, propQuotes={})
    meta['winnerRevision']='Context-1'
    notes=json.loads((RESEARCH/'scouting.json').read_text()).get(event['id'],[])
    pairs={pair(f['names']) for f in fights}
    meta['scouting']={n['fighter']:n for n in notes if pair(n['pair']) in pairs}
    return meta, [r for r,q in parsed]


def settled_event(event, url, snapshots, archive):
    official, first = official_card(fetch(url))
    matches = scoreboard_bouts(event)
    actual = {pair(b['names']):b for b in official}
    if not set(actual).intersection(matches) or abs(instant(event['date'])-first)>dt.timedelta(hours=8):
        raise ValueError('Wrong results event')
    earliest = min([first]+[instant(b['date']) for b in matches.values()])
    forecasts = {}
    for snap in sorted(snapshots,key=lambda s:instant(s['asOf']),reverse=True):
        if instant(snap['asOf']) >= earliest:
            continue
        for r in csv.DictReader((DIST / snap['file']).open()):
            forecasts.setdefault(pair([r['fighter_a'],r['fighter_b']]),r)
    event_id = snapshots[0]['id']
    record = archive.setdefault(event_id, {})
    record.update(name=event['name'],date=first.date().isoformat(),firstBoutAt=earliest.isoformat(),source=url)
    rows = record.setdefault('bouts',{})
    for key in actual.keys() | forecasts.keys():
        f, b, r = actual.get(key), matches.get(key), forecasts.get(key)
        names = [r['fighter_a'],r['fighter_b']] if r else f['names']
        a, other = names
        entry = dict(a=a,b=other,issued=r['issued'] if r else None, winner=None,method='')
        for field in ('p_a','p_limited','p_distance','p_ko','p_submission'):
            entry[field] = float(r[field]) if r and r.get(field) else None
        if r and r.get('p_context'):
            entry.update(p_context=float(r['p_context']),consensus=r.get('consensus')=='True')
        if f and b and b['status']['type']['completed']:
            winners = [c['athlete']['displayName'] for c in b['competitors'] if c.get('winner')]
            if len(winners)==1 and f['winner'] and fighter_key(winners[0])==fighter_key(f['winner']):
                entry['winner'] = next(n for n in names if fighter_key(n)==fighter_key(winners[0]))
                method=f['method']
                entry['method']='Decision' if method.startswith('Decision -') else method
            elif (not f['winner'] and all(c.get('winner') is False for c in b['competitors'])
                  and re.search('draw|no contest',f['method'],re.I)):
                entry.update(status='void',method=f['method'])
        elif not f and not b and event['status']['type']['completed'] and set(actual)==set(matches):
            entry.update(status='void',method='Void · absent from both final cards')
        if entry['winner'] or entry['method'] or '|'.join(names) not in rows:
            rows['|'.join(names)]=entry
    record['bouts']=dict(sorted(rows.items()))


def history_revision(upstream):
    # Hosted runners can exhaust the shared anonymous GitHub API quota.
    # Resolve the exact public revision via Git, without fetching the repository.
    try:
        ref = subprocess.check_output(
            ['git', 'ls-remote', '--exit-code', f'https://github.com/{upstream}.git', 'HEAD'],
            text=True, timeout=30
        ).strip()
    except (OSError, subprocess.SubprocessError):
        sha = json.loads(fetch(f'https://api.github.com/repos/{upstream}/commits/HEAD'))['sha']
    else:
        sha, _, name = ref.partition('\t')
        if name != 'HEAD':
            raise ValueError('Unexpected history ref')
    if not re.fullmatch('[0-9a-f]{40}', sha):
        raise ValueError('Invalid history revision')
    return sha


def histories(folder):
    upstream='Greco1899/scrape_ufc_stats'
    sha=history_revision(upstream)
    def download(item):
        key,name=item
        data=fetch(f'https://raw.githubusercontent.com/{upstream}/{sha}/ufc_{name}.csv')
        if len(data)<10000:
            raise ValueError('Incomplete history file: '+name)
        (folder/(key+'.csv')).write_bytes(data)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download,dict(events='event_details',greco='fight_results',rounds='fight_stats',bios='fighter_tott').items()))
    tidy=gzip.decompress((RESEARCH/'inputs/tidy.csv.gz').read_bytes())
    if hashlib.sha256(tidy).hexdigest()!=json.loads((RESEARCH/'inputs/sha256.json').read_text())['tidy']:
        raise ValueError('Historical calibration checksum mismatch')
    (folder/'tidy.csv').write_bytes(tidy)
    return sha


def validate(data,rows):
    if len(rows)!=len(data['card']):
        raise ValueError('Model dropped a bout')
    for expected,f in zip(rows,data['card']):
        if [expected['fighter_a'],expected['fighter_b']] != [f['a']['name'],f['b']['name']] or f['lines'] != [expected['odds_a'],expected['odds_b']]:
            raise ValueError('Fighter or price order changed')
        if f.get('p') is not None and (f.get('context') is None or
                f.get('consensus') != consensus(f['context'],f['p'],f['lines'])):
            raise ValueError('Missing context estimate or inconsistent consensus')
        props=f.get('props',{})
        for p in [f.get('p'),f.get('context'),f.get('limited'),*[props.get(k) for k in ('distance','ko','koA','koB','submission','subA','subB')]]:
            if p is not None and not 0<=p<=1:
                raise ValueError('Invalid model probability')
        for total,a,b in [('submission','subA','subB'),('ko','koA','koB')]:
            if props.get(a) is not None and abs(props[a]+props[b]-props[total])>1e-8:
                raise ValueError('Inconsistent side probabilities')


def main():
    now=dt.datetime.now(UTC).replace(microsecond=0)
    old=json.loads((RESEARCH/'event.json').read_text())
    index=json.loads((DIST/'journal/index.json').read_text())
    archive=json.loads((DIST/'results.json').read_text())
    window=(now-dt.timedelta(days=21)).strftime('%Y%m%d')+'-'+(now+dt.timedelta(days=75)).strftime('%Y%m%d')
    feed=json.loads(fetch(ESPN+window))['events']
    results_only = '--results-only' in sys.argv
    for event in feed if results_only else []:
        day=event['date'][:10]
        snaps=[s for s in index if s['date']==day]
        if snaps and event['status']['type']['state']!='pre':
            url=official_url(event)
            settled_event(event,url,snaps,archive)
    if results_only:
        save(DIST/'results.json',archive)
        return
    upcoming=sorted((e for e in feed if instant(e['date'])>now and e['status']['type']['state']=='pre'),key=lambda e:e['date'])
    if not upcoming:
        save(DIST/'refresh.json',dict(checkedAt=now.isoformat(),status='No upcoming event in schedule feed'))
        print('No future event announced in ESPN window; retained latest card.')
        return
    meta, rows=current_card(upcoming[0],old,now)
    buf=io.StringIO()
    writer=csv.DictWriter(buf,FIELDS,lineterminator='\n')
    writer.writeheader(); writer.writerows(rows)
    with tempfile.TemporaryDirectory() as directory:
        folder=Path(directory)
        meta['statsRevision']=histories(folder)
        unchanged=meta=={k:v for k,v in old.items() if k!='asOf'} and (RESEARCH/'card.csv').read_text()==buf.getvalue()
        meta['asOf']=old['asOf'] if unchanged else now.isoformat()
        save(RESEARCH/'event.json',meta)
        (RESEARCH/'card.csv').write_text(buf.getvalue())
        if not unchanged:
            subprocess.run([sys.executable,RESEARCH/'model.py',folder],check=True)
        data=json.loads((DIST/'data.json').read_text())
        validate(data,rows)
        if dt.datetime.now(UTC)>=instant(meta['firstBoutAt']):
            raise ValueError('Event began during refresh')
        if not unchanged:
            subprocess.run([sys.executable,RESEARCH/'journal.py',folder],check=True)
        from paper_watch import record_watch
        record_watch(ROOT,folder,dt.datetime.now(UTC))
    save(DIST/'refresh.json',dict(checkedAt=now.isoformat(),status='Verified',eventId=meta['id'],priced=len(meta['moneylines']),bouts=len(rows)))
    print(meta['event'],len(rows),'bouts;',len(meta['moneylines']),'paired DraftKings lines; stats through',data['statsThrough'])


if __name__=='__main__':
    main()
