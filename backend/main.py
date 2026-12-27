from pathlib import Path
import os
import pandas as pd
import numpy as np
from scipy import stats
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
app = FastAPI(title='Zippto Intelligence API', version='1.0.0', description='Business intelligence API for Zippto Night Owl')

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://zippto-night-9l6z37duc-fiza70321-6851.vercel.app",
        "https://zippto-night-owl.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_origin_regex=r"https://zippto-night-[a-z0-9]+-fiza70321-6851\.vercel\.app",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
def load():
    # Load only the columns the API uses, to stay within Render's 512 MB limit
    cols = ['order_id','customer_id','city','status','gmv','add_net_revenue','final_contribution_margin',
            'is_test','is_night_order','order_date_ist']
    orders = pd.read_csv(DATA/'orders.csv.gz', compression='gzip', usecols=cols)
    assign = pd.read_csv(DATA/'experiment_assignment.csv')
    for c in ['gmv','add_net_revenue','final_contribution_margin','delivery_fee','discount','rider_cost','packaging_cost','promised_minutes','delivered_minutes']:
        if c in orders: orders[c] = pd.to_numeric(orders[c], errors='coerce').fillna(0)
    for c in ['is_test','is_night_order','is_delivered','is_refund','is_cancelled']:
        if c in orders: orders[c] = orders[c].astype(str).str.lower().map({'true':True,'false':False,'1':True,'0':False}).fillna(False)
    orders['order_date_ist'] = pd.to_datetime(orders['order_date_ist'], errors='coerce')
    orders = orders[~orders['is_test']].copy()
    return orders, assign

ORDERS, ASSIGN = load()


def money(v): return round(float(v or 0), 2)
def records(df): return df.replace({np.nan: None}).to_dict(orient='records')
def filtered(start=None, end=None, cities=None):
    d=ORDERS
    if start: d=d[d.order_date_ist >= pd.Timestamp(start)]
    if end: d=d[d.order_date_ist < pd.Timestamp(end)+pd.Timedelta(days=1)]
    if cities: d=d[d.city.isin(cities)]
    return d

@app.get('/api/health')
def health(): return {'status':'ok','orders':len(ORDERS),'assigned_customers':len(ASSIGN),'cities':sorted(ORDERS.city.dropna().unique().tolist())}

@app.get('/api/overview')
def overview(start:str|None=None,end:str|None=None,cities:list[str]|None=None):
    d=filtered(start,end,cities); daily=d.dropna(subset=['order_date_ist']).groupby(d.order_date_ist.dt.strftime('%Y-%m-%d')).agg(orders=('order_id','count'),margin=('final_contribution_margin','sum'),gmv=('gmv','sum')).reset_index(names='date')
    city=d.groupby('city').agg(orders=('order_id','count'),gmv=('gmv','sum'),revenue=('add_net_revenue','sum'),margin=('final_contribution_margin','sum')).reset_index().sort_values('orders',ascending=False)
    status=d.status.fillna('Unknown').value_counts().rename_axis('status').reset_index(name='orders')
    return {'kpis':{'orders':len(d),'customers':int(d.customer_id.nunique()),'gmv':money(d.gmv.sum()),'net_revenue':money(d.add_net_revenue.sum()),'margin':money(d.final_contribution_margin.sum()),'margin_per_order':money(d.final_contribution_margin.mean()),'aov':money(d.gmv.mean())},'daily':records(daily),'cities':records(city),'status':records(status)}

@app.get('/api/cities')
def cities(start:str|None=None,end:str|None=None):
    d=filtered(start,end); g=d.groupby('city').agg(orders=('order_id','count'),customers=('customer_id','nunique'),gmv=('gmv','sum'),revenue=('add_net_revenue','sum'),margin=('final_contribution_margin','sum'),night_orders=('is_night_order','sum')).reset_index(); g['margin_per_order']=g.margin/g.orders.replace(0,np.nan)
    return {'rows':records(g.sort_values('margin',ascending=False))}

@app.get('/api/night-day')
def night_day(start:str|None=None,end:str|None=None):
    d=filtered(start,end); rows=[]
    for name,flag in [('Day',False),('Night',True)]:
        x=d[d.is_night_order==flag]; rows.append({'period':name,'orders':len(x),'gmv':money(x.gmv.sum()),'margin':money(x.final_contribution_margin.sum()),'avg_gmv':money(x.gmv.mean()),'avg_margin':money(x.final_contribution_margin.mean())})
    by=d[d.is_night_order].groupby('city').agg(orders=('order_id','count'),gmv=('gmv','sum'),margin=('final_contribution_margin','sum')).reset_index().sort_values('orders',ascending=False)
    return {'comparison':rows,'night_city':records(by)}

@app.get('/api/experiment')
def experiment():
    # Intent-to-treat: assignment table is denominator; no-order customers receive zero.
    margins=ORDERS.groupby('customer_id').final_contribution_margin.sum()
    a=ASSIGN.copy(); a['customer_margin']=a.customer_id.map(margins).fillna(0)
    c=a[a.experiment_group=='control'].customer_margin.to_numpy(); t=a[a.experiment_group=='free_delivery'].customer_margin.to_numpy()
    diff=float(t.mean()-c.mean()); p=float(stats.ttest_ind(t,c,equal_var=False).pvalue)
    v1,v0=np.var(t,ddof=1),np.var(c,ddof=1); n1,n0=len(t),len(c); se=np.sqrt(v1/n1+v0/n0); df=(v1/n1+v0/n0)**2/((v1/n1)**2/(n1-1)+(v0/n0)**2/(n0-1)); crit=stats.t.ppf(.975,df)
    groups=[]
    for name,x in [('control',c),('free_delivery',t)]: groups.append({'group':name,'customers':len(x),'total_margin':money(x.sum()),'avg_margin_per_customer':money(x.mean()),'zero_order_customers':int((x==0).sum())})
    return {'groups':groups,'difference_per_customer':money(diff),'relative_change_pct':round(diff/c.mean()*100,2) if c.mean() else 0,'p_value':p,'ci_low':money(diff-crit*se),'ci_high':money(diff+crit*se),'significant':p<.05,'winner':'free_delivery' if p<.05 and diff>0 else ('control' if p<.05 and diff<0 else 'inconclusive'),'method':'Two-sided Welch two-sample t-test; intent-to-treat; zero-order assigned customers included.'}

class Scenario(BaseModel):
    order_change_pct: float=10
    extra_fee_per_order: float=0
    extra_cost_per_order: float=0
@app.post('/api/simulator')
def simulator(s:Scenario):
    n=ORDERS[ORDERS.is_night_order]; base_n=len(n); base=float(n.final_contribution_margin.sum()); avg=float(n.final_contribution_margin.mean()) if base_n else 0
    projected_n=base_n*(1+s.order_change_pct/100); projected=projected_n*(avg+s.extra_fee_per_order-s.extra_cost_per_order)
    return {'base_orders':base_n,'projected_orders':round(projected_n),'base_margin':money(base),'projected_margin':money(projected),'delta':money(projected-base),'assumption':'Directional scenario: average current night-order margin remains constant; fee and cost changes apply to each projected order. No demand elasticity is modelled.'}

@app.get('/api/insights')
def insights():
    d=ORDERS; city=d.groupby('city').agg(orders=('order_id','count'),margin=('final_contribution_margin','sum'),avg_margin=('final_contribution_margin','mean')).sort_values('margin',ascending=False)
    night=d[d.is_night_order]; day=d[~d.is_night_order]; exp=experiment()
    return {'items':[{'title':'Top city by contribution margin','detail':f"{city.index[0]} leads with ₹{city.iloc[0].margin:,.0f} contribution margin."},{'title':'City needing attention','detail':f"{city.index[-1]} has the lowest total contribution margin. Check order volume and unit economics before reallocating spend."},{'title':'Night-time mix','detail':f"{len(night)/len(d)*100:.1f}% of non-test orders are tagged as night orders."},{'title':'Night vs day unit economics','detail':f"Night average margin is ₹{abs(night.final_contribution_margin.mean()-day.final_contribution_margin.mean()):,.2f} {'higher' if night.final_contribution_margin.mean()>=day.final_contribution_margin.mean() else 'lower'} per order than daytime."},{'title':'Free-delivery experiment','detail':f"Intent-to-treat result: {exp['winner']}. Difference ₹{exp['difference_per_customer']:,.2f} per assigned customer; p={exp['p_value']:.4g}."}], 'note':'Descriptive signals are not causal claims unless supported by a controlled experiment.'}

class Question(BaseModel): question: str
@app.post('/api/assistant')
def assistant(q:Question):
    text=q.question.lower(); ov=overview()['kpis']; exp=experiment(); ins=insights()['items']; city=ORDERS.groupby('city').final_contribution_margin.sum().sort_values(ascending=False)
    if any(k in text for k in ['experiment','free delivery','ab test','a/b']):
        answer=f"The free-delivery experiment is {exp['winner']}. Free delivery changed average contribution margin by ₹{exp['difference_per_customer']:,.2f} per assigned customer ({exp['relative_change_pct']:.2f}% vs control). Welch p-value: {exp['p_value']:.4g}; 95% CI: ₹{exp['ci_low']:,.2f} to ₹{exp['ci_high']:,.2f}. All assigned customers, including zero-order customers, are included."
    elif 'night' in text or 'day' in text:
        x=ORDERS[ORDERS.is_night_order]; y=ORDERS[~ORDERS.is_night_order]
        answer=f"Night orders: {len(x):,}, with ₹{x.final_contribution_margin.sum():,.0f} total contribution margin and ₹{x.final_contribution_margin.mean():,.2f} average margin/order. Day orders: {len(y):,}, with ₹{y.final_contribution_margin.mean():,.2f} average margin/order. These are descriptive comparisons."
    elif 'city' in text or 'best' in text or 'perform' in text:
        answer=f"By total contribution margin, {city.index[0]} ranks first at ₹{city.iloc[0]:,.0f}. {city.index[-1]} is lowest at ₹{city.iloc[-1]:,.0f}. Consider comparing margin per order as well as total margin before making investment decisions."
    elif any(k in text for k in ['revenue','gmv','orders','overall','business']):
        answer=f"Across {ov['orders']:,} non-test orders, GMV is ₹{ov['gmv']:,.0f}, net revenue is ₹{ov['net_revenue']:,.0f}, and contribution margin is ₹{ov['margin']:,.0f}. Average order value is ₹{ov['aov']:,.2f}."
    else:
        answer="I can answer questions about overall performance, GMV, revenue, contribution margin, city performance, night vs day operations, and the free-delivery experiment. Try asking: 'Which city performs best?', 'Is free delivery profitable?', or 'How do night orders compare with day orders?'"
    return {'answer':answer,'source':'Computed from the supplied Zippto dataset and experiment assignments.','ai_mode':'grounded_analytics_assistant'}
