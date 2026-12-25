# Data dictionary, metric definitions & limitations

Project: **Retail Membership Behavior & CRM Operations**  
Engine: DuckDB 2.x, SQL files under `sql/`.

## 1. Source tables (staging)

| Table | Grain | Rows | Key columns used |
|---|---|---:|---|
| `staging.transactions` | One household × basket × product line | 2,595,732 | `household_key`, `basket_id`, `day`, `week_no`, `product_id`, `quantity`, `sales_value`, `retail_disc`, `coupon_disc`, `coupon_match_disc`, `store_id` |
| `staging.products` | One product | 92,353 | `product_id`, `department`, `commodity_desc`, `sub_commodity_desc`, `brand` |
| `staging.campaigns` | One campaign | 30 | `campaign`, `description` (TypeA/B/C), `start_day`, `end_day` |
| `staging.campaign_targets` | One household × campaign target assignment | 7,208 | `campaign`, `household_key` |
| `staging.coupons` | Coupon/product/campaign mapping (not directly joined to facts due many-to-many) | 124,548 | `coupon_upc`, `product_id`, `campaign` |
| `staging.coupon_redemptions` | One coupon redemption record | 2,318 | `household_key`, `day`, `coupon_upc`, `campaign` |
| `staging.household_demographics` | One household (only 801 covered) | 801 | age, income, household size etc. Not used for population claims. |

The raw archive also includes a very large `causal_data.csv` (product × store × week display/mailer fields). It is not used in this analysis and is skipped by `scripts/download_data.py`.

## 2. Intermediate tables

| Table | Grain | Purpose |
|---|---|---|
| `intermediate.transactions_enriched` | Transaction line | Adds product hierarchy, discount amounts, gross sales, promo/coupon flags. |
| `intermediate.baskets` | Household × basket | Trip value, line count, promo sales, basket-level context. |
| `intermediate.household_profile` | Household | Value, frequency, recency, tenure, promo dependence facts. |
| `intermediate.campaign_redemptions` | Campaign × household | Redemption rows, distinct coupons, first/last redemption day. |
| `intermediate.campaign_exposures` | Campaign × household target exposure | Joins target list to observed redemptions; used for funnel. |
| `intermediate.campaign_windows` | Type A campaign | Defines pre-period (42 days), campaign period, length. |
| `intermediate.campaign_matching_pool` | Type A campaign × household | Clean target/control pool with pre and during-period sales/trips. |

## 3. Marts tables

| Mart | Grain | Business use |
|---|---|---|
| `marts.household_rfm` | Household | R/F/M scores, RFM cell, segment. |
| `marts.rfm_segment_summary` | Segment | Size, value, share, behaviour profile. |
| `marts.segment_department_mix` | Segment × department | Category mix for differentiated CRM content. |
| `marts.promo_dependency` | Household | Promo share, discount depth, coupon-linked share, promo band. |
| `marts.promo_band_summary` | Promo band | Value and behaviour by promotion-reliance band. |
| `marts.promo_overview` | Whole panel (one row) | Headline sales/discount/promo reconciliation. |
| `marts.department_promo` | Department | Sales, promo share, discount depth by department. |
| `marts.weekly_performance` | Week | Sales, promo share, baskets, active households, average basket. |
| `marts.campaign_performance` | Campaign | Targeted, redeemed, redemption rate, repeat share, distinct coupons. |
| `marts.campaign_type_funnel` | Campaign type + All types | Exposure redemption rate and repeat-redemption funnel. |
| `marts.targeting_value_bias` | Targeting group | Historical value of ever-targeted vs never-targeted households. |
| `marts.campaign_matching_pairs` | Matched target–control pair | Matching distance, pre/during outcomes, pair-level DID. |
| `marts.campaign_matched_did` | Type A campaign | Matching counts, raw vs matched balance, DID point estimates. |
| `marts.campaign_matched_did_inference` | Type A campaign | Added by `build_outputs.py`: cluster-bootstrap 95% CIs. |
| `marts.segment_action_playbook` | Segment | Objective, actions, offer guidance, KPIs. |
| `audit.quality_checks` | Check | 14 automated reconciliation checks. |

## 4. Metric definitions

| Metric | Definition | Notes |
|---|---|---|
| Net sales | `SUM(sales_value)` | Source SALES_VALUE; treated as amount paid after discounts. No negative sales values exist in the data. |
| Discount amount | `-(retail_disc + coupon_disc + coupon_match_disc)` per line, summed | Source discount fields are negative or zero. |
| Gross sales | Net sales + discount amount | Used only for discount-depth denominator. |
| Overall discount depth | Discount amount / gross sales | 15.2% overall. |
| Promo line / promoted sales | Line with any of retail, coupon, or coupon-match discount < 0 | Broad “any discount” definition. Coupon-linked is narrower: coupon or coupon-match discount < 0. |
| Promo share (household) | Household promo net sales / household net sales | Used for promo bands (<40%, 40–<60%, ≥60%). |
| Recency days | 711 − last observed purchase day | Panel ends day 711. Lower is better. 1.1 days is the segment average for Champions. |
| Frequency | `COUNT(DISTINCT basket_id)` over full 102 weeks | Distinct shopping trips, not line items. |
| Monetary | Net sales over full 102 weeks | Revenue-based value, not profit. |
| RFM scores | R: `6 − NTILE(5)` ordered by recency days ascending; F and M: `NTILE(5)` ordered ascending by baskets/sales | Ties broken by household_key for deterministic output. Scores are within-panel relative, not absolute. |
| Segment rules | See `sql/31_rfm.sql` CASE expression | Ordered rules: Champions → High-Value At Risk → Recent Low-Frequency → Loyal Mainstay → Hibernating Low-Value → Mid-Value Developing. |
| Campaign exposure | One household × campaign target assignment | 7,208 exposures across 30 campaigns; 1,584 unique targeted households. |
| Exposure redemption rate | Exposures with ≥1 coupon redemption / exposures | 12.3% overall, 16.0% Type A. Not a person-level rate. |
| Repeat redeemer | Redeemed exposure with >1 redemption record | Type A 66.1% of redeemed exposures. |
| Clean Type A target | Targeted in campaign c and no other campaign overlapping pre-period through campaign end | Excludes overlap contamination. |
| Matched DID | Mean daily-sales change (during − pre 42 days) for matched targets minus matched controls | Normalises campaign lengths 41–56 days. |
| Incremental spend per matched target | DID daily × campaign length days | Estimate for matched sample, not whole targeted population. |
| Bootstrap CI | 2.5th/97.5th percentile over 5,000 resamples of matched control-household clusters | Accounts for control reuse; does not fix unmeasured confounding. |

## 5. Data-quality checks

`sql/90_quality_checks.sql` creates `audit.quality_checks`; `scripts/run_pipeline.py` fails if any actual differs from expected. Checks cover:

- transaction row count = 2,595,732 and distinct households = 2,500;
- no duplicate household × basket × product rows; no negative sales; no missing product dimension;
- 7,208 campaign target exposures; no redemption outside its campaign window; no redemption without target exposure;
- 2,500 RFM rows with assigned segments; RFM sales reconcile to raw transactions to the cent;
- matched pairs have unique target per campaign and non-null DID; all Type A campaigns have matches.

## 6. Known limitations

1. **Mature recruited panel, not a random customer base.** Most households first appear within the first ~20 weeks; no meaningful new-household inflow afterwards. Acquisition/retention curves over later months would be misleading. Recency is relative to day 711.
2. **Revenue, not profit.** No margins, cost-to-serve or acquisition cost; recommendations are revenue/engagement-oriented, not profit-optimal.
3. **Demographic coverage 32% (801/2,500).** Not used for broad claims; partial coverage could bias demographic conclusions.
4. **Broad promotion definition.** Promo sales includes everyday retail discounts; coupon-only sales are 1.58% of net sales. Department discount depth is descriptive and not margin.
5. **Campaign labels opaque.** TypeA/B/C is supplied by the source and not interpreted semantically; only observed behaviour is compared.
6. **Observational matching.** DID balances pre-period daily sales and trips; unobserved targeting criteria could still confound. Cluster bootstrap quantifies sampling uncertainty, not selection bias. Treat results as exploratory.
7. **Small campaigns.** Many Type B/C campaigns target <200 households; funnel rates are descriptive and not used for formal lift estimation.
