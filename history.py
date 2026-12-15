import sqlite3, os, time, json
from pathlib import Path
DB=Path(os.environ.get('HISTORY_DB','history.sqlite3'))
RETENTION=7*86400

def connect():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=15)
    c.execute('CREATE TABLE IF NOT EXISTS snapshots (t INTEGER PRIMARY KEY, data TEXT NOT NULL)')
    return c

def outage_type(o):
    cause=str(o.get('cause') or '').strip().lower()
    if cause.startswith('planned work') or cause == 'planned outage': return 'planned'
    if cause and cause not in ('unknown','not available'): return 'unplanned'
    return 'unknown'

def record(rows, now=None, restored=None):
    now=int(time.time() if now is None else now); groups={'province':{'BC':[0,0,0,0,0,0,0,0]},'region':{},'city':{}}
    for o in rows:
        n=max(0,int(o['numCustomersOut']))
        region=str(o.get('regionName') or o.get('region') or 'Unknown region')
        city=str(o.get('municipality') or 'Unknown municipality')
        for level,key in [('province','BC'),('region',region),('city',city)]:
            v=groups[level].setdefault(key,[0]*8); v[0]+=n; v[1]+=1
            i={'planned':2,'unplanned':4,'unknown':6}[outage_type(o)]
            v[i]+=n; v[i+1]+=1
    with connect() as c:
        c.execute('DELETE FROM snapshots WHERE t < ?', (now-RETENTION,))
        c.execute('INSERT OR IGNORE INTO snapshots VALUES (?,?)',(now//300*300,json.dumps({**groups,'restored':restored})))

def read(now=None):
    now=int(time.time() if now is None else now)
    with connect() as c:
        c.execute('DELETE FROM snapshots WHERE t < ?', (now-RETENTION,))
        return [{'t':t,'groups':json.loads(d)} for t,d in c.execute('SELECT t,data FROM snapshots ORDER BY t')]
