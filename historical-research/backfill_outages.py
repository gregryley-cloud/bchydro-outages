"""Recover public outage-map observations from the full independent Git archive."""
import csv,gzip,subprocess,json,sys,datetime,collections,pathlib
repo=sys.argv[1]; out=pathlib.Path(sys.argv[2]);out.mkdir(exist_ok=True,parents=True)
log=subprocess.check_output(['git','-C',repo,'log','--reverse','--format=%H %ct','--','bchydro-outages.json'],text=True).splitlines()
proc=subprocess.Popen(['git','-C',repo,'cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
PST=datetime.timezone(datetime.timedelta(hours=-8)); UTC=datetime.timezone.utc
D={}; E={}; coverage={}; bad=[]; dates={}; causes=collections.Counter()
def day(t):return datetime.datetime.fromtimestamp(t,PST).date().isoformat()
def iso(t):return datetime.datetime.fromtimestamp(t,UTC).isoformat()
def writer(name,fields,rows):
    with gzip.open(out/name,'wt',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(fields);w.writerows(rows)
for i,line in enumerate(log):
    sha,t=line.split();t=int(t);d=day(t)
    proc.stdin.write((sha+':bchydro-outages.json\n').encode());proc.stdin.flush(); head=proc.stdout.readline().split()
    try:
        if len(head)!=3 or head[1]!=b'blob': raise ValueError('missing blob')
        blob=proc.stdout.read(int(head[2]));proc.stdout.read(1);rows=json.loads(blob)
        if not isinstance(rows,list):raise ValueError('invalid feed')
        if any(not isinstance(o,dict) or 'numCustomersOut' not in o for o in rows):raise ValueError('invalid rows')
    except Exception as e:bad.append([sha,t,str(e)]);continue
    c=coverage.setdefault(d,[0,t,t,0,sha,sha]);c[0]+=1;c[3]=max(c[3],t-c[2]);c[2]=t;c[5]=sha
    g=collections.defaultdict(lambda:[0,0,0,0,0]);g[('province','BC','')]
    for o in rows:
        cause=str(o.get('cause') or 'Unknown').strip();n=int(o.get('numCustomersOut') or 0)
        if n<=0 or o.get('showDateOn') is True or cause.lower().startswith('planned work') or cause.lower()=='planned outage':continue
        reg=str(o.get('regionName') or 'Unknown');mun=str(o.get('municipality') or 'Unknown');off=o.get('dateOff');age=(t-off/1000)/3600 if isinstance(off,(int,float)) and 0<off<=t*1000 else -1
        for k in [('province','BC',''),('region',reg,''),('community',reg,mun)]:
            v=g[k];v[0]+=n;v[1]+=1
            for j,h in enumerate((24,48,72),2):
                if age>=h:v[j]+=n
        key=o.get('id')
        if key is None:continue
        key=str(key)
        if key not in E:
            lat=o.get('latitude');lon=o.get('longitude'); E[key]=[reg,mun,round(lat,2) if isinstance(lat,(int,float)) else '',round(lon,2) if isinstance(lon,(int,float)) else '',t,t,off if age>=0 else '',n,cause,sha,sha,1]
        else:
            e=E[key];e[5]=t;e[7]=max(e[7],n);e[8]=cause;e[10]=sha;e[11]+=1
            if not e[6] and age>=0:e[6]=off
    for k,v in g.items():
        a=D.setdefault((d,*k),[0,0,0,0,0,0,0]);a[0]=max(a[0],v[0]);a[1]=max(a[1],v[1]);a[2]+=v[0];a[3]+=int(v[0]>0)
        for j in range(2,5):a[j+2]=max(a[j+2],v[j])
    if (i+1)%10000==0: print(f'{i+1}/{len(log)} snapshots; {len(E)} ids',flush=True)
proc.stdin.close();proc.wait()
writer('outage_daily.csv.gz',['date_pst','level','region','community','peak_observed_customers','peak_observed_incidents','sum_observed_customers','snapshots_with_active_outages','peak_customers_24h','peak_customers_48h','peak_customers_72h','valid_day_snapshots'],[(*k,*v,coverage[k[0]][0]) for k,v in sorted(D.items())])
writer('outage_events.csv.gz',['public_outage_id','region','community','latitude_rounded','longitude_rounded','first_observed_utc','last_observed_utc','reported_start_epoch_ms','max_observed_customers','last_active_cause','first_snapshot_sha','last_snapshot_sha','observations'],[(k,*v[:4],iso(v[4]),iso(v[5]),*v[6:]) for k,v in E.items()])
writer('outage_coverage.csv.gz',['date_pst','valid_snapshots','first_observed_utc','last_observed_utc','max_within_day_gap_seconds','first_sha','last_sha'],[(k,v[0],iso(v[1]),iso(v[2]),v[3],v[4],v[5]) for k,v in sorted(coverage.items())])
(out/'outage_manifest.json').write_text(json.dumps({'source':'https://github.com/outages/bchydro-outages','head':log[-1].split()[0],'snapshot_commits':len(log),'valid_snapshots':sum(v[0] for v in coverage.values()),'bad_snapshot_count':len(bad),'bad_snapshots':bad[:50],'dates':len(coverage),'first_day':min(coverage),'last_day':max(coverage),'observed_ids':len(E),'daily_rows':len(D),'day_timezone':'fixed PST UTC-08:00','method':'Observed active public outage-map records, excludes explicit planned and restored, retains unknown causes. Peaks are sampled, not cumulative; IDs may change; absence of group on covered day = no observed active outages, not proof of uninterrupted service.'},indent=2))
print((out/'outage_manifest.json').read_text(),flush=True)
