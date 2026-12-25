# Retail Membership Behavior & CRM Operations

**A SQL-first portfolio project turning household transaction data into member segmentation, promotion insight and campaign recommendations.**

[中文版 README](README.zh-CN.md) · [Static business dashboard](dashboard/index.html) · [Resume bullets](docs/resume_bullets.md) · [Interview guide](docs/interview_guide.md)

![DuckDB](https://img.shields.io/badge/SQL-DuckDB-1F3A5F) ![Analysis](https://img.shields.io/badge/Analytics-RFM%20%7C%20Promotion%20%7C%20Matched%20DID-2A9D8F) ![Reproducible](https://img.shields.io/badge/Pipeline-reproducible-E9B44C)

## Executive summary

This project asks a practical CRM question: **which members create value, how dependent are they on promotions, and are coupon campaigns actually buying incremental spend?**

Using the public dunnhumby *Complete Journey* panel — **2,500 households, 102 weeks, 2.60 million transaction lines and $8.06 million of net sales** — I built a reproducible DuckDB + SQL warehouse and five business visuals. The analysis produced four decision-relevant findings:

1. **Value is concentrated.** Champions are **20.4% of households but 45.4% of net sales**. Together with Loyal Mainstay, the top two groups are 46.2% of households and 73.2% of sales.
2. **A valuable group is cooling.** **192 High-Value At Risk households (7.7%)** still carry **11.2% of historical sales** (~$4,691 per household on average) but had averaged **32 days since their last purchase** at the end of the observation window. This is the clearest priority for a win-back operation.
3. **Promotion dependence is broad, not a low-value trait.** **51.0% of net sales** were recorded on promoted lines, and the median household booked **50.2%** of spend on promoted lines. High-reliance households average **$3,495** in sales — more than low-reliance households ($2,710). Category economics differ sharply: meat/seafood combine high promo share with ~23–26% discount depth, while fuel is almost always flagged but discounted only ~3%. Blanket discount cuts are therefore risky.
4. **Campaign engagement ≠ incremental revenue.** Across 30 coupon campaigns and **7,208 household-campaign exposures**, only **12.3%** of exposures redeemed at least once. Broad-reach Type A campaigns redeemed at **16.0%** (about 2× Type B/C) and generated repeat redeemers. But targeting is strongly value-skewed: ever-targeted households average **$4,492** in historical sales vs **$1,029** for never-targeted households. After pre-period matching, **2 of 5 Type A campaigns** show positive estimated incremental spend — Campaign 8 **+$39.5** (95% CI $9.5–$69.5) and Campaign 13 **+$53.8** (95% CI $26.4–$81.5) per matched targeted household during the campaign window — while the other three confidence intervals include zero. I therefore recommend a **randomised holdout**, not scaling on engagement alone.

> **Bottom line for a CRM/data operations team:** protect Champions with value and access rather than blanket discounts; run a focused, measurable win-back for the ~192 high-value at-risk households; treat Type A broad campaigns as the most engaging format but validate incremental spend with a controlled test before increasing budget.

![Member value concentration](outputs/figures/01_rfm_value_segments.png)

## The business questions

| # | Question | Why it matters for CRM / data operations | Main SQL marts |
|---|---|---|---|
| 1 | Who creates value and who is slipping? | Allocates relationship-management effort and retention budget | `household_rfm`, `rfm_segment_summary`, `segment_action_playbook` |
| 2 | How dependent is the base on promotions, and where is discount cost concentrated? | Informs offer depth, category promotions and margin-risk conversations | `promo_dependency`, `promo_band_summary`, `department_promo`, `promo_overview` |
| 3 | Which coupon campaigns engage members? | Prioritises campaign formats and identifies selected vs redeemed households | `campaign_performance`, `campaign_type_funnel` |
| 4 | Did broad campaigns create incremental spend? | Prevents confusing targeting with impact; guides experiment design | `campaign_matching_pool`, `campaign_matching_pairs`, `campaign_matched_did`, `campaign_matched_did_inference` |

## Key findings in detail

### 1. Member value is concentrated — and one high-value group needs attention

RFM scores are within-panel quintiles: **R** = days since last purchase (relative to panel day 711), **F** = distinct shopping baskets, **M** = net sales over the 102 weeks. The six segments are deterministic, explainable rules on R/F/M scores, designed for operations rather than statistical novelty.

| Segment | Households | Share of households | Net sales | Share of sales | Avg sales / household | Avg baskets | Avg days since last visit | Playbook priority |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Champions | 509 | 20.4% | $3,659,616 | 45.4% | $7,190 | 246 | 1.1 | Protect & grow |
| Loyal Mainstay | 645 | 25.8% | $2,236,890 | 27.8% | $3,468 | 122 | 3.7 | Grow value |
| High-Value At Risk | 192 | 7.7% | $900,671 | 11.2% | $4,691 | 130 | 32.1 | Win back before lapse |
| Mid-Value Developing | 348 | 13.9% | $611,108 | 7.6% | $1,756 | 59 | 21.4 | Increase frequency & basket |
| Recent Low-Frequency | 183 | 7.3% | $216,863 | 2.7% | $1,185 | 38 | 1.3 | Build a habit |
| Hibernating Low-Value | 623 | 24.9% | $432,315 | 5.4% | $694 | 32 | 75.7 | Cheap reactivation or suppress |

**Operational reading**

- **Champions (20.4% of households → 45.4% of sales)** are frequent, recent and high-value. Protect them with VIP recognition, early access, replenishment reminders and adjacent-category cross-sell — not blanket discounts.
- **High-Value At Risk (7.7% → 11.2% of sales)** is the highest-leverage intervention pool. They historically behaved like frequent buyers (130 baskets) but averaged 32 days since last purchase — clearly cooling versus the Champions/Mainstay groups. A prioritised, personalised win-back with a clear 14/30-day success metric is justified.
- **Recent Low-Frequency (7.3% of households)** shopped recently but only ~38 times; a low-cost second/third-trip activation sequence fits better than a deep discount. The dataset is a mature panel with no reliable new-customer acquisition stream, so this group is *recent low-frequency*, not necessarily new-to-brand.
- **Hibernating Low-Value (24.9% of households → 5.4% of sales)** should be handled with low-cost automation; stop expensive contacts after repeated non-response.

![RFM value segments](outputs/figures/01_rfm_value_segments.png)

### 2. Promotion reliance is broad-based and not concentrated in low-value members

- Net sales: **$8,057,463**. Gross sales before discounts: **$9,505,985**; total discount amount **$1,448,522**, or **15.2% of gross sales**.
- **51.0% of net sales** and **50.8% of transaction lines** were recorded on promoted lines (any retail, coupon or coupon-match discount).
- Coupon-linked sales are only **1.58% of net sales** — most promotion value is everyday retail discount, not coupon redemption.
- Household median share of spend on promoted lines is **50.2%**.

| Promo dependence band | Households | Share of households | Share of net sales | Avg sales / household | Avg promo share of spend | Avg discount depth |
|---|---:|---:|---:|---:|---:|---:|
| Low (<40% of spend on promo) | 478 | 19.1% | 16.1% | $2,710 | 33.3% | 10.5% |
| Balanced (40–60%) | 1,546 | 61.8% | 63.3% | $3,298 | 50.2% | 15.6% |
| High (60%+) | 476 | 19.0% | 20.6% | $3,495 | 66.8% | 20.9% |

**Implication:** deal reliance is not a low-value segment trait. High-reliance households actually generate more revenue on average. Any blanket discount-depth reduction would touch the majority of sales and could damage relationships with valuable members. Test targeted offer reductions against a holdout instead.

Category-level discount intensity is more actionable. Grocery is the largest department ($4.09M net sales; 55.3% promo share; 17.1% discount depth). Meat, packaged meat and packaged seafood combine high promo share (55–66%) with ~23–26% discount depth. Kiosk-Gas shows almost all sales flagged as promoted (94.6%) but at only 3.1% depth — a very different economic pattern from fresh meat.

![Promotion reliance distribution](outputs/figures/02_promo_reliance_distribution.png)
![Department promotion map](outputs/figures/03_department_promo_map.png)

### 3. Campaign engagement: broad Type A campaigns lead the funnel

Unit = one household × one campaign target exposure. Across all 30 campaigns: **7,208 exposures**, **1,584 unique targeted households**, **889 redeemed exposures**, **434 households redeemed at least once**, **2,318 redemption records**.

| Campaign type | Campaigns | Exposures | Redeemed exposures | Exposure redemption rate | Repeat redeemers among redeemed | Redemptions per redeeming exposure |
|---|---:|---:|---:|---:|---:|---:|
| Type A | 5 | 3,979 | 635 | **16.0%** | **66.1%** | 2.82 |
| Type B | 19 | 2,655 | 210 | 7.9% | 51.0% | 2.16 |
| Type C | 6 | 574 | 44 | 7.7% | 31.8% | 1.66 |
| **All types** | **30** | **7,208** | **889** | **12.3%** | **60.9%** | **2.61** |

Type A is the clear engagement leader: about 2× the exposure redemption rate of Type B/C and the highest repeat-redemption depth. Campaign 18 had the highest Type A redemption rate (18.9% of 1,133 targeted households), followed by Campaign 13 (18.2% of 1,077) and Campaign 8 (14.7% of 1,076). The two early Type A campaigns (26, 30) were smaller and redeemed at 9.3% and 10.0%.

**But engagement is not impact.** Ever-targeted households average **$4,492** of historical sales vs **$1,029** for never-targeted households; median sales are $3,444 vs $746. Targeting is value-skewed by design or by legacy rules. A raw comparison of targeted vs untargeted members would massively overstate campaign lift.

![Campaign funnel](outputs/figures/04_campaign_funnel.png)

### 4. Did broad campaigns create incremental spend? A matched, cautious answer

To separate campaign response from selection, I studied the five large Type A campaigns:

- **Treatment:** targeted in Type A campaign *c*, with no other campaign overlapping from 42 days before the campaign through its end.
- **Control:** not targeted in *c*, with no other overlapping campaign in the same window.
- **Outcome:** average daily net sales during the campaign minus average daily net sales in the 42 days immediately before it (normalises campaign lengths of 41–56 days).
- **Matching:** 1:1 nearest neighbour with replacement on log(1 + pre-period daily sales) and pre-period daily trip frequency; caliper 0.5 control SD.
- **Estimator:** DID = mean change for matched targets − mean change for matched controls (ATT-style for the matched sample).
- **Uncertainty:** 5,000-replicate bootstrap clustered on matched control household, because controls can be reused.

| Type A campaign (days) | Targeted | Clean targets | Matched pairs | Pre 42-day sales: clean targets vs controls (before matching) | Matched pre daily sales: target vs control | Estimated incremental spend per matched target during campaign | 95% cluster-bootstrap CI |
|---|---:|---:|---:|---:|---:|---:|---:|
| Campaign 26 (224–264) | 332 | 310 | 299 | $304 vs $175 | $7.36 vs $7.31 | +$16.1 | −$14.5 to +$46.2 |
| Campaign 30 (323–369) | 361 | 260 | 248 | $310 vs $181 | $7.74 vs $7.72 | +$4.3 | −$29.2 to +$36.4 |
| Campaign 8 (412–460) | 1,076 | 610 | 575 | $282 vs $98 | $6.46 vs $6.49 | **+$39.5** | **+$9.5 to +$69.5** |
| Campaign 13 (504–551) | 1,077 | 524 | 489 | $265 vs $102 | $6.10 vs $6.09 | **+$53.8** | **+$26.4 to +$81.5** |
| Campaign 18 (587–642) | 1,133 | 165 | 152 | $160 vs $81 | $4.08 vs $4.09 | −$1.0 | −$41.1 to +$41.5 |

**How to read this honestly**

- Before matching, "clean" targets spent roughly 1.7–2.9× more than clean controls in the 42-day pre-period. After matching, pre-period daily spend balances to within a few cents per day.
- **Two of five campaigns show a positive DID with a 95% interval above zero.** Campaign 13's point estimate is about 18% of matched pre-period daily spend; Campaign 8's is about 13%.
- The other three intervals include zero. Campaign 18 has the smallest clean sample and the widest uncertainty.
- This is **exploratory observational evidence, not causal proof**. Matching balances observed pre-period sales and trip frequency only; targeting may still be correlated with unobserved intent or life events. Multiple testing is not adjusted for.
- **Recommended decision:** run a prospectively randomised holdout (e.g. 10% of targeted households suppressed from a Type A campaign) with pre-registered primary metric (incremental net sales during + 14-day post window) and guardrails (discount cost, opt-out). Scale budget only if the controlled lift exceeds cost.

![Matched DID estimates](outputs/figures/05_campaign_matched_did.png)

## Segment action playbook

| Priority | Segment | Objective | Recommended action | Offer guidance | Primary KPIs |
|---:|---|---|---|---|---|
| 1 | Champions | Protect & grow | VIP recognition; early access to new categories; replenishment reminders; adjacent-department cross-sell | Value-add/access, not blanket discounts | Retention; basket size; category breadth; full-price share |
| 2 | Loyal Mainstay | Grow value per household | Tiered rewards; category-expansion bundles; seasonal stock-up reminders; test offers vs holdout | Moderate targeted incentives tied to behaviour | Basket size; trips; 30/60-day repeat; incremental margin |
| 3 | High-Value At Risk | Win back before lapse | Prioritised outreach; high-value win-back offer; favourite-category reminders; diagnose lapse reasons | Stronger personalised incentive justified by historical value | 14/30-day reactivation; recovered sales; cost per reactivation |
| 4 | Recent Low-Frequency | Build a habit | Onboarding sequence; second/third-trip incentive; category discovery; replenishment reminders | Low-cost next-trip incentive with expiry | Second purchase rate; 30-day retention; activation cost |
| 5 | Mid-Value Developing | Increase frequency & basket | Bundle recommendations; seasonal campaigns; controlled promotion tests | Test small incentives vs holdout before scaling | Incremental trips; basket value; promotion ROI |
| 6 | Hibernating Low-Value | Reactivate cheaply or suppress | Low-cost automated win-back; stop costly contacts after repeated non-response | Minimal discount depth; cap contact frequency | Reactivation rate; cost per reactivation |

The table is generated in SQL as `marts.segment_action_playbook`.

## Repository architecture

```text
retail-membership-analytics/
├─ sql/
│  ├─ 00_setup.sql                 # schemas + settings
│  ├─ 10_staging.sql               # raw CSVs -> typed staging tables
│  ├─ 20_intermediate.sql          # cleaned/enriched transactions, baskets, household facts, exposures
│  ├─ 31_rfm.sql                   # household RFM + segment summaries + category mix
│  ├─ 32_promotions.sql            # promo bands, department intensity, weekly performance
│  ├─ 33_campaigns.sql             # campaign funnel, performance, targeting bias
│  ├─ 34_matching.sql              # matching pool, 1:1 pairs, matched DID estimates
│  ├─ 35_playbook.sql              # operational action matrix
│  └─ 90_quality_checks.sql        # automated reconciliation checks
├─ scripts/
│  ├─ download_data.py             # fetch + extract public dataset
│  ├─ run_pipeline.py              # DuckDB SQL pipeline + quality gate
│  └─ build_outputs.py             # bootstrap, CSV exports, figures, static dashboard
├─ docs/                           # business reports, data dictionary, resume bullets, interview guide
├─ outputs/
│  ├─ tables/                      # CSV exports of every marts table + quality checks
│  ├─ figures/                     # five README-ready PNG charts
│  └─ kpi_snapshot.json
├─ dashboard/index.html            # self-contained static business dashboard
├─ data/raw/                       # gitignored raw CSVs
├─ data/processed/                 # gitignored DuckDB database
├─ requirements.txt · Makefile · LICENSE · README.zh-CN.md
```

**SQL techniques demonstrated:** layered CTE modelling, multi-table joins, window functions (`NTILE`, `ROW_NUMBER`, `RANK`), conditional aggregation, set operations, robust rate calculations with `NULLIF`, nearest-neighbour matching via cross join + `QUALIFY`, and automated data-quality assertions. All business logic is hand-written SQL; Python handles orchestration, uncertainty quantification, exports and visualisation only.

## Reproducibility

```bash
# Python 3.11+ recommended
python -m venv .venv
# Windows: .venv\Scripts\activate ; macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python scripts/download_data.py     # ~130 MB public archive -> 7 tables in data/raw/
python scripts/run_pipeline.py      # rebuilds DuckDB warehouse; all quality checks must PASS
python scripts/build_outputs.py     # bootstrap inference, CSV outputs, figures, dashboard
```

Or `make all` where `make` is available. The pipeline is fully rebuilt from raw CSVs each run and completes in a few seconds on a laptop after download.

**Latest run verification:** 2,595,732 transaction rows; 2,500 households; 0 duplicate household-basket-product rows; 0 redemptions outside campaign windows; all 14 quality checks PASS; sales reconcile to the cent across RFM segments and the raw fact table; 1,763 matched campaign pairs across 5 Type A campaigns.

## Data dictionary & metric definitions

See [docs/data_dictionary.md](docs/data_dictionary.md) for table grains, column meanings, promo/RFM/matching definitions and known limitations.

## What I would improve next

- **Randomised holdout** for Type A campaigns (primary metric: incremental net sales; guardrail: discount cost).
- Add **margin / gross-profit** data so “promo dependency” can be translated into profit, not just revenue.
- Add a **true acquisition date or tenure** field to separate onboarding from mature-panel behaviour; current panel is recruited mostly in the first ~20 weeks.
- Extend from categories to **brand / sub-commodity** offer targeting and basket affinity once a margin-aware optimisation goal is defined.
- Add dashboard filters (segment, month) using Streamlit/Metabase for stakeholder self-service; the committed HTML dashboard is deliberately static and offline-friendly.

## Attribution and licence

Dataset: **dunnhumby — The Complete Journey** (retail household panel), obtained via the public Kaggle mirror [`frtgnn/dunnhumby-the-complete-journey`](https://www.kaggle.com/datasets/frtgnn/dunnhumby-the-complete-journey) and also published via [dunnhumby Source Files](https://www.dunnhumby.com/source-files/). The raw data is not committed here; download and use it under the provider's terms. The original code and documentation in this repository are MIT-licensed (see `LICENSE`); the MIT licence does not cover the dataset. Customer identifiers in the dataset are pseudonymous household keys; no attempt was made to re-identify individuals. Findings are for a teaching/portfolio context and are not production business claims.

## Further reading in this repo

- [Chinese README](README.zh-CN.md)
- [Business report (English)](docs/business_report_en.md)
- [业务分析报告（中文）](docs/business_report_zh.md)
- [Resume bullets — EN / 中文](docs/resume_bullets.md)
- [Interview guide & STAR story](docs/interview_guide.md)
- [Data dictionary, metric definitions & limitations](docs/data_dictionary.md)
- [Static dashboard](dashboard/index.html)
