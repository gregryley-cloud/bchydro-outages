"""One scheduled collection: append a validated aggregate to the archive checkout."""
import argparse, json, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from history import summarize

FEED = 'https://www.bchydro.com/power-outages/app/outages-map-data.json'
RETENTION = 90 * 86400

def fetch_feed():
    with urlopen(Request(FEED, headers={'User-Agent': 'OutageDashboard/1.1', 'Accept': 'application/json'}), timeout=20) as r:
        raw = r.read(20_000_001)
    if len(raw) > 20_000_000:
        raise ValueError('Feed too large')
    data = json.loads(raw)
    # Validate all counts before accepting even a live or archived sample.
    summarize(data)
    return raw

def date_key(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%d')

def write_json(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')
    tmp.replace(path)

def append_snapshot(root, rows, now=None):
    now = int(time.time() if now is None else now)
    groups = summarize(rows)
    day = date_key(now)
    folder = root / 'snapshots'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (day + '.json')
    records = json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
    if not any(s['t']//300 == now//300 for s in records):
        records.append({'t': now, 'groups': groups})
        records.sort(key=lambda s: s['t'])
        write_json(path, records)
    # Keep the UTC day intersecting the rolling 90 day window.
    cutoff = date_key(now - RETENTION)
    for file in folder.glob('????-??-??.json'):
        if file.stem < cutoff:
            file.unlink()
    days = sorted(f.stem for f in folder.glob('????-??-??.json'))
    write_json(root / 'manifest.json', {'schema': 1, 'days': days})
    return now, groups['province']['BC']

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('archive', type=Path)
    args = p.parse_args()
    for attempt in range(2):
        try:
            raw = fetch_feed()
            break
        except Exception:
            if attempt:
                raise
            time.sleep(5)
    rows = json.loads(raw)
    t, totals = append_snapshot(args.archive, rows)
    try:
        from research import record
        record(args.archive, rows, t)
    except Exception as exc:
        print(f'RESEARCH COLLECTION FAILED: {exc}', flush=True)
    print(f'{date_key(t)}: recorded {totals[0]} customers out in {totals[1]} incidents')
