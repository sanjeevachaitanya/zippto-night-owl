"""Zippto Night Owl dashboard (M5). Run after analysis.py:

    streamlit run dashboard.py
"""
from pathlib import Path

import pandas as pd
import streamlit as st

OUT = Path(__file__).parent / "out"
GROUPS = ["free_delivery", "control"]
BANDS = ["night", "day"]


@st.cache_data
def load():
    fact = pd.read_csv(OUT / "fact_weekly.csv")
    cust = pd.read_csv(OUT / "customers_agg.csv")
    return fact, cust


st.set_page_config(page_title="Zippto Night Owl", layout="wide")
st.title("Zippto Night Owl: night delivery pilot")

fact, cust = load()
cities = sorted(fact.city.unique())

with st.sidebar:
    st.header("Filters")
    period = st.radio("Period", ["Since launch (28 Sep)", "All 16 weeks"])
    sel_cities = st.multiselect("City", cities, default=cities)
    sel_bands = st.multiselect("Hour band", BANDS, default=BANDS)
    sel_groups = st.multiselect("Experiment group", GROUPS, default=GROUPS)
    sel_weeks = st.slider("Week (1 = 3 Aug)", 1, 16, (1, 16))
    drill = st.selectbox("Drill down by", ["city", "band", "week16", "experiment_group"])

f = fact[fact.city.isin(sel_cities) & fact.band.isin(sel_bands)
         & fact.experiment_group.isin(sel_groups) & fact.week16.between(*sel_weeks)]
if period.startswith("Since"):
    f = f[f.since_launch]

orders = f.orders.sum()
gmv = f.gmv.sum()
refunds = f.refund_gmv.sum()
cm = f.cm.sum()
ontime_n = f.ontime_n.sum()

c = cust[cust.city.isin(sel_cities) & cust.experiment_group.isin(sel_groups)]
cust_orders = c.night_orders * ("night" in sel_bands) + c.day_orders * ("day" in sel_bands)
active = cust_orders[cust_orders >= 1]
repeat_rate = (active >= 2).mean() * 100 if len(active) else 0.0

cols = st.columns(7)
cols[0].metric("Orders", f"{orders:,.0f}")
cols[1].metric("GMV (INR)", f"{gmv:,.0f}")
cols[2].metric("Net GMV (INR)", f"{gmv - refunds:,.0f}")
cols[3].metric("AOV (INR)", f"{gmv / orders:,.0f}" if orders else "-")
cols[4].metric("Margin / order (INR)", f"{cm / orders:,.2f}" if orders else "-")
cols[5].metric("On-time %", f"{f.ontime_hits.sum() / ontime_n * 100:.1f}" if ontime_n else "-")
cols[6].metric("Repeat rate %", f"{repeat_rate:.1f}")
st.caption("Repeat rate uses customers' since-launch orders (home city, experiment group and hour band filters). "
           "Refund rate, AOV, margin and on-time use order rows in the selected period.")

st.subheader(f"Drill-down by {drill}")
g = f.groupby(drill).agg(orders=("orders", "sum"), gmv=("gmv", "sum"), refund_gmv=("refund_gmv", "sum"),
                         cm=("cm", "sum"), ontime_hits=("ontime_hits", "sum"), ontime_n=("ontime_n", "sum"))
g["aov"] = g.gmv / g.orders
g["margin_per_order"] = g.cm / g.orders
g["ontime_pct"] = g.ontime_hits / g.ontime_n * 100
g["refund_pct"] = g.refund_gmv / g.gmv * 100
st.dataframe(g.round(2), use_container_width=True)
st.bar_chart(g[["orders"]])

st.subheader("Weekly orders by experiment group")
trend = f.groupby(["week16", "experiment_group"]).orders.sum().unstack(fill_value=0)
st.line_chart(trend)
