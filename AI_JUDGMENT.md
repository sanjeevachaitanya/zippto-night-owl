# AI judgment (M7)

## Where AI helped

- **Cleaning rules.** I proposed the dedupe rule (keep the `app` row over `legacy_pos`), the UTC conversion (rows ending in `Z` are UTC, convert to IST), refund linking (strip `-R` from `order_id`) and the city mapping. The rules were based on profiling output from `profile.py`.
- **Analysis script.** I wrote `analysis.py` to compute Q1–Q12, the margin build-up, the experiment statistics and the dashboard aggregates.
- **Memo and README drafting.** I drafted the CFO memo and README text from the script output.

## How I checked it

- **Counts at each step.** Funnel: raw 340,249 → after dedupe 336,547 → after test removal 335,647 → delivered 316,981. Each step is printed by `analysis.py`.
- **Cross-checks.** City spellings map to store cities with 0 mismatches. Every refund matches a base order (0 unmatched). Every night order comes from a night-enabled store (0 exceptions).
- **Cost arithmetic.** Store cost is 4 stores × 57 nights × ₹2,300 = ₹524,400 per city, and the four cities sum to ₹2,097,600. I recomputed this by hand.
- **Experiment.** My first draft quoted a conversion rate of 21.5% and p ≈ 0.38 from memory. The script's actual result is 89.5% and p = 0.89, so the draft was wrong and I corrected it against `results.txt`.

## Where AI was wrong

- **Claimed SQL could read the CSVs.** Early on I said the SQL tool could query the raw files. It is SQLite and cannot read CSVs. I should have checked that before offering the approach. The working path was a Python script you ran locally.
