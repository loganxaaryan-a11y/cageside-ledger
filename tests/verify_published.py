"""Check production's card, odds, complete results, journal and freshness."""
import json
import time
from pathlib import Path
from urllib.request import urlopen

root = Path(__file__).resolve().parents[1] / 'dist'
paths = ('data.json','results.json','journal/index.json','refresh.json')
# A raw GitHub edge can keep the previous main revision for 300 seconds.
# Allow that cache to expire before reporting a real production mismatch.
deadline = time.monotonic() + 420
while True:
    try:
        for path in paths:
            with urlopen(f'https://cageside-ledger.vercel.app/{path}?verify={int(time.time())}',timeout=15) as response:
                if json.load(response) != json.loads((root/path).read_text()):
                    raise ValueError('Published data differs: '+path)
        print('Verified production card, results, journal and freshness.')
        break
    except (OSError,ValueError) as exc:
        if time.monotonic() >= deadline:
            raise
        print(exc,flush=True)
        time.sleep(20)
