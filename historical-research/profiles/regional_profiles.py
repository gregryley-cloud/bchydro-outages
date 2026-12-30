"""Exploratory regional outage-weather profiles, standard library only.
Station/year/month stratified rate ratios compare observed onset IDs per station-day.
No weather threshold is validated for operational use."""
import csv,gzip,collections,datetime,statistics,math,json,pathlib,sys
ROOT=pathlib.Path(sys.argv[1]); OUT=pathlib.Path(sys.argv[2]);OUT.mkdir(parents=True,exist_ok=True)
def rows(name):
    with gzip.open(ROOT/(name+'.csv.gz'),'rt',newline='',encoding='utf8') as f:yield from csv.DictReader(f)
def num(s):
    try:return float(s)
    except (TypeError,ValueError):return None
def quant(a,q): return sorted(a)[min(len(a)-1,math.ceil(q*len(a))-1)]
coverage={r['date_pst']:int(r['valid_snapshots']) for r in rows('outage_coverage')}
days=sorted(coverage);dates=[datetime.date.fromisoformat(d) for d in days];dateidx={d:i for i,d in enumerate(days)}
season=lambda m: 'Winter' if m in (12,1,2) else 'Spring' if m in (3,4,5) else 'Summer' if m in (6,7,8) else 'Fall'
seasons=['Winter','Spring','Summer','Fall']
regional=collections.defaultdict(dict); communities=collections.defaultdict(lambda:collections.defaultdict(dict))
for r in rows('outage_daily'):
    if r['level']=='region':regional[r['region']][r['date_pst']]=[int(r[k]) for k in ['peak_observed_customers','peak_customers_24h','peak_customers_48h','peak_customers_72h']]
    elif r['level']=='community':communities[r['region']][r['community']][r['date_pst']]=int(r['peak_observed_customers'])
events=collections.defaultdict(collections.Counter);event_count=collections.Counter();comm_events=collections.defaultdict(collections.Counter)
for r in rows('outage_events'):
    reg=r['region'];event_count[reg]+=1;events[reg][r['last_active_cause']]+=1;comm_events[reg][r['community']]+=1
pair_counts=collections.Counter();near=collections.defaultdict(collections.Counter);near75=collections.defaultdict(collections.Counter);link_counts=collections.Counter()
for r in rows('outage_weather_link'):
    reg=r['region']; d=r['day_pst']; sid=r['station_id']; dist=float(r['distance_km'])
    if d not in dateidx or r['onset_basis']!='reported_start':continue
    if dist<=75:near75[reg,sid][dateidx[d]]+=1
    if dist<=30:
        near[reg,sid][dateidx[d]]+=1;pair_counts[reg,sid]+=1
        if r['same_day_weather_available']=='1':link_counts[reg]+=1
# Fixed station/region catchments with >=20 observed IDs within 30 km over entire window.
pairs=[(r,s) for (r,s),n in pair_counts.items() if n>=20]
metrics=['SPEED_MAX_GUST','TOTAL_PRECIPITATION','TOTAL_RAIN','TOTAL_SNOW','MIN_TEMPERATURE','MAX_TEMPERATURE']
needed={s for r,s in pairs}; weather={s:{} for s in needed}
for r in rows('weather_daily'):
    sid=r['station_id'];d=r['date_local_standard']
    if sid not in needed or d not in dateidx:continue
    vals=[num(r[m]) if r[m+'_FLAG'] in ('','T') else None for m in metrics]
    weather[sid][dateidx[d]]=vals
# Features share a station-day, but outcomes are restricted to each pair's regional IDs.
names=['gust40','gust60','gust80','prior_gust60','precip25','rain15','prior_precip25','prior3_precip30','prior7_precip60','snow5','cold5','freeze_thaw','wind_after_wet']
descriptions=['Same-day gust >=40 km/h','Same-day gust >=60 km/h','Same-day gust >=80 km/h','Previous-day gust >=60 km/h','Same-day precipitation >=25 mm','Same-day rain >=15 mm','Previous-day precipitation >=25 mm','Prior 3 days total precipitation >=30 mm','Prior 7 days total precipitation >=60 mm','Same-day snowfall >=5 cm','Same-day minimum temperature <=-5 C','Same-day min <=0 C and max >0 C','Among gust >=60 days: prior 3-day precip >=30 mm']
def ge(x,y):return None if x is None else int(x>=y)
def le(x,y):return None if x is None else int(x<=y)
def sum_prior(w,i,k):
    a=[]
    for j in range(i-k,i):
        if j<0 or j not in w or w[j][1] is None or (dates[j+1]-dates[j]).days!=1:return None
        a.append(w[j][1])
    return sum(a)
def classify(w,i):
    v=w.get(i,[None]*6);g,p,r,s,lo,hi=v
    pg,pp,*_=w.get(i-1,[None]*6) if i>0 and (dates[i]-dates[i-1]).days==1 else [None]*6
    p3=sum_prior(w,i,3);p7=sum_prior(w,i,7)
    return [ge(g,40),ge(g,60),ge(g,80),ge(pg,60),ge(p,25),ge(r,15),ge(pp,25),ge(p3,30),ge(p7,60),ge(s,5),le(lo,-5),None if lo is None or hi is None else int(lo<=0<hi),ge(p3,30) if g is not None and g>=60 else None]
features={s:{i:classify(w,i) for i in range(len(days))} for s,w in weather.items()}
# Calculate multiple coverage thresholds and distance sensitivity. For each station/year/month and condition:
# denominator exposed/non-exposed station-days; numerator outage IDs. Retain only strata with both day types.
settings=[('main',24,near),('coverage12',12,near),('coverage36',36,near),('distance75',24,near75)]
def calculate(reg,settings_name,min_cov,counts):
    all_results=[]
    strata=[collections.defaultdict(lambda:[0,0,0,0]) for _ in names]
    for rr,sid in pairs:
        if rr!=reg:continue
        seen=counts[rr,sid]
        for i,d in enumerate(days):
            if coverage[d]<min_cov:continue
            n=seen[i];key=(sid,d[:7]);vals=features[sid][i]
            for j,v in enumerate(vals):
                if v is not None:
                    a=strata[j][key];a[v]+=1;a[2+v]+=n
    for name,desc,groups in zip(names,descriptions,strata):
        weighted=collections.defaultdict(lambda:[0.,0.,0,0,0,0,0]); stations=set()
        for (sid,month),a in groups.items():
            un,ex,cu,ce=a
            if not ex or not un:continue
            year=month[:4];b=weighted[year];b[0]+=ce*un/(ex+un);b[1]+=cu*ex/(ex+un);b[2]+=ex;b[3]+=un;b[4]+=ce;b[5]+=cu;b[6]+=1;stations.add(sid)
        a=[sum(v[j] for v in weighted.values()) for j in range(7)]
        rr=a[0]/a[1] if a[1] else None
        years=[(a[0]-v[0])/(a[1]-v[1]) for y,v in weighted.items() if a[1]-v[1]>0]
        all_results.append(dict(region=reg,condition=name,description=desc,setting=settings_name,rate_ratio=rr,exposed_station_days=a[2],reference_station_days=a[3],exposed_outage_ids=a[4],reference_outage_ids=a[5],matched_strata=a[6],stations=len(stations),years=len(weighted),omit_year_min=min(years) if years else None,omit_year_max=max(years) if years else None))
    return all_results
profiles={};results=[]
for reg,rd in sorted(regional.items()):
    # all calendar days with >=24 snapshots, including local rows absent (observed zero).
    elig=[d for d in days if coverage[d]>=24]; vals=[rd.get(d,[0]*4) for d in elig]
    peakday=max(rd,key=lambda d:rd[d][0]);sp={}
    for se in seasons:
        ds=[d for d in elig if season(int(d[5:7]))==se]; vs=[rd.get(d,[0]*4) for d in ds]
        sp[se]={'days':len(ds),'days_1000':sum(v[0]>=1000 for v in vs),'days_1000_pct':round(100*sum(v[0]>=1000 for v in vs)/len(ds),1),'days_100_24h':sum(v[1]>=100 for v in vs)}
    prof={'events':event_count[reg],'peak_day':peakday,'peak_customers':rd[peakday][0],'p95_daily_peak':quant([v[0] for v in vals],.95),'eligible_days':len(elig),'days_1000':sum(v[0]>=1000 for v in vals),'days_1000_pct':round(100*sum(v[0]>=1000 for v in vals)/len(vals),1),'days_100_24h':sum(v[1]>=100 for v in vals),'days_100_72h':sum(v[3]>=100 for v in vals),'max_24h':max(v[1] for v in rd.values()),'max_72h':max(v[3] for v in rd.values()),'seasons':sp,'cause_counts':events[reg].most_common(12),'community_counts':comm_events[reg].most_common(8),'near_30_weather_matches':link_counts[reg],'catchment_stations':sum(r==reg for r,s in pairs),'catchment_outages_30':sum(pair_counts[r,s] for r,s in pairs if r==reg)}
    profiles[reg]=prof
    for setting,min_cov,counts in settings:results.extend(calculate(reg,setting,min_cov,counts))
    print('done',reg,flush=True)
(OUT/'regional_profiles.json').write_text(json.dumps({'source':'2020–2026 public outage archive and ECCC daily station observations','sampling':'>=24 valid archive changes/day in main analysis, fixed 30km assignment, >=20 IDs per region/station catchment','profiles':profiles,'weather_associations':results},indent=2))
with open(OUT/'weather_associations.csv','w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=results[0].keys());w.writeheader();w.writerows(results)
with open(OUT/'regional_seasonal_profiles.csv','w',newline='') as f:
    w=csv.writer(f);w.writerow(['region','season','eligible_days','days_peak_1000_plus','pct_days_peak_1000_plus','days_100_or_more_customers_in_24h_plus_outages'])
    for r,p in profiles.items():
        for se,a in p['seasons'].items():w.writerow([r,se,a['days'],a['days_1000'],a['days_1000_pct'],a['days_100_24h']])
