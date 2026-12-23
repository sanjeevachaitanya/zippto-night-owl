# Zippto Night Owl: did midnight-to-4 AM delivery pay?

Answer: **no, not at current costs.** Night orders lose about ₹23 each after all costs. Free delivery lifts night orders by about 15%, but the lift fades to zero by week 8.

- Report (PDF or public Google Doc): add link here
- Live dashboard (Streamlit, no login): add link here
- CFO memo: [CFO_memo.md](CFO_memo.md)
- Data quality log (M1): [DATA_QUALITY.md](DATA_QUALITY.md)
- AI judgment (M7): [AI_JUDGMENT.md](AI_JUDGMENT.md)

## How to reproduce

```
python -m pip install -r requirements.txt
python analysis.py --data "C:\path\to\1797833337810-zippto_night_owl_v1.1" --out out
streamlit run dashboard.py
```

`analysis.py` writes `out\results.txt` (every table and test below) and the aggregates the dashboard reads (`out\fact_weekly.csv`, `out\customers_agg.csv`). The numbers in this file come from that run.

## Definitions

- **Night**: order created 00:00–03:59 IST. Everything else is day.
- **Since launch**: created on or after 28 Sep 2026, 00:00 IST.
- **Cleaned**: duplicates removed, test orders removed, city names mapped, UTC rows converted to IST, refunds linked to their base order. Only DELIVERED orders are counted as orders.
- **Net revenue** = 22% × (GMV − discount) + delivery fee (`cost_sheet.json`).
- **Contribution margin (CM)** = net revenue − rider cost by hour − ₹7 packaging − night store cost.
- **Night store cost** = 4 night-enabled stores per city × 57 nights × ₹2,300 = ₹524,400 per city (₹2,097,600 total). It is spread over that city's night orders, so store-nights with no orders still count.

## Answers

| # | Question | Answer | Query (analysis.py section) |
|---|---|---|---|
| 1 | Delivered orders after cleaning (16 weeks) | **316,981** | `Q1`: `len(d)` after funnel |
| 2 | Net GMV since launch, by city (ranked) | **Bengaluru ₹32.12M · Mumbai ₹29.16M · Gurugram ₹17.02M · Hyderabad ₹16.82M** | `Q2`: gross GMV − refunds, grouped by city |
| 3 | Night share of orders since launch | **16.89%** (29,342 of 173,726) | `Q3`: `s.night.mean()` |
| 4 | AOV since launch, night vs day | **Night ₹475.08 · Day ₹575.30** | `Q4`: mean `gmv` by band |
| 5 | On-time %, night vs day | **Night 80.31% · Day 66.58%** | `Q5`: `ontime` where `delivered_minutes` is present |
| 6 | CM per order, night vs day | **Night −₹22.78 · Day ₹97.17** | `Q6` / M2: (Σ CM − store cost) ÷ orders |
| 7 | City with most negative night CM per order | **Hyderabad (−₹53.96)** | `Q7`: min `cm_per_order` in night rows |
| 8 | Night repeat rate (customers with a night order placing 2+) | **85.72%** of 8,968 night customers placed 2+ night orders. 97.97% placed 2+ orders of any kind. | `Q8` |
| 9 | Refund rate (refunded GMV ÷ GMV), night vs day | **Night 2.72% · Day 1.81%** | `Q9` |
| 10 | Duplicate order rows removed | **3,702** (1,133 exact copies; 1,547 pairs also differ in GMV, status or timestamp) | `Q10`: raw rows − deduped rows |
| 11 | Raw rows with UTC timestamps | **102,224** (all `legacy_pos`, marked with `Z`) | `Q11`: `created_at` ends in `Z` |
| 12 | Night orders per assigned user, free vs control | **Free 0.7467 · Control 0.6501 · diff 0.097 (95% CI 0.067–0.126) · lift 14.85% (95% CI 10.3%–19.4%) · p ≈ 2e-10** | `Q12` |

## M2: Unit economics

| City | Day CM / order | Night CM / order |
|---|---|---|
| Bengaluru | ₹96.98 | −₹2.68 |
| Gurugram | ₹97.63 | −₹52.41 |
| Hyderabad | ₹97.14 | −₹53.96 |
| Mumbai | ₹97.14 | −₹10.43 |

**Are night orders margin-positive?** No, in all four cities. Bengaluru is close to break-even. Hyderabad and Gurugram are about −₹53 per order. The store cost is ₹524,400 per city, so the result depends on night volume.

## M4: Experiment readout

- **Randomisation:** pre-launch orders per user are 3.41 (free) vs 3.41 (control). Home-city mix is in `results.txt`. Both groups have 21k users.
- **Effect on night orders:** lift 14.85%, p ≈ 2e-10. Confidence intervals use the normal approximation and the delta method for the ratio.
- **Conversion** (any order since launch): 21.53% free vs 21.18% control. Difference 0.35 pts, z ≈ 0.9, p ≈ 0.38 (two-proportion test, my calculation). Not significant.
- **Novelty check (night orders per user, by launch week):**

| Week | Control | Free | Lift |
|---|---|---|---|
| 1 | 0.079 | 0.108 | +37% |
| 2 | 0.079 | 0.100 | +27% |
| 4 | 0.079 | 0.090 | +14% |
| 6 | 0.081 | 0.092 | +14% |
| 8 | 0.084 | 0.084 | 0% |

The effect decays steadily. Week 8 shows none. That is a novelty effect, not a habit.

## M5: Dashboard

`dashboard.py` (Streamlit). Filters: period, city, hour band, experiment group, week. Shows orders, GMV, net GMV, AOV, margin per order, on-time %, repeat rate, and a drill-down by city, band, week or group. Deploy on Streamlit Community Cloud from this repo (it must include `out/`).

## Bonus

- **Do night users order more in the day?** `analysis.py` prints day orders for night-ordering vs other customers. I haven't verified that figure yet; check the `Bonus` line in `out\results.txt`. Any gap is observational, since heavier users are more likely to order at night, so it is not causal.
- **4-week forecast and "ask the data" chat:** not done.

## Limits

- The night store cost assumes the 4-store-per-city and 57-night figures from the dataset. A different store count changes the margin.
- Margin excludes the margin effect of refunds (refund rows are not reversed in CM). Free-delivery users are margined with the same formula as control, so the delivery fee difference is already in net revenue.
- Order-level tests treat orders as independent. The user-level tests are the ones to trust for the experiment.
