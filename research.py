"""Research-only outage age aggregations. Public data, no customer identities/locations."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from history import outage_type
import json, time

SLOT_SECONDS = 900
FIELDS = ('customers','incidents','customers24','incidents24','customers48','incidents48','customers72','incidents72','unknownAgeCustomers','unknownAgeIncidents')

def age_groups(rows, t):
    groups = {'BC': [0]*10}
    for o in rows:
        if outage_type(o) == 'planned' or o.get('showDateOn') is True:
            continue
        n = int(o['numCustomersOut'])
        if n <= 0:
            continue
        off = o.get('dateOff')
        age = (t - off/1000)/3600 if isinstance(off, (int,float)) and 0 < off <= t*1000 else None
        for name in ('BC', 'Region: '+str(o.get('regionName') or 'Unknown'),
                     'Community: '+str(o.get('municipality') or 'Unknown')):
            v = groups.setdefault(name,[0]*10)
            v[0] += n
            v[1] += 1
            if age is None:
                v[8] += n
                v[9] += 1
            else:
                for i,h in ((2,24),(4,48),(6,72)):
                    if age >= h:
                        v[i] += n
                        v[i+1] += 1
    return groups

def record(root, rows, t):
    from collect_history import write_json, date_key
    folder = root / 'snapshots' / 'research'
    folder.mkdir(parents=True, exist_ok=True)
    day = date_key(t)
    path = folder / (day+'.json')
    previous = json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
    if not any(int(datetime.fromisoformat(s['t']).timestamp())//SLOT_SECONDS == t//SLOT_SECONDS for s in previous):
        previous.append({'t':datetime.fromtimestamp(t,timezone.utc).isoformat(),'groups':age_groups(rows,t)})
        previous.sort(key=lambda x:x['t'])
        write_json(path,previous)
    # Research snapshots have no rolling deletion; one sample per 15-minute slot.
    days = sorted(f.stem for f in folder.glob('????-??-??.json'))
    write_json(folder/'manifest.json',{'schema':1,'days':days})

def read_range(days=7, end=None):
    from archive import get_json
    if not 1 <= days <= 30:
        raise ValueError('days must be 1 to 30')
    today = datetime.now(timezone.utc).date()
    end = datetime.strptime(end,'%Y-%m-%d').date() if end else today
    start = end-timedelta(days=days-1)
    try:
        manifest=get_json('snapshots/research/manifest.json',60)
    except Exception:
        return {'rows':[],'status':'Research archive not yet available','failedDays':[]}
    if manifest.get('schema') != 1:
        raise ValueError('Unknown research schema')
    dates = [d for d in manifest.get('days',[]) if start.isoformat() <= d <= end.isoformat()]
    def read(day):
        try:
            rows=get_json('snapshots/research/'+day+'.json',60 if day>=today.isoformat() else 3600)
            if not isinstance(rows,list) or any(not isinstance(s.get('groups'),dict) or not isinstance(s.get('t'),str) for s in rows):
                raise ValueError('Invalid research day')
            return day,rows
        except Exception:
            return day,None
    rows=[]; failed=[]
    with ThreadPoolExecutor(max_workers=5) as pool:
        for day, result in pool.map(read,dates):
            if result is None: failed.append(day)
            else: rows.extend(result)
    return {'rows':sorted(rows,key=lambda s:s['t']), 'failedDays':failed,
            'status': 'Available' if rows else 'No collected samples in selected window',
            'firstDay':manifest['days'][0] if manifest.get('days') else None,
            'lastDay':manifest['days'][-1] if manifest.get('days') else None}
