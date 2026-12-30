"""Create a reproducible, fixed-nearest-weather-station linkage and station-day baseline."""
import csv,gzip,json,sys,math,datetime,collections,pathlib
p=pathlib.Path(sys.argv[1]); stations=json.loads((p/'weather_station_inventory.json').read_text());cov={r['date_pst']:r for r in csv.DictReader(gzip.open(p/'outage_coverage.csv.gz','rt'))}; weather={}; valid={}; inventory=[]
metrics=['MEAN_TEMPERATURE','MIN_TEMPERATURE','MAX_TEMPERATURE','TOTAL_PRECIPITATION','TOTAL_RAIN','TOTAL_SNOW','SNOW_ON_GROUND','SPEED_MAX_GUST','DIRECTION_MAX_GUST']
for s in stations:
 file=p/'weather_parts'/(s['id']+'.csv.gz')
 if not file.exists(): continue
 rows=list(csv.DictReader(gzip.open(file,'rt'))); actual=sum(any(r[m]!='' for m in metrics) for r in rows); s=dict(s,rows=len(rows),measured_days=actual)
 inventory.append(s)
 if actual:
  weather[s['id']]={r['date_local_standard']:r for r in rows};valid[s['id']]=s
if not valid:raise RuntimeError('No weather station data')
# Fixed station assignment by nearest coordinates (no selection based on weather or outage outcome).
cache={}; counts=collections.Counter(); counts_customers=collections.Counter(); distances=[]; joined=0; both=0; gust=0; fallback=0; outside=0
PST=datetime.timezone(datetime.timedelta(hours=-8));UTC=datetime.timezone.utc

def nearby(lat,lon):
 key=(lat,lon)
 if key not in cache:
  a=math.radians(lat);b=math.radians(lon)
  def metric(s):
   return math.sin((math.radians(s['lat'])-a)/2)**2+math.cos(a)*math.cos(math.radians(s['lat']))*math.sin((math.radians(s['lon'])-b)/2)**2
  nearest=min(valid.values(),key=metric);dist=6371*2*math.asin(math.sqrt(metric(nearest)));cache[key]=(nearest['id'],round(dist,1))
 return cache[key]

with gzip.open(p/'outage_weather_link.csv.gz','wt',newline='') as f:
 w=csv.writer(f);w.writerow(['public_outage_id','region','community','day_pst','onset_basis','station_id','distance_km','within_75km','same_day_weather_available','previous_day_weather_available','same_day_gust_kmh','same_day_precip_mm','same_day_snow_cm','previous_day_gust_kmh','previous_day_precip_mm','previous_day_snow_cm'])
 for r in csv.DictReader(gzip.open(p/'outage_events.csv.gz','rt')):
  first=datetime.datetime.fromisoformat(r['first_observed_utc']);off=r['reported_start_epoch_ms']
  if off:
   t=datetime.datetime.fromtimestamp(float(off)/1000,UTC);basis='reported_start'
  else:t=first;basis='first_observed';fallback+=1
  d=t.astimezone(PST).date();day=d.isoformat();prev=(d-datetime.timedelta(days=1)).isoformat()
  if day not in cov:outside+=1
  sid,dist=nearby(float(r['latitude_rounded']),float(r['longitude_rounded']));distances.append(dist)
  today=weather[sid].get(day,{});prior=weather[sid].get(prev,{})
  has=lambda x:any(x.get(m,'')!='' for m in metrics)
  within=dist<=75;av=has(today);pv=has(prior)
  if within and av:joined+=1;gust+=bool(today.get('SPEED_MAX_GUST'))
  if within and av and pv:both+=1
  if within and day in cov and basis=='reported_start':counts[sid,day]+=1;counts_customers[sid,day]+=int(r['max_observed_customers'])
  w.writerow([r['public_outage_id'],r['region'],r['community'],day,basis,sid,dist,int(within),int(av),int(pv),*[x.get(m,'') for x in (today,prior) for m in ('SPEED_MAX_GUST','TOTAL_PRECIPITATION','TOTAL_SNOW')]])
with gzip.open(p/'weather_daily.csv.gz','wt',newline='') as f:
 w=None
 for s in inventory:
  file=p/'weather_parts'/(s['id']+'.csv.gz')
  with gzip.open(file,'rt') as src:
   reader=csv.reader(src);header=next(reader)
   if w is None:w=csv.writer(f);w.writerow(header)
   w.writerows(reader)
with gzip.open(p/'station_day_baseline.csv.gz','wt',newline='') as f:
 w=csv.writer(f);w.writerow(['station_id','date_pst_align_approx','provincial_valid_snapshots','reported_onset_outage_ids_within_75km','sum_of_max_observed_customers_per_id_not_unique',*metrics]);
 for sid,rows in weather.items():
  for d,c in cov.items():
   r=rows.get(d,{});w.writerow([sid,d,c['valid_snapshots'],counts[sid,d],counts_customers[sid,d],*[r.get(m,'') for m in metrics]])
(p/'weather_manifest.json').write_text(json.dumps({'source':'https://api.weather.gc.ca/collections/climate-daily','candidate_stations':len(stations),'downloaded_stations':len(inventory),'stations_with_measurements':len(valid),'weather_rows':sum(x['rows'] for x in inventory),'measured_station_days':sum(x['measured_days'] for x in inventory),'event_links_same_day_within_75km':joined,'event_links_both_days_within_75km':both,'event_links_same_day_gust_within_75km':gust,'event_onset_fallback':fallback,'event_onset_outside_outage_coverage':outside,'event_links_total':len(distances),'distance_median_km':sorted(distances)[len(distances)//2],'distance_over_75km':sum(x>75 for x in distances),'stations':inventory},indent=2))
print(json.dumps({k:v for k,v in json.loads((p/'weather_manifest.json').read_text()).items() if k!='stations'},indent=2))
