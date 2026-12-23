"""Read aggregated history from GitHub, never recording samples on Render."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.request import Request, urlopen
import json, os, re, threading, time
from collect_history import date_key, RETENTION

BASE = os.environ.get('HISTORY_ARCHIVE_URL', 'https://raw.githubusercontent.com/gregryley-cloud/bchydro-outages/outage-history').rstrip('/')
cache = OrderedDict()
lock = threading.Lock()
MAX_DAYS = 8

def get_json(path, ttl):
    now = time.monotonic()
    with lock:
        old = cache.get(path)
        if old and now - old[0] < ttl:
            cache.move_to_end(path)
            return old[1]
    # Bust CDN cache at a limited rate for mutable files, never per user.
    suffix = '?v=' + str(int(time.time()//60)) if ttl <= 60 else ''
    with urlopen(Request(f'{BASE}/{path}{suffix}', headers={'User-Agent':'OutageDashboard/1.1', 'Accept':'application/json'}), timeout=10) as r:
        raw = r.read(12_000_001)
    if len(raw) > 12_000_000:
        raise ValueError('Archive file too large')
    value = json.loads(raw)
    with lock:
        cache[path] = (time.monotonic(), value)
        cache.move_to_end(path)
        while len(cache) > MAX_DAYS + 1:
            cache.popitem(last=False)
    return value

def read_day(day):
    try:
        age = time.time() - datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()
        rows = get_json(f'snapshots/{day}.json', 60 if age < 172800 else 3600)
        if not isinstance(rows, list) or any(not isinstance(s.get('t'), int) or date_key(s['t']) != day or not isinstance(s.get('groups'), dict) for s in rows):
            raise ValueError('Invalid archive day')
        return day, rows
    except Exception as exc:
        print('History day unavailable:', day, exc, flush=True)
        return day, None

def view(hours=24, level='province', place='', metric=0, now=None):
    if level not in ('province','region','city') or metric not in range(9):
        raise ValueError('Invalid history selection')
    if not 1 <= hours <= 2160:
        raise ValueError('Invalid range')
    now = int(time.time() if now is None else now)
    start = max(now - hours*3600, now - RETENTION)
    manifest = get_json('manifest.json', 60)
    if manifest.get('schema') != 1 or not isinstance(manifest.get('days'), list):
        raise ValueError('Invalid archive manifest')
    all_days = sorted({d for d in manifest['days'] if isinstance(d, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', d) and date_key(start) <= d <= date_key(now)}, reverse=True)
    names, points, failed = set(), [], []
    key = 'BC' if level == 'province' else place
    last = None
    # Process bounded chunks; do not cache a whole 90-day raw archive in memory.
    with ThreadPoolExecutor(max_workers=6) as pool:
        for i in range(0, len(all_days), 6):
            for day, rows in pool.map(read_day, all_days[i:i+6]):
                if rows is None:
                    failed.append(day)
                    continue
                # Include zero samples for a selected area with no outages.
                rows = [s for s in rows if start <= s['t'] <= now]
                for s in rows:
                    names.update(s['groups'].get(level, {}))
                if not key and names:
                    key = sorted(names)[0]
                for s in rows:
                    t, groups = s['t'], s['groups']
                    last = max(t, last or t)
                    if metric == 8:
                        v = groups.get('restored') if level == 'province' else None
                    else:
                        v = groups.get(level, {}).get(key, [0]*8)[metric]
                    if isinstance(v, (int, float)):
                        points.append([t, v])
    if place and place not in names and level != 'province':
        # A place may have had no outages in the whole range; retain it as the selection.
        names.add(place)
    return {'points': sorted(points), 'areas': sorted(names), 'place': key,
            'last': last, 'failedDays': failed, 'days': len(all_days)}
