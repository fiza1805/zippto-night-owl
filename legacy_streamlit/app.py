import os
from pathlib import Path
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from scipy import stats

st.set_page_config(page_title="Zippto | Night Owl Intelligence", page_icon="🌙", layout="wide")

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
ORDERS_FILE = DATA_DIR / "orders.csv.gz"
ASSIGN_FILE = DATA_DIR / "experiment_assignment.csv"

st.markdown("""
<style>
.block-container {padding-top: 1.6rem; padding-bottom: 2rem; max-width: 1500px;}
[data-testid="stMetric"] {background: rgba(128,128,128,.08); padding: 14px 16px; border-radius: 12px; border: 1px solid rgba(128,128,128,.16);}
[data-testid="stSidebar"] {border-right: 1px solid rgba(128,128,128,.18);}
.small-muted {color: #8b949e; font-size: .88rem;}
</style>
""", unsafe_allow_html=True)

@st.cache_data(show_spinner="Loading Zippto order data…")
def load_data():
    orders = pd.read_csv(ORDERS_FILE, compression="gzip", low_memory=False)
    assignments = pd.read_csv(ASSIGN_FILE, low_memory=False)
    # Normalize data types from the exported workbook.
    for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes",
                "add_net_revenue", "rider_cost", "packaging_cost", "contribution_margin_before_store_cost",
                "store_cost_per_order", "final_contribution_margin", "order_hour_ist"]:
        if col in orders:
            orders[col] = pd.to_numeric(orders[col], errors="coerce")
    for col in ["is_test", "is_night_order", "is_delivered", "is_refund", "is_cancelled"]:
        if col in orders:
            orders[col] = orders[col].astype(str).str.strip().str.lower().map({"true": True, "false": False, "1": True, "0": False})
    for col in ["order_date_ist", "created_at_ist"]:
        if col in orders:
            orders[col] = pd.to_datetime(orders[col], errors="coerce")
    if "assigned_at" in assignments:
        assignments["assigned_at"] = pd.to_datetime(assignments["assigned_at"], errors="coerce")
    # Remove explicitly marked test records from business reporting.
    if "is_test" in orders:
        orders = orders[orders["is_test"] != True].copy()
    return orders, assignments


def money(x):
    return f"₹{x:,.0f}" if pd.notna(x) else "—"


def safe_mean(series):
    return float(series.mean()) if len(series.dropna()) else 0.0

if not ORDERS_FILE.exists() or not ASSIGN_FILE.exists():
    st.error("The app data files are missing. Keep the data folder alongside app.py.")
    st.stop()

orders, assignments = load_data()

st.sidebar.markdown("# 🌙 ZIPTTO")
st.sidebar.caption("NIGHT OWL INTELLIGENCE")
page = st.sidebar.radio("NAVIGATION", ["Executive Overview", "City Performance", "Night vs Day", "A/B Experiment", "What-if Simulator", "Business Insights"])
st.sidebar.divider()
st.sidebar.caption("DATASET")
st.sidebar.write(f"{len(orders):,} non-test orders")
st.sidebar.write(f"{orders['customer_id'].nunique():,} ordering customers")
st.sidebar.caption("Filters apply to operational dashboards. A/B results use all assigned customers.")

# Shared operational filters
min_date = orders["order_date_ist"].min().date() if orders["order_date_ist"].notna().any() else None
max_date = orders["order_date_ist"].max().date() if orders["order_date_ist"].notna().any() else None
with st.sidebar:
    st.markdown("### Dashboard filters")
    date_range = st.date_input("Order date range", value=(min_date, max_date) if min_date and max_date else None,
                               min_value=min_date, max_value=max_date)
    cities = sorted(orders["city"].dropna().astype(str).unique().tolist())
    selected_cities = st.multiselect("Cities", cities, default=cities)

filtered = orders.copy()
if isinstance(date_range, tuple) and len(date_range) == 2:
    start, end = date_range
    filtered = filtered[(filtered["order_date_ist"].dt.date >= start) & (filtered["order_date_ist"].dt.date <= end)]
if selected_cities:
    filtered = filtered[filtered["city"].astype(str).isin(selected_cities)]

# Metric helpers
order_count = len(filtered)
gmv_total = filtered["gmv"].sum()
net_revenue = filtered["add_net_revenue"].sum()
margin_total = filtered["final_contribution_margin"].sum()
margin_avg = safe_mean(filtered["final_contribution_margin"])
aov = safe_mean(filtered["gmv"])
night = filtered[filtered["is_night_order"] == True]
day = filtered[filtered["is_night_order"] == False]

st.markdown("<div class='small-muted'>FOOD DELIVERY • BUSINESS INTELLIGENCE</div>", unsafe_allow_html=True)
st.title("🌙 Zippto — Night Owl Intelligence")
st.caption("Turn order-level data into clear operating decisions.")

if page == "Executive Overview":
    st.subheader("Executive overview")
    st.caption("A live snapshot of the selected period and cities.")
    c1,c2,c3,c4,c5 = st.columns(5)
    c1.metric("Orders", f"{order_count:,}")
    c2.metric("GMV", money(gmv_total))
    c3.metric("Net revenue", money(net_revenue))
    c4.metric("Contribution margin", money(margin_total))
    c5.metric("Avg. margin / order", money(margin_avg))
    left,right = st.columns([1.35,1])
    with left:
        st.markdown("#### Daily order and margin trend")
        daily = filtered.dropna(subset=["order_date_ist"]).groupby(filtered["order_date_ist"].dt.date).agg(
            orders=("order_id","count"), margin=("final_contribution_margin","sum")).reset_index(names="date")
        if not daily.empty:
            fig=px.line(daily,x="date",y="orders",markers=True,labels={"date":"Date","orders":"Orders"})
            fig.update_layout(height=330,margin=dict(l=10,r=10,t=15,b=10))
            st.plotly_chart(fig,use_container_width=True)
        else: st.info("No dated orders in this selection.")
    with right:
        st.markdown("#### Order status mix")
        if "status" in filtered:
            status=filtered["status"].fillna("Unknown").value_counts().rename_axis("status").reset_index(name="orders")
            fig=px.pie(status,names="status",values="orders",hole=.58)
            fig.update_layout(height=330,margin=dict(l=5,r=5,t=15,b=5),legend_title_text="")
            st.plotly_chart(fig,use_container_width=True)
    st.markdown("#### City snapshot")
    city=filtered.groupby("city",dropna=False).agg(orders=("order_id","count"),gmv=("gmv","sum"),margin=("final_contribution_margin","sum")).reset_index()
    city["margin_per_order"]=city["margin"]/city["orders"].replace(0,np.nan)
    st.dataframe(city.sort_values("orders",ascending=False).style.format({"gmv":"₹{:,.0f}","margin":"₹{:,.0f}","margin_per_order":"₹{:,.2f}"}),use_container_width=True,hide_index=True)

elif page == "City Performance":
    st.subheader("City performance")
    city=filtered.groupby("city",dropna=False).agg(orders=("order_id","count"),customers=("customer_id","nunique"),gmv=("gmv","sum"),net_revenue=("add_net_revenue","sum"),margin=("final_contribution_margin","sum"),night_orders=("is_night_order","sum")).reset_index()
    city["margin_per_order"]=city["margin"]/city["orders"].replace(0,np.nan)
    a,b=st.columns(2)
    with a:
        fig=px.bar(city.sort_values("orders",ascending=False),x="city",y="orders",color="city",title="Orders by city")
        fig.update_layout(showlegend=False,height=360)
        st.plotly_chart(fig,use_container_width=True)
    with b:
        fig=px.bar(city.sort_values("margin",ascending=False),x="city",y="margin",color="city",title="Contribution margin by city")
        fig.update_layout(showlegend=False,height=360,yaxis_tickprefix="₹")
        st.plotly_chart(fig,use_container_width=True)
    st.dataframe(city.sort_values("margin",ascending=False).style.format({"gmv":"₹{:,.0f}","net_revenue":"₹{:,.0f}","margin":"₹{:,.0f}","margin_per_order":"₹{:,.2f}"}),use_container_width=True,hide_index=True)

elif page == "Night vs Day":
    st.subheader("Night vs day analysis")
    night_share=(len(night)/len(filtered)*100) if len(filtered) else 0
    a,b,c,d=st.columns(4)
    a.metric("Night orders",f"{len(night):,}",f"{night_share:.1f}% of selected orders")
    b.metric("Night GMV",money(night["gmv"].sum()))
    c.metric("Night contribution margin",money(night["final_contribution_margin"].sum()))
    d.metric("Night margin / order",money(safe_mean(night["final_contribution_margin"])))
    compare=pd.DataFrame({"Period":["Day","Night"],"Orders":[len(day),len(night)],"Avg GMV":[safe_mean(day["gmv"]),safe_mean(night["gmv"])],"Avg margin/order":[safe_mean(day["final_contribution_margin"]),safe_mean(night["final_contribution_margin"])],"Total margin":[day["final_contribution_margin"].sum(),night["final_contribution_margin"].sum()]})
    l,r=st.columns(2)
    with l:
        fig=px.bar(compare,x="Period",y="Orders",color="Period",title="Day vs night order volume")
        fig.update_layout(showlegend=False,height=330)
        st.plotly_chart(fig,use_container_width=True)
    with r:
        fig=px.bar(compare,x="Period",y="Avg margin/order",color="Period",title="Average contribution margin per order")
        fig.update_layout(showlegend=False,height=330,yaxis_tickprefix="₹")
        st.plotly_chart(fig,use_container_width=True)
    st.dataframe(compare.style.format({"Avg GMV":"₹{:,.2f}","Avg margin/order":"₹{:,.2f}","Total margin":"₹{:,.0f}"}),use_container_width=True,hide_index=True)
    st.markdown("#### Night-time performance by city")
    nc=night.groupby("city").agg(night_orders=("order_id","count"),gmv=("gmv","sum"),margin=("final_contribution_margin","sum")).reset_index().sort_values("night_orders",ascending=False)
    st.dataframe(nc.style.format({"gmv":"₹{:,.0f}","margin":"₹{:,.0f}"}),use_container_width=True,hide_index=True)

elif page == "A/B Experiment":
    st.subheader("Free-delivery experiment")
    st.caption("Intent-to-treat comparison: every assigned customer is included, including customers with zero orders.")
    customer_margin=orders.groupby("customer_id",as_index=False)["final_contribution_margin"].sum().rename(columns={"final_contribution_margin":"customer_margin"})
    exp=assignments[["customer_id","experiment_group"]].drop_duplicates("customer_id").merge(customer_margin,on="customer_id",how="left")
    exp["customer_margin"]=exp["customer_margin"].fillna(0)
    ctrl=exp.loc[exp.experiment_group=="control","customer_margin"].astype(float).to_numpy()
    treat=exp.loc[exp.experiment_group=="free_delivery","customer_margin"].astype(float).to_numpy()
    if len(ctrl)>1 and len(treat)>1:
        diff=float(treat.mean()-ctrl.mean())
        rel=diff/ctrl.mean()*100 if ctrl.mean() else np.nan
        tstat,pval=stats.ttest_ind(treat,ctrl,equal_var=False,nan_policy="omit")
        v1,v2=np.var(treat,ddof=1),np.var(ctrl,ddof=1); n1,n2=len(treat),len(ctrl)
        se=np.sqrt(v1/n1+v2/n2)
        df=(v1/n1+v2/n2)**2/((v1/n1)**2/(n1-1)+(v2/n2)**2/(n2-1))
        crit=stats.t.ppf(.975,df)
        lo,hi=diff-crit*se,diff+crit*se
        a,b,c,d=st.columns(4)
        a.metric("Control customers",f"{n2:,}")
        b.metric("Free-delivery customers",f"{n1:,}")
        c.metric("Control avg. margin",money(ctrl.mean()))
        d.metric("Free-delivery avg. margin",money(treat.mean()))
        st.markdown("### Experiment outcome")
        x,y,z=st.columns(3)
        x.metric("Difference / customer",money(diff),f"{rel:.2f}% vs control")
        y.metric("Welch p-value",f"{pval:.6f}")
        z.metric("95% confidence interval",f"{money(lo)} to {money(hi)}")
        if pval < .05:
            st.warning("The difference is statistically significant at the 5% level. Free delivery has lower average contribution margin if the estimated effect is negative." if diff<0 else "The difference is statistically significant at the 5% level. Free delivery has higher average contribution margin.")
        else:
            st.info("The observed difference is not statistically significant at the 5% level. Do not declare a winner based on this test.")
        summary=pd.DataFrame({"Group":["Control","Free delivery"],"Assigned customers":[n2,n1],"Total contribution margin":[ctrl.sum(),treat.sum()],"Average margin / customer":[ctrl.mean(),treat.mean()]})
        st.dataframe(summary.style.format({"Total contribution margin":"₹{:,.2f}","Average margin / customer":"₹{:,.2f}"}),use_container_width=True,hide_index=True)
        st.caption("Method: two-sided Welch two-sample t-test on customer-level contribution margin. Assignment is the analysis base; no-order customers receive ₹0.")
    else: st.error("The experiment assignment file does not contain both groups with enough customers.")

elif page == "What-if Simulator":
    st.subheader("Night operations what-if simulator")
    st.caption("A transparent scenario model using selected night orders. Estimates are directional, not a forecast.")
    base_n=len(night)
    if base_n==0:
        st.info("No night orders in the selected filters. Expand the date range or cities.")
    else:
        left,right=st.columns([1,1.25])
        with left:
            order_change=st.slider("Change in night order volume",-30,50,10,step=5,format="%d%%")
            fee_change=st.slider("Additional delivery fee per night order",0,40,0,step=5)
            cost_change=st.slider("Additional operating cost per night order",0,40,0,step=5)
        base_margin=float(night["final_contribution_margin"].mean())
        projected_orders=base_n*(1+order_change/100)
        projected_margin=projected_orders*(base_margin+fee_change-cost_change)
        baseline=night["final_contribution_margin"].sum()
        delta=projected_margin-baseline
        with right:
            st.metric("Current night contribution margin",money(baseline))
            st.metric("Scenario contribution margin",money(projected_margin),money(delta)+" vs current")
            st.metric("Projected night orders",f"{projected_orders:,.0f}")
        st.info("Assumption: average current night-order margin stays constant, then fee and cost changes are applied per projected order. This simplified model does not estimate customer demand elasticity.")

elif page == "Business Insights":
    st.subheader("Business insights")
    if len(filtered):
        city_perf=filtered.groupby("city").agg(orders=("order_id","count"),margin=("final_contribution_margin","sum"),avg_margin=("final_contribution_margin","mean")).sort_values("margin",ascending=False)
        top=city_perf.index[0]
        worst=city_perf.index[-1]
        night_share=(len(night)/len(filtered))*100
        st.markdown(f"**1. Strongest city by total contribution margin:** {top} ({money(city_perf.iloc[0]['margin'])}).")
        st.markdown(f"**2. Lowest city by total contribution margin:** {worst} ({money(city_perf.iloc[-1]['margin'])}). Review order volume and unit economics before changing investment.")
        st.markdown(f"**3. Night-time mix:** {night_share:.1f}% of selected orders are tagged as night orders.")
        if len(night) and len(day):
            gap=safe_mean(night["final_contribution_margin"])-safe_mean(day["final_contribution_margin"])
            st.markdown(f"**4. Night vs day unit margin:** Night orders average {money(abs(gap))} {'more' if gap>=0 else 'less'} contribution margin per order than day orders.")
        st.markdown("**5. Experiment learning:** The free-delivery test is evaluated separately using all assigned customers, not only customers who placed orders.")
        st.caption("These are descriptive signals from the selected data. They are not causal claims unless supported by a controlled experiment.")
    else: st.info("No orders match the current filters.")

st.divider()
st.caption("Zippto — Night Owl Intelligence • Built with Streamlit, Pandas, Plotly and SciPy")
