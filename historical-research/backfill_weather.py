"""Download daily climate data from ECCC GeoMet, preserving observation/quality flags."""
import csv,gzip,json,sys,urllib.request,urllib.parse,concurrent.futures,pathlib,time,math
root=pathlib.Path(sys.argv[1]); root.mkdir(exist_ok=True); parts=root/'weather_parts';parts.mkdir(exist_ok=True)
raw=json.loads((root/'stations_raw.json').read_text())['features']
fields=['MEAN_TEMPERATURE','MIN_TEMPERATURE','MAX_TEMPERATURE','TOTAL_PRECIPITATION','TOTAL_RAIN','TOTAL_SNOW','SNOW_ON_GROUND','SPEED_MAX_GUST','DIRECTION_MAX_GUST']
stations=[]
for r in raw:
 p=r['properties'];start=p.get('DLY_FIRST_DATE') or '9999';end=p.get('DLY_LAST_DATE') or ''
 if start[:10]>'2026-12-30' or end[:10]<'2020-10-22':continue
 lon,lat=r['geometry']['coordinates'];stations.append(dict(id=p['CLIMATE_IDENTIFIER'],name=p['STATION_NAME'],lat=lat,lon=lon,elevation=p.get('ELEVATION'),start=start[:10],end=end[:10],timezone=p.get('TIMEZONE'),hourly=p.get('HAS_HOURLY_DATA')))
# Spread the earliest downloads geographically, favor long-running stations with hourly capability.
def dist(a,b):return ((a['lat']-b['lat'])**2+((a['lon']-b['lon'])*0.62)**2)**0.5
remaining=stations[:]; chosen=[]
anchors=['VANCOUVER HARBOUR CS','CAMPBELL RIVER A','PRINCE GEORGE AIRPORT AUTO','SMITHERS AIRPORT AUTO','SANDSPIT AIRPORT AUTO','KAMLOOPS AUT','CRANBROOK AIRPORT AUTO','HOPE AIRPORT','VICTORIA HARBOUR','BELLA COOLA AIRPORT','PORT ALBERNI AIRPORT (AUT)','REVELSTOKE AIRPORT AUTO','FORT ST JAMES AUTO']
for a in anchors:
 s=next((s for s in remaining if s['name']==a),None)
 if s:chosen.append(s);remaining.remove(s)
while remaining:
 s=max(remaining,key=lambda x:min(2, min((dist(x,y) for y in chosen),default=2))*(1.3 if x['hourly']=='Y' else 1)*(1.4 if x['start']<='2020-10-22' and x['end']>='2025-12-31' else 1));chosen.append(s);remaining.remove(s)
(root/'weather_station_inventory.json').write_text(json.dumps(chosen,indent=2))
columns=['station_id','date_local_standard','latitude','longitude']+[f for k in fields for f in (k,k+'_FLAG')]
def run(s):
 path=parts/(s['id']+'.csv.gz'); temp=path.with_suffix('.tmp')
 if path.exists():return s['id'],'existing'
 params={'f':'json','limit':3000,'CLIMATE_IDENTIFIER':s['id'],'datetime':'2020-10-22T00:00:00Z/2026-12-30T23:59:59Z'}
 url='https://api.weather.gc.ca/collections/climate-daily/items?'+urllib.parse.urlencode(params)
 for attempt in range(2):
  try:
   with urllib.request.urlopen(url,timeout=60) as r:x=json.load(r)
   if x['numberMatched']!=x['numberReturned']:raise ValueError('truncated response')
   with gzip.open(temp,'wt',newline='',encoding='utf8') as f:
    w=csv.writer(f);w.writerow(columns)
    for row in x['features']:
     p=row['properties'];w.writerow([s['id'],p['LOCAL_DATE'][:10],s['lat'],s['lon']]+[p.get(k) for k in columns[4:]])
   temp.replace(path);return s['id'],x['numberReturned']
  except Exception as e:
   if attempt: return s['id'],str(e)
   time.sleep(2)
with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
 for future in concurrent.futures.as_completed([pool.submit(run,s) for s in chosen]):
  print(*future.result(),flush=True)
