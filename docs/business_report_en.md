# Retail Membership Behavior & CRM Operations
## Business report — executive version

**Prepared for:** CRM / Membership Operations / Consumer Insights stakeholders  
**Data:** dunnhumby *The Complete Journey* public retail panel — 2,500 households, 102 weeks, 2,595,732 transaction lines, $8.06M net sales  
**Method:** DuckDB SQL warehouse + reproducible Python visualisation; 14 automated quality checks passed

---

## 1. Executive summary

The membership base is healthy and highly value-concentrated, but it is not homogeneous. **20.4% of households (Champions) generate 45.4% of net sales**, while another **7.7% (192 households) combine high historical value with signs of cooling** and deserve a targeted win-back before they fully lapse.

Promotion dependence is broad rather than confined to low-value members: **51.0% of net sales** were recorded on promoted lines and the median household booked **50.2%** of its spend on promoted lines. High-reliance households have higher average sales than low-reliance households. Reducing discounts indiscriminately would therefore touch the majority of revenue and risk valuable relationships. Category-level economics are more actionable: fresh/packaged meat and seafood combine high promo penetration with ~23–26% average discount depth, whereas fuel is almost always flagged but discounted only ~3%.

Coupon campaigns generate different levels of engagement. **Broad-reach Type A campaigns redeemed at 16.0% of household-campaign exposures** — about twice Type B/C — and generated the highest repeat-redemption share. However, targeting is strongly correlated with historical value: ever-targeted households average $4,492 in sales vs $1,029 for never-targeted households. Raw engagement comparisons would therefore overstate impact. After matching, two of five Type A campaigns show positive estimated incremental spend (Campaign 8 +$39.5 and Campaign 13 +$53.8 per matched target household during the campaign window), while three intervals include zero. **The next step should be a randomised holdout, not a budget scale-up based on redemption counts.**

## 2. What we found

### 2.1 Value concentration and the cooling high-value pocket

| Segment | Households | Share of HH | Share of sales | Avg sales / HH | Avg baskets | Avg days since last visit |
|---|---:|---:|---:|---:|---:|---:|
| Champions | 509 | 20.4% | 45.4% | $7,190 | 246 | 1.1 |
| Loyal Mainstay | 645 | 25.8% | 27.8% | $3,468 | 122 | 3.7 |
| High-Value At Risk | 192 | 7.7% | 11.2% | $4,691 | 130 | 32.1 |
| Mid-Value Developing | 348 | 13.9% | 7.6% | $1,756 | 59 | 21.4 |
| Recent Low-Frequency | 183 | 7.3% | 2.7% | $1,185 | 38 | 1.3 |
| Hibernating Low-Value | 623 | 24.9% | 5.4% | $694 | 32 | 75.7 |

**Recommended interpretation:** the first two segments are the revenue core; High-Value At Risk is the highest-leverage save pool. Hibernating Low-Value contributes only 5.4% of sales from 24.9% of households and should not receive expensive high-touch or deep-discount treatment.

### 2.2 Promotion dependence and discount intensity

- Net sales $8,057,463; gross sales before discounts $9,505,985; discounts $1,448,522 (**15.2% of gross**).
- Promoted lines account for **51.0% of net sales and 50.8% of transaction lines**.
- Coupon-linked lines are only **1.58% of net sales**; the main promotional lever is everyday retail discount.
- Promo band split: Low (<40%) 478 households / 16.1% of sales; Balanced 1,546 / 63.3%; High (60%+) 476 / 20.6%. Average sales per household rises from $2,710 in Low to $3,495 in High.
- Department examples: Grocery $4.09M net sales, 55.3% promo share, 17.1% depth; Meat 55.0% / 24.4%; Seafood-Packaged 66.4% / 25.5%; Kiosk-Gas 94.6% / 3.1%.

**Recommended interpretation:** treat discount depth by category and customer segment as a margin/ROI lever, not a blanket loyalty lever. Fuel’s high promo-line share is not equivalent to deep discounting; fresh meat is. Category economics need to be separated.

### 2.3 Campaign engagement funnel

Across 30 campaigns: 7,208 exposures → 889 redeemed exposures (12.3%) → 541 repeat-redeemer exposures (60.9% of redeemed exposures); 2,318 redemption records; 434 unique households redeemed at least once.

Type A: 5 campaigns, 3,979 exposures, 16.0% exposure redemption, 66.1% repeat share, 2.82 redemptions per redeeming exposure. Type B: 7.9%, 51.0%, 2.16. Type C: 7.7%, 31.8%, 1.66.

The broad Type A format is the strongest engagement vehicle in the data, particularly campaigns 18 (18.9% redemption), 13 (18.2%) and 8 (14.7%).

### 2.4 Matched lift test

Before matching, clean Type A targets had 42-day pre-period sales of roughly $160–$310 vs $81–$181 for clean controls. Matching on pre-period daily sales and trips balanced pre-period daily spend to within a few cents.

Estimated incremental net sales per matched target over the campaign window:

| Campaign | Matched pairs | Point estimate | 95% cluster-bootstrap CI |
|---|---:|---:|---|
| 26 | 299 | +$16.1 | −$14.5 to +$46.2 |
| 30 | 248 | +$4.3 | −$29.2 to +$36.4 |
| 8 | 575 | +$39.5 | +$9.5 to +$69.5 |
| 13 | 489 | +$53.8 | +$26.4 to +$81.5 |
| 18 | 152 | −$1.0 | −$41.1 to +$41.5 |

**Interpretation:** evidence is mixed and exploratory. Positive intervals for campaigns 8 and 13 are encouraging but not definitive; the design is observational and matches only observed pre-behaviour. The correct operational response is to run a prospective holdout.

## 3. Recommended actions and measurement plan

| Priority | Audience | Action now | Success measure |
|---:|---|---|---|
| 1 | High-Value At Risk (192 HH) | Prioritised win-back with personalised offer and favourite-category reminders; cap incentive by historical value | 14/30-day reactivation rate, recovered sales, cost per reactivation |
| 2 | Champions (509 HH) | VIP access, early new-category previews, replenishment reminders, adjacent-category cross-sell; avoid blanket discounts | Retention, category breadth, basket, full-price share |
| 3 | Loyal Mainstay (645 HH) | Tiered rewards and bundles; pilot targeted offers against holdout | Trips, basket value, incremental margin |
| 4 | Recent Low-Frequency (183 HH) | Low-cost second/third-trip activation with expiry | Second purchase rate, 30-day retention, activation cost |
| 5 | Promotions / assortment | Reduce depth where category promo penetration is already high but incrementality is unproven; start with controlled tests | Incremental margin after discount cost |
| 6 | Campaign operations | Run 10% randomised holdout for next Type A campaign, pre-register primary metric (campaign + 14-day incremental net sales) and guardrails (discount cost, opt-out) | Statistically credible lift vs cost; decision to scale/hold/stop |
| 7 | Hibernating Low-Value (623 HH) | Low-cost automated win-back; suppress after repeated non-response | Reactivation per contact dollar |

## 4. Limitations

Revenue not profit; no margin/cost data. Mature recruited panel with minimal later inflow; no reliable acquisition/retention generalisation. Promo definition includes all discounts. Demographics partial (801/2,500). Campaign assignment observational; matched DID may retain unmeasured confounding; multiple campaigns examined without multiplicity adjustment. Campaign labels TypeA/B/C not semantically documented in the data. Results are exploratory analytics, not causal proof or production conclusions.

## 5. How to reproduce

`python scripts/download_data.py` → `python scripts/run_pipeline.py` → `python scripts/build_outputs.py`. Every number is traceable to a SQL mart in `sql/` and CSV in `outputs/tables/`.
