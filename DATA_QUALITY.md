# M1: Data quality log

Source: `orders.csv` (340,249 raw rows). Every rule lives in `analysis.py`. Counts are from the run of the script on the v1.1 dataset.

| # | Issue | Rows affected | Fix | Count after |
|---|---|---|---|---|
| 1 | Duplicate order rows (same `order_id`, 1,133 exact copies) | 3,702 extra copies | Keep one row per `order_id`. Keep the `app` row over the `legacy_pos` row. | 336,547 |
| 2 | Timestamps in two formats: `YYYY-MM-DD HH:MM:SS` (app) and `YYYY-MM-DDTHH:MM:SSZ` (legacy POS, UTC) | 102,224 UTC rows (all `legacy_pos`) | Parse `Z` rows as UTC and convert to IST (+05:30). Parse the others as IST. | 0 unparsed |
| 3 | Duplicate pairs with different timestamp text | 1,547 pairs | After UTC to IST conversion, the check in `analysis.py` shows how many pairs still differ. | see results.txt |
| 4 | City spellings (13 variants: Bombay, mumbai, bengaluru, Bangalore, BLR, Gurgaon, gurugram, hyderabad, Hyd, ...) | 101,359 rows with a non-canonical spelling | Map to 4 canonical cities. | 4 cities, 0 unmapped |
| 5 | City vs store mismatch check | 0 | Store city (`stores.csv`) checked against the mapped order city. | 0 mismatches |
| 6 | Refunds stored as separate negative rows with `order_id` ending `-R` (status REFUNDED) | 10,128 rows | Link to the base order by stripping `-R`. Refund amounts are subtracted from GMV for net GMV and refund rate. Refund rows are not counted as orders. | 0 unmatched refunds |
| 7 | Test orders (`is_test = True`) | 917 raw, 900 after dedupe | Removed before every count. | 0 test rows |
| 8 | Cancelled orders | 8,793 rows | Excluded from delivered orders and from GMV. | n/a |
| 9 | Blank `delivered_minutes` | 18,921 raw rows | Excluded from on-time % only. Not dropped from other metrics. | n/a |

## Funnel

raw 340,249 → after dedupe 336,547 → after test removal 335,647 → delivered 316,981 (Q1).

Refund rows (10,128 raw) are linked to their delivered orders and are not counted as orders.

## Decisions a reviewer may ask about

- **Why keep `app` over `legacy_pos` for duplicates?** The app row has a local-time timestamp and is the system of record. The legacy row was the source of the UTC stamps.
- **Why convert UTC rows instead of dropping them?** They are real orders. Dropping them would remove 30% of rows and bias night counts, since a UTC stamp shifts a 00:00–04:00 IST order to 18:30–22:30 UTC on the day before.
- **Why are refunds linked by order ID instead of being summed raw?** The refund rows are negative and can't be assigned to an hour band or city without the base order. Linking keeps the refund in the same hour band as the original order.
