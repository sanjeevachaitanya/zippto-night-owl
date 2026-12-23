"""Zippto Night Owl, cleaning, the 12 business questions, unit economics and the
free-delivery experiment readout.

Usage (pass the folder that holds the dataset CSVs):
    python analysis.py --data "C:\\path\\to\\1797833337810-zippto_night_owl_v1.1" --out out

Writes out\\results.txt and the aggregates used by dashboard.py.
"""
import argparse
import json
import math
import os

import numpy as np
import pandas as pd

LAUNCH = pd.Timestamp("2026-09-28")       # 00:00 IST, night delivery launch
DATA_START = pd.Timestamp("2026-08-03")   # first day of the 16-week extract
NIGHT_HOURS = [0, 1, 2, 3]                # 00:00-03:59 IST; the window ends at 04:00
CITY_SPELLINGS = {
    "Bengaluru": "Bengaluru", "bengaluru": "Bengaluru", "Bangalore": "Bengaluru", "BLR": "Bengaluru",
    "Mumbai": "Mumbai", "mumbai": "Mumbai", "Bombay": "Mumbai",
    "Gurugram": "Gurugram", "gurugram": "Gurugram", "Gurgaon": "Gurugram",
    "Hyderabad": "Hyderabad", "hyderabad": "Hyderabad", "Hyd": "Hyderabad",
}
lines = []


def out(*parts):
    text = " ".join(str(p) for p in parts)
    print(text)
    lines.append(text)


def two_sided_p(z):
    return math.erfc(abs(z) / math.sqrt(2))


def mean_test(free, control):
    """Difference in means (free minus control), 95% CI and two-sided p (normal approx.)."""
    f = np.asarray(free, dtype=float)
    c = np.asarray(control, dtype=float)
    diff = f.mean() - c.mean()
    se = math.sqrt(f.var(ddof=1) / len(f) + c.var(ddof=1) / len(c))
    return {"free": f.mean(), "control": c.mean(), "diff": diff,
            "lo": diff - 1.96 * se, "hi": diff + 1.96 * se, "p": two_sided_p(diff / se)}


def lift_ci(free, control):
    """Relative lift (free / control - 1) with a delta-method 95% CI."""
    f = np.asarray(free, dtype=float)
    c = np.asarray(control, dtype=float)
    rf, rc = f.mean(), c.mean()
    ratio = rf / rc
    rel_se_f = f.std(ddof=1) / math.sqrt(len(f)) / rf
    rel_se_c = c.std(ddof=1) / math.sqrt(len(c)) / rc
    se_ratio = ratio * math.sqrt(rel_se_f ** 2 + rel_se_c ** 2)
    return ratio - 1, ratio - 1.96 * se_ratio - 1, ratio + 1.96 * se_ratio - 1


def prop_test(x1, n1, x2, n2):
    """Two-proportion z-test: p1 - p2, 95% CI and two-sided p."""
    p1, p2 = x1 / n1, x2 / n2
    pooled = (x1 + x2) / (n1 + n2)
    se_pool = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    se_ci = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    diff = p1 - p2
    return p1, p2, diff, diff - 1.96 * se_ci, diff + 1.96 * se_ci, two_sided_p(diff / se_pool)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=".")
    ap.add_argument("--out", default="out")
    args = ap.parse_args()
    path = lambda f: os.path.join(args.data, f)
    os.makedirs(args.out, exist_ok=True)

    # ---------- load ----------
    raw = pd.read_csv(path("orders.csv"), dtype={"order_id": str, "customer_id": str,
                                                 "store_id": str, "rider_id": str})
    stores = pd.read_csv(path("stores.csv"), dtype={"store_id": str})
    exp = pd.read_csv(path("experiment_assignment.csv"), dtype={"customer_id": str})
    customers = pd.read_csv(path("customers.csv"), dtype={"customer_id": str})
    rider_cost = pd.read_csv(path("cost_rider_by_hour.csv")).set_index("hour")["rider_cost_per_order"]
    with open(path("cost_sheet.json"), encoding="utf-8") as fh:
        cost = json.load(fh)
    GROSS = cost["gross_margin_on_goods"]
    PACK = cost["packaging_cost_per_order"]
    NSC = cost["night_store_cost_per_store_per_night_inr"]

    # ---------- M1: raw checks ----------
    n_raw = len(raw)
    out("== M1 raw checks")
    out("raw rows:", n_raw, "| status:", raw.status.value_counts().to_dict())
    out("exact duplicate rows:", int(raw.duplicated().sum()),
        "| duplicate order_id rows (extra copies):", int(raw.duplicated("order_id").sum()))
    pairs = raw[raw.duplicated("order_id", keep=False)].groupby("order_id")
    out("duplicate groups differing in raw fields:",
        {"gmv": int((pairs.gmv.nunique() > 1).sum()), "status": int((pairs.status.nunique() > 1).sum()),
         "created_at text": int((pairs.created_at.nunique() > 1).sum()),
         "city text": int((pairs.city.nunique() > 1).sum())})

    utc = raw.created_at.str.endswith("Z")
    ist = pd.Series(pd.NaT, index=raw.index, dtype="datetime64[ns]")
    ist[utc] = pd.to_datetime(raw.loc[utc, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    ist[~utc] = pd.to_datetime(raw.loc[~utc, "created_at"])
    raw["created_ist"] = ist
    out("Q11 raw rows with UTC ('Z') timestamps:", int(utc.sum()),
        "| unparsed timestamps:", int(ist.isna().sum()))
    pair_ist = raw[raw.duplicated("order_id", keep=False)].groupby("order_id").created_ist.nunique()
    out("duplicate groups whose timestamp still differs after UTC->IST:",
        int((pair_ist > 1).sum()), "of", len(pair_ist))

    raw["city_clean"] = raw.city.str.strip().map(CITY_SPELLINGS)
    store_city = dict(zip(stores.store_id, stores.city.map(CITY_SPELLINGS)))
    out("city spellings in raw:", raw.city.nunique(),
        "| unmapped:", int(raw.city_clean.isna().sum()),
        "| store-city mismatches:", int((raw.store_id.map(store_city) != raw.city_clean).sum()))

    raw["_rank"] = (raw.source_system != "app").astype(int)
    dedup = raw.sort_values("_rank", kind="stable").drop_duplicates("order_id", keep="first")
    is_test = dedup.is_test.astype(str).str.lower().eq("true")
    clean = dedup[(~is_test) & dedup.status.isin(["DELIVERED", "REFUNDED"])].copy()
    out("FUNNEL raw", n_raw, "-> after dedupe", len(dedup), "-> after test removal",
        int((~is_test).sum()), "-> cleaned delivered+refund rows", len(clean))
    out("duplicates removed (Q10):", n_raw - len(dedup), "| test orders removed:", int(is_test.sum()),
        "| cancelled rows dropped:", int((dedup.status == "CANCELLED").sum()))

    # ---------- refunds and features ----------
    delivered = clean[clean.status == "DELIVERED"].copy()
    refunds = clean[clean.status == "REFUNDED"].copy()
    refunds["base_id"] = refunds.order_id.str.replace(r"-R$", "", regex=True)
    out("unmatched refunds:", int((~refunds.base_id.isin(delivered.order_id)).sum()))
    refund_by_order = refunds.assign(amt=refunds.gmv.abs()).groupby("base_id").amt.sum()

    d = delivered
    d["refund_gmv"] = d.order_id.map(refund_by_order).fillna(0.0)
    d["city"] = d.city_clean
    d["hour"] = d.created_ist.dt.hour
    d["night"] = d.hour.isin(NIGHT_HOURS)
    d["band"] = np.where(d.night, "night", "day")
    d["since_launch"] = d.created_ist >= LAUNCH
    d["week16"] = (d.created_ist.dt.normalize() - DATA_START).dt.days // 7 + 1
    d["launch_week"] = (d.created_ist.dt.normalize() - LAUNCH).dt.days // 7 + 1
    d["net_rev"] = GROSS * (d.gmv - d.discount) + d.delivery_fee
    d["rider"] = d.hour.map(rider_cost)
    d["cm"] = d.net_rev - d.rider - PACK
    d["ontime"] = (d.delivered_minutes <= d.promised_minutes).astype(float).where(d.delivered_minutes.notna())
    groups = exp.drop_duplicates("customer_id").set_index("customer_id").experiment_group
    d["experiment_group"] = d.customer_id.map(groups).fillna("unassigned")

    # night store cost: night-enabled stores x nights since launch x cost, spread over night orders in that city
    nights = int((raw.created_ist.max().normalize() - LAUNCH).days) + 1
    ns = stores[stores.night_enabled.astype(str).str.lower().eq("true")].assign(
        city=lambda x: x.city.map(CITY_SPELLINGS))
    store_cost_city = ns.groupby("city").size() * nights * NSC
    n_night_city = d[d.since_launch & d.night].groupby("city").size()
    cost_per_night_order = store_cost_city.reindex(n_night_city.index) / n_night_city
    d["store_alloc"] = np.where(d.since_launch & d.night, d.city.map(cost_per_night_order), 0.0)
    d["cm_full"] = d.cm - d.store_alloc
    out("nights since launch:", nights, "| night store cost total (INR):", float(store_cost_city.sum()))

    s = d[d.since_launch].copy()

    # ---------- Q1-Q11 ----------
    out("\n== Q1 delivered orders after cleaning (all 16 weeks):", f"{len(d):,}")

    q2 = s.groupby("city").agg(gross_gmv=("gmv", "sum"), refunds=("refund_gmv", "sum"))
    q2["net_gmv"] = q2.gross_gmv - q2.refunds
    out("\n== Q2 net GMV since launch by city (ranked)\n" + q2.sort_values("net_gmv", ascending=False).round(0).to_string())

    out(f"\n== Q3 night share of delivered orders since launch: {s.night.mean() * 100:.2f}% "
        f"({int(s.night.sum()):,} of {len(s):,})")

    out("\n== Q4 AOV (GMV) since launch\n" + s.groupby("band").gmv.mean().round(2).to_string())

    ot = s.dropna(subset=["ontime"]).groupby("band").ontime.agg(["mean", "size"])
    ot["mean"] *= 100
    out("\n== Q5 on-time % since launch (rows with delivered_minutes)\n" + ot.round(2).to_string())

    cm_band_city = s.groupby(["band", "city"]).agg(orders=("order_id", "size"), cm_sum=("cm_full", "sum"))
    cm_band_city["cm_per_order"] = cm_band_city.cm_sum / cm_band_city.orders
    by_band = s.groupby("band").agg(orders=("order_id", "size"), cm_sum=("cm_full", "sum"))
    by_band["cm_per_order"] = by_band.cm_sum / by_band.orders
    out("\n== Q6 contribution margin per order since launch (INR)\n" + by_band.round(2).to_string())
    out("\n== M2 margin by band and city (night includes allocated store cost)\n"
        + cm_band_city.round(2).to_string())
    hourly = s.groupby("hour").agg(orders=("order_id", "size"), cm_per_order=("cm_full", "mean"))
    out("\n== M2 margin by hour (INR per order)\n" + hourly.round(2).to_string())

    night_city = cm_band_city.loc["night"]
    out("\n== Q7 most negative night CM city:", night_city.cm_per_order.idxmin(),
        round(night_city.cm_per_order.min(), 2))

    night_cust = s[s.night].groupby("customer_id").size()
    all_cust = s.groupby("customer_id").size()
    out(f"\n== Q8 night customers: {len(night_cust):,} | placed 2+ night orders: "
        f"{(night_cust >= 2).mean() * 100:.2f}% | placed 2+ orders of any kind: "
        f"{(all_cust.loc[night_cust.index] >= 2).mean() * 100:.2f}%")

    rr = s.groupby("band")[["refund_gmv", "gmv"]].sum()
    rr["refund_rate_pct"] = rr.refund_gmv / rr.gmv * 100
    out("\n== Q9 refund rate since launch\n" + rr.round(2).to_string())

    # ---------- Q12 and M4 ----------
    users = exp.drop_duplicates("customer_id").set_index("customer_id")[["experiment_group"]]
    home_city = customers.drop_duplicates("customer_id").set_index("customer_id").city.map(CITY_SPELLINGS)
    u = users.copy()
    u["home_city"] = home_city.reindex(u.index).fillna("unknown")
    u["pre_orders"] = d[~d.since_launch].groupby("customer_id").size().reindex(u.index).fillna(0)
    u["night_orders"] = night_cust.reindex(u.index).fillna(0)
    u["orders"] = all_cust.reindex(u.index).fillna(0)
    u["converted"] = (u.orders > 0).astype(float)
    u["cm"] = s.groupby("customer_id").cm_full.sum().reindex(u.index).fillna(0)
    free = u[u.experiment_group == "free_delivery"]
    ctrl = u[u.experiment_group == "control"]

    out("\n== M4 randomisation check")
    out("assigned users:", len(u), "| free:", len(free), "| control:", len(ctrl))
    pre = mean_test(free.pre_orders, ctrl.pre_orders)
    out(f"pre-launch orders per user: free {pre['free']:.3f} vs control {pre['control']:.3f}, p={pre['p']:.3g}")
    out("home city share (%):\n" + pd.crosstab(u.home_city, u.experiment_group, normalize="columns").mul(100).round(1).to_string())

    out("\n== Q12 night orders per assigned user since launch")
    t = mean_test(free.night_orders, ctrl.night_orders)
    lift, llo, lhi = lift_ci(free.night_orders, ctrl.night_orders)
    out(f"free {t['free']:.4f} | control {t['control']:.4f} | diff {t['diff']:.4f} "
        f"95% CI [{t['lo']:.4f}, {t['hi']:.4f}] p={t['p']:.3g}")
    out(f"lift {lift * 100:.2f}% 95% CI [{llo * 100:.2f}%, {lhi * 100:.2f}%]")

    out("\n== M4 effects (free vs control)")
    p1, p2, dif, clo, chi, pc = prop_test(free.converted.sum(), len(free), ctrl.converted.sum(), len(ctrl))
    out(f"conversion (any order since launch): free {p1 * 100:.2f}% vs control {p2 * 100:.2f}% "
        f"diff {dif * 100:.2f}pp 95% CI [{clo * 100:.2f}, {chi * 100:.2f}] p={pc:.3g}")
    t = mean_test(free.orders, ctrl.orders)
    out(f"frequency (orders per user): free {t['free']:.3f} vs control {t['control']:.3f} "
        f"diff {t['diff']:.3f} 95% CI [{t['lo']:.3f}, {t['hi']:.3f}] p={t['p']:.3g}")
    f_o = s[s.experiment_group == "free_delivery"]
    c_o = s[s.experiment_group == "control"]
    t = mean_test(f_o.gmv, c_o.gmv)
    out(f"AOV per order (order-level test): free {t['free']:.2f} vs control {t['control']:.2f} "
        f"diff {t['diff']:.2f} 95% CI [{t['lo']:.2f}, {t['hi']:.2f}] p={t['p']:.3g}")
    t = mean_test(free.cm, ctrl.cm)
    out(f"contribution margin per assigned user (INR): free {t['free']:.2f} vs control {t['control']:.2f} "
        f"diff {t['diff']:.2f} 95% CI [{t['lo']:.2f}, {t['hi']:.2f}] p={t['p']:.3g}")
    t = mean_test(f_o.cm_full, c_o.cm_full)
    out(f"contribution margin per order (order-level test, INR): free {t['free']:.2f} vs control {t['control']:.2f} "
        f"diff {t['diff']:.2f} 95% CI [{t['lo']:.2f}, {t['hi']:.2f}] p={t['p']:.3g}")

    wk = s[s.night].groupby(["launch_week", "experiment_group"]).size().unstack(fill_value=0)
    wk = wk.reindex(columns=["control", "free_delivery"], fill_value=0)
    sizes = u.experiment_group.value_counts()
    per = wk / sizes[["control", "free_delivery"]]
    per["lift_pct"] = (per.free_delivery / per.control - 1) * 100
    out("\n== M4 novelty check: night orders per assigned user by launch week\n" + per.round(3).to_string())

    # ---------- bonus: do night users order more in the day? ----------
    cust_any_night = s.groupby("customer_id").night.any()
    day_orders = s[~s.night].groupby("customer_id").size().reindex(cust_any_night.index).fillna(0)
    t = mean_test(day_orders[cust_any_night], day_orders[~cust_any_night])
    out(f"\n== Bonus day orders per customer since launch: night-ordering {t['free']:.2f} vs "
        f"others {t['control']:.2f} (observational, not causal)")

    # ---------- dashboard aggregates ----------
    agg = d.groupby(["week16", "city", "band", "experiment_group", "since_launch"]).agg(
        orders=("order_id", "size"), gmv=("gmv", "sum"), refund_gmv=("refund_gmv", "sum"),
        net_rev=("net_rev", "sum"), cm=("cm_full", "sum"),
        ontime_hits=("ontime", "sum"), ontime_n=("ontime", "count")).reset_index()
    agg.to_csv(os.path.join(args.out, "fact_weekly.csv"), index=False)

    cust_out = users.copy()
    cust_out["city"] = home_city.reindex(cust_out.index).fillna("unknown")
    cust_out["night_orders"] = night_cust.reindex(cust_out.index).fillna(0)
    cust_out["day_orders"] = s[~s.night].groupby("customer_id").size().reindex(cust_out.index).fillna(0)
    cust_out.reset_index().to_csv(os.path.join(args.out, "customers_agg.csv"), index=False)

    with open(os.path.join(args.out, "results.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    out("\nWrote", os.path.join(args.out, "results.txt"), "and dashboard CSVs.")


if __name__ == "__main__":
    main()
