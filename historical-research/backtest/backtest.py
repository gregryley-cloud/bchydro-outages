"""Offline chronological backtest. No dashboard or live forecast dependency."""
import sys,pathlib,json,collections,math
import numpy as np
import pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score,roc_auc_score,brier_score_loss,precision_recall_curve,confusion_matrix
ROOT=pathlib.Path(sys.argv[1]);OUT=pathlib.Path(sys.argv[2]);OUT.mkdir(parents=True,exist_ok=True)
MIN_COVERAGE=int(sys.argv[3]) if len(sys.argv)>3 else 24
read=lambda n,**kw:pd.read_csv(ROOT/(n+'.csv.gz'),**kw)
cov=read('outage_coverage',usecols=['date_pst','valid_snapshots']).set_index('date_pst').sort_index()
dates=pd.date_range(cov.index.min(),cov.index.max(),freq='D');cov.index=pd.to_datetime(cov.index);cov=cov.reindex(dates)
d=read('outage_daily',usecols=['date_pst','level','region','peak_observed_customers']);d=d[d.level=='region'];d.date_pst=pd.to_datetime(d.date_pst)
regions=sorted(d.region.unique())
peaks=d.pivot(index='date_pst',columns='region',values='peak_observed_customers').reindex(dates).fillna(0)
# Use known historical station coordinates and training-period station/date availability only.
wcols=['SPEED_MAX_GUST','TOTAL_PRECIPITATION','TOTAL_RAIN','TOTAL_SNOW','MIN_TEMPERATURE','MAX_TEMPERATURE','SNOW_ON_GROUND']
w=read('weather_daily',usecols=['station_id','date_local_standard','latitude','longitude']+wcols+[c+'_FLAG' for c in wcols],dtype={'station_id':str})
w.date_local_standard=pd.to_datetime(w.date_local_standard)
for c in wcols:w[c]=pd.to_numeric(w[c],errors='coerce').where(w[c+'_FLAG'].fillna('').isin(['','T']))
w=w.drop(columns=[c+'_FLAG' for c in wcols])
trainw=w[w.date_local_standard<'2024-01-01']; good=trainw[w[wcols].notna().any(axis=1).loc[trainw.index]].groupby('station_id').size(); eligible_stations=good[good>=90].index
stationinfo=w[w.station_id.isin(eligible_stations)].drop_duplicates('station_id').set_index('station_id')[['latitude','longitude']]
e=read('outage_events',usecols=['region','latitude_rounded','longitude_rounded','first_observed_utc','reported_start_epoch_ms'])
e['first']=pd.to_datetime(e.first_observed_utc,utc=True);e=e[e['first']<'2024-01-01T08:00:00Z'];e=e[e.reported_start_epoch_ms.notna()]
# Only training-era events are used to define station catchments. Do not select stations using test outages.
coord=e[['latitude_rounded','longitude_rounded']].drop_duplicates().dropna().to_numpy(float)
slat=np.radians(stationinfo.latitude.to_numpy());slon=np.radians(stationinfo.longitude.to_numpy())
lookup={};ids=stationinfo.index.to_numpy()
for lati,loni in coord:
    a,b=np.radians([lati,loni]);h=np.sin((slat-a)/2)**2+np.cos(a)*np.cos(slat)*np.sin((slon-b)/2)**2;j=np.argmin(h);dist=6371*2*np.arcsin(np.sqrt(h[j]));lookup[(lati,loni)]=(ids[j],dist)
pairs=collections.Counter()
for r in e.itertuples():
    p=lookup.get((r.latitude_rounded,r.longitude_rounded))
    if p and p[1]<=30:pairs[r.region,p[0]]+=1
station_lists={r:sorted(s for (rr,s),n in pairs.items() if rr==r and n>=20) for r in regions}
assert all(station_lists.values())
# Calculate features separately by region, using only fixed training-era catchments.
wm=w.set_index(['date_local_standard','station_id']).sort_index()
def weather_feat(stations):
    out={}
    for c in wcols:
        p=wm[c].unstack('station_id').reindex(index=dates,columns=stations)
        # Regional median and 90th percentile; lower percentile for minimum temperature.
        out[c+'_median']=p.median(axis=1);out[c+'_extreme']=p.quantile(.1 if c=='MIN_TEMPERATURE' else .9,axis=1)
        # Coverage is retained so model does not treat missing values as zero.
        out[c+'_fraction']=p.notna().mean(axis=1)
        if c=='TOTAL_PRECIPITATION':
            for k in (3,7):
                a=p.rolling(k,min_periods=k).sum();out[f'precip{k}_median']=a.median(axis=1);out[f'precip{k}_p90']=a.quantile(.9,axis=1)
    return pd.DataFrame(out,index=dates)
def model(kind):
    if kind=='logistic':return make_pipeline(SimpleImputer(strategy='median',add_indicator=True,keep_empty_features=True),StandardScaler(),LogisticRegression(C=.2,max_iter=1500,random_state=42))
    return HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=7,learning_rate=.055,min_samples_leaf=25,l2_regularization=3,early_stopping=False,random_state=42)
def eval_metrics(y,p,t):
    pred=p>=t;tn,fp,fn,tp=confusion_matrix(y,pred,labels=[0,1]).ravel()
    return dict(n=int(len(y)),positives=int(y.sum()),alerts=int(pred.sum()),tp=int(tp),fp=int(fp),fn=int(fn),tn=int(tn),precision=float(tp/(tp+fp)) if tp+fp else 0.,recall=float(tp/(tp+fn)) if tp+fn else 0.,specificity=float(tn/(tn+fp)) if tn+fp else 0.,accuracy=float((tp+tn)/len(y)),f1=float(2*tp/(2*tp+fp+fn)) if 2*tp+fp+fn else 0.,ap=float(average_precision_score(y,p)),auc=float(roc_auc_score(y,p)) if len(np.unique(y))==2 else None,brier=float(brier_score_loss(y,p)),threshold=float(t))
def pick_threshold(y,p):
    pr,re,ts=precision_recall_curve(y,p);f=2*pr[:-1]*re[:-1]/np.maximum(pr[:-1]+re[:-1],1e-12)
    # Ties favor higher threshold (fewer false alarms).
    mx=np.max(f);return float(ts[np.flatnonzero(np.isclose(f,mx))[-1]])
def select_fit(X,y,tr,va,allow_tree=True):
    candidates=[]
    for kind in (['logistic','tree'] if allow_tree else ['logistic']):
        m=model(kind);m.fit(X.loc[tr],y.loc[tr]);p=m.predict_proba(X.loc[va])[:,1];ap=average_precision_score(y.loc[va],p);brier=brier_score_loss(y.loc[va],p);candidates.append((ap,-brier,kind,m,p))
    ap,nb,kind,m,p=max(candidates,key=lambda a:(a[0],a[1]))
    t=pick_threshold(y.loc[va].to_numpy(),p)
    budget_max=max(1,int(.15*len(p))); sp=np.sort(p)[::-1]; budget=float(np.nextafter(sp[budget_max],np.inf)) if budget_max<len(sp) else 0.0
    return m,kind,t,budget,eval_metrics(y.loc[va].to_numpy(),p,t),eval_metrics(y.loc[va].to_numpy(),p,budget)
results=[];preds=[];station_rows=[]
for region in regions:
    # Baseline uses season only; persistence uses prior regional sampled peaks.
    day=dates.dayofyear.to_numpy();calendar=pd.DataFrame({f'{f}{k}':fn(2*np.pi*k*day/365.25) for f,fn in [('sin',np.sin),('cos',np.cos)] for k in [1,2]},index=dates)
    z=peaks[region]; valid=cov.valid_snapshots>=MIN_COVERAGE
    # A lower-coverage previous day is an unknown input, not a zero.
    hz=z.where(valid)
    persist=pd.DataFrame({'prev_peak_log':np.log1p(hz.shift(1)),'prev2_peak_log':np.log1p(hz.shift(2)),'recent_3d_max_log':np.log1p(hz.shift(1).rolling(3,min_periods=2).max()),'recent_7d_mean_log':np.log1p(hz.shift(1).rolling(7,min_periods=4).mean())},index=dates)
    weather=weather_feat(station_lists[region])
    wx2=weather.shift(2);wx1=weather.shift(1)
    datasets={'seasonal':calendar,'persistence':pd.concat([calendar,persist],axis=1),'weather_2day':pd.concat([calendar,wx2],axis=1),'combined_2day':pd.concat([calendar,persist,wx2],axis=1),'combined_1day_proxy':pd.concat([calendar,persist,wx1],axis=1),'realized_weather_diagnostic':pd.concat([calendar,persist,weather],axis=1)}
    for s in station_lists[region]:station_rows.append({'region':region,'station_id':s,'training_outage_ids_within_30km':pairs[region,s]})
    # target daily sampled peak >=1000; escalation is a threshold crossing from known prior day below 1000.
    for task,threshold in [('significant_day',1000),('new_escalation',1000),('major_day',5000)]:
        y=(z>=threshold).astype(int)
        # Common eligible test dates for all models; first day of escalation needs known prior observation.
        mask=valid.copy()
        if task=='new_escalation':mask=mask & valid.shift(1,fill_value=False) & (z.shift(1)<threshold)
        tr=mask & (dates<'2024-01-01');va=mask & (dates>='2024-01-01') & (dates<'2025-01-01');te=mask & (dates>='2025-01-01')
        if y[tr].nunique()<2 or y[va].nunique()<2 or y[te].nunique()<2:
            print('Insufficient outcomes',region,task,flush=True);continue
        family_results=[]
        for family,X in datasets.items():
            m,kind,t,budget,v,vbudget=select_fit(X,y,tr,va,allow_tree=family!='seasonal')
            p=m.predict_proba(X.loc[te])[:,1]; metrics=eval_metrics(y[te].to_numpy(),p,t); mbudget=eval_metrics(y[te].to_numpy(),p,budget)
            row={'region':region,'task':task,'family':family,'model':kind,'train_n':int(tr.sum()),'train_positives':int(y[tr].sum()),**{'val_'+k:v0 for k,v0 in v.items()},**{'test_'+k:v0 for k,v0 in metrics.items()},**{'val_budget_'+k:v0 for k,v0 in vbudget.items()},**{'test_budget_'+k:v0 for k,v0 in mbudget.items()}}
            family_results.append(row)
            for dt,prob,actual in zip(dates[te],p,y[te]):
                preds.append({'region':region,'task':task,'family':family,'date':dt.date().isoformat(),'probability':float(prob),'threshold':t,'alert':int(prob>=t),'budget_threshold':budget,'budget_alert':int(prob>=budget),'actual':int(actual),'observed_peak_customers':int(z.loc[dt]),'valid_snapshots':int(cov.valid_snapshots.loc[dt])})
        # Select research candidate by validation average precision; excludes 1-day observation proxy.
        selected=max((r for r in family_results if r['family'] not in ('combined_1day_proxy','realized_weather_diagnostic')),key=lambda r:(r['val_ap'],-r['val_brier']))
        for r in family_results:r['selected_by_2024']=r is selected
        results.extend(family_results)
        print(region,task,'selected',selected['family'],'test positives',selected['test_positives'],'AP',round(selected['test_ap'],3),'recall',round(selected['test_recall'],3),'precision',round(selected['test_precision'],3),flush=True)
pd.DataFrame(results).to_csv(OUT/'backtest_metrics.csv',index=False)
pd.DataFrame(preds).to_csv(OUT/'heldout_predictions.csv.gz',index=False,compression='gzip')
pd.DataFrame(station_rows).to_csv(OUT/'training_station_catchments.csv',index=False)
(OUT/'backtest_summary.json').write_text(json.dumps({'periods':{'train':'2020-10-22 through 2023-12-31','tune':'2024','heldout':'2025-01-01 through 2026-12-29'},'target':'public sampled peak customers, not verified all-day maxima','minimum_valid_daily_archive_changes':MIN_COVERAGE,'station_catchments':station_lists,'models':results},indent=2,allow_nan=False))
