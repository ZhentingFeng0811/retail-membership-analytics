-- Matched difference-in-differences for broad-reach Type A campaigns.
--
-- Why matching is needed:
--   In the raw data, targeted households are much larger spenders than non-targeted
--   households. A naive target-vs-non-target comparison therefore overstates campaign impact.
--
-- Design:
--   Treatment  : household targeted in Type A campaign c, with no other campaign overlapping
--                the 42-day pre-period through the end of campaign c.
--   Control    : household not targeted in c and with no other overlapping campaign exposure.
--   Outcome    : average daily net sales during the campaign minus average daily net sales
--                in the 42 days immediately before the campaign (normalises 41-56 day campaigns).
--   Matching   : 1:1 nearest neighbour with replacement on log(1 + pre-period daily sales)
--                and pre-period daily trip frequency; caliper = 0.5 control SD.
--   Estimator  : ATT-style DID = mean(target change) - mean(matched control change).
--
-- This is still an observational design: matching only balances observed pre-period behaviour.

CREATE OR REPLACE TABLE intermediate.campaign_matching_pool AS
WITH target_flags AS (
    SELECT DISTINCT campaign, household_key
    FROM staging.campaign_targets
),
other_exposed AS (
    SELECT DISTINCT
        w.campaign,
        o.household_key
    FROM intermediate.campaign_windows w
    JOIN staging.campaign_targets o
      ON o.campaign <> w.campaign
    JOIN staging.campaigns d
      ON d.campaign = o.campaign
    WHERE d.end_day >= w.pre_start_day
      AND d.start_day <= w.end_day
),
txn_agg AS (
    SELECT
        w.campaign,
        t.household_key,
        SUM(CASE WHEN t.day BETWEEN w.pre_start_day AND w.pre_end_day THEN t.sales_value ELSE 0 END) AS pre_sales,
        COUNT(DISTINCT CASE WHEN t.day BETWEEN w.pre_start_day AND w.pre_end_day THEN t.basket_id END) AS pre_trips,
        SUM(CASE WHEN t.day BETWEEN w.start_day AND w.end_day THEN t.sales_value ELSE 0 END) AS during_sales,
        COUNT(DISTINCT CASE WHEN t.day BETWEEN w.start_day AND w.end_day THEN t.basket_id END) AS during_trips
    FROM intermediate.campaign_windows w
    JOIN staging.transactions t
      ON t.day BETWEEN w.pre_start_day AND w.end_day
    GROUP BY w.campaign, t.household_key
),
households AS (
    SELECT DISTINCT household_key FROM staging.transactions
),
pool AS (
    SELECT
        w.campaign,
        h.household_key,
        CASE WHEN tf.household_key IS NOT NULL THEN 1 ELSE 0 END AS is_target,
        CASE WHEN oe.household_key IS NOT NULL THEN 1 ELSE 0 END AS has_other_exposure,
        COALESCE(a.pre_sales, 0) AS pre_sales,
        COALESCE(a.pre_trips, 0) AS pre_trips,
        COALESCE(a.during_sales, 0) AS during_sales,
        COALESCE(a.during_trips, 0) AS during_trips
    FROM intermediate.campaign_windows w
    CROSS JOIN households h
    LEFT JOIN txn_agg a
      ON a.campaign = w.campaign AND a.household_key = h.household_key
    LEFT JOIN target_flags tf
      ON tf.campaign = w.campaign AND tf.household_key = h.household_key
    LEFT JOIN other_exposed oe
      ON oe.campaign = w.campaign AND oe.household_key = h.household_key
)
SELECT *
FROM pool
WHERE has_other_exposure = 0;

CREATE OR REPLACE TABLE marts.campaign_matching_pairs AS
WITH base AS (
    SELECT
        p.campaign,
        w.description,
        w.start_day,
        w.end_day,
        w.campaign_days,
        p.household_key AS source_household_key,
        p.is_target,
        p.pre_sales,
        p.pre_trips,
        p.during_sales,
        p.during_trips,
        p.pre_sales / 42.0 AS pre_daily,
        p.during_sales / w.campaign_days AS during_daily,
        p.pre_trips / 42.0 AS pre_trip_rate,
        LN(1.0 + p.pre_sales / 42.0) AS log_pre_daily
    FROM intermediate.campaign_matching_pool p
    JOIN intermediate.campaign_windows w USING (campaign)
    WHERE p.pre_sales > 0
),
standardised AS (
    SELECT
        *,
        AVG(CASE WHEN is_target = 0 THEN log_pre_daily END) OVER (PARTITION BY campaign) AS control_mean_log,
        STDDEV_POP(CASE WHEN is_target = 0 THEN log_pre_daily END) OVER (PARTITION BY campaign) AS control_sd_log,
        AVG(CASE WHEN is_target = 0 THEN pre_trip_rate END) OVER (PARTITION BY campaign) AS control_mean_trip,
        STDDEV_POP(CASE WHEN is_target = 0 THEN pre_trip_rate END) OVER (PARTITION BY campaign) AS control_sd_trip
    FROM base
),
z AS (
    SELECT
        *,
        (log_pre_daily - control_mean_log) / NULLIF(control_sd_log, 0) AS z_log,
        (pre_trip_rate - control_mean_trip) / NULLIF(control_sd_trip, 0) AS z_trip
    FROM standardised
),
targets AS (
    SELECT * FROM z WHERE is_target = 1
),
controls AS (
    SELECT * FROM z WHERE is_target = 0
),
distances AS (
    SELECT
        t.campaign,
        t.description,
        t.start_day,
        t.end_day,
        t.campaign_days,
        t.source_household_key AS target_household_key,
        c.source_household_key AS control_household_key,
        POWER(t.z_log - c.z_log, 2) + POWER(t.z_trip - c.z_trip, 2) AS squared_distance,
        t.pre_sales AS target_pre_sales,
        t.during_sales AS target_during_sales,
        t.pre_daily AS target_pre_daily,
        t.during_daily AS target_during_daily,
        t.pre_trips AS target_pre_trips,
        t.during_trips AS target_during_trips,
        c.pre_sales AS control_pre_sales,
        c.during_sales AS control_during_sales,
        c.pre_daily AS control_pre_daily,
        c.during_daily AS control_during_daily,
        c.pre_trips AS control_pre_trips,
        c.during_trips AS control_during_trips
    FROM targets t
    JOIN controls c ON c.campaign = t.campaign
),
nearest AS (
    SELECT
        *,
        SQRT(squared_distance) AS match_distance
    FROM distances
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY campaign, target_household_key
        ORDER BY squared_distance ASC, control_household_key ASC
    ) = 1
)
SELECT
    campaign,
    description,
    start_day,
    end_day,
    campaign_days,
    target_household_key,
    control_household_key,
    target_pre_sales,
    target_during_sales,
    target_pre_daily,
    target_during_daily,
    target_pre_trips,
    target_during_trips,
    control_pre_sales,
    control_during_sales,
    control_pre_daily,
    control_during_daily,
    control_pre_trips,
    control_during_trips,
    match_distance,
    target_during_daily - target_pre_daily AS target_change_daily,
    control_during_daily - control_pre_daily AS control_change_daily,
    (target_during_daily - target_pre_daily) - (control_during_daily - control_pre_daily) AS did_daily
FROM nearest
WHERE match_distance <= 0.5;

CREATE OR REPLACE TABLE marts.campaign_matched_did AS
WITH target_counts AS (
    SELECT campaign, COUNT(*) AS targeted_households, SUM(redeemed_any) AS redeemed_households
    FROM intermediate.campaign_exposures
    GROUP BY campaign
),
pool_counts AS (
    SELECT
        campaign,
        COUNT(*) FILTER (WHERE is_target = 1) AS clean_targets,
        COUNT(*) FILTER (WHERE is_target = 0) AS clean_controls,
        COUNT(*) FILTER (WHERE is_target = 1 AND pre_sales > 0) AS eligible_targets,
        COUNT(*) FILTER (WHERE is_target = 0 AND pre_sales > 0) AS eligible_controls,
        AVG(CASE WHEN is_target = 1 THEN pre_sales END) AS raw_clean_target_pre_sales_42d,
        AVG(CASE WHEN is_target = 0 THEN pre_sales END) AS raw_clean_control_pre_sales_42d
    FROM intermediate.campaign_matching_pool
    GROUP BY campaign
),
pair_stats AS (
    SELECT
        campaign,
        COUNT(*) AS matched_pairs,
        COUNT(DISTINCT control_household_key) AS unique_controls_used,
        AVG(match_distance) AS avg_match_distance,
        AVG(target_pre_daily) AS matched_target_pre_daily,
        AVG(control_pre_daily) AS matched_control_pre_daily,
        AVG(target_during_daily) AS matched_target_during_daily,
        AVG(control_during_daily) AS matched_control_during_daily,
        AVG(target_change_daily) AS target_change_daily,
        AVG(control_change_daily) AS control_change_daily,
        AVG(did_daily) AS did_daily
    FROM marts.campaign_matching_pairs
    GROUP BY campaign
)
SELECT
    c.campaign,
    c.description,
    c.start_day,
    c.end_day,
    w.campaign_days,
    t.targeted_households,
    t.redeemed_households,
    p.clean_targets,
    p.clean_controls,
    p.eligible_targets,
    p.eligible_controls,
    ps.matched_pairs,
    ps.unique_controls_used,
    ROUND(ps.avg_match_distance, 3) AS avg_match_distance,
    ROUND(p.raw_clean_target_pre_sales_42d, 1) AS raw_clean_target_pre_sales_42d,
    ROUND(p.raw_clean_control_pre_sales_42d, 1) AS raw_clean_control_pre_sales_42d,
    ROUND(ps.matched_target_pre_daily, 3) AS matched_target_pre_daily,
    ROUND(ps.matched_control_pre_daily, 3) AS matched_control_pre_daily,
    ROUND(ps.matched_target_during_daily, 3) AS matched_target_during_daily,
    ROUND(ps.matched_control_during_daily, 3) AS matched_control_during_daily,
    ROUND(ps.target_change_daily, 3) AS target_change_daily,
    ROUND(ps.control_change_daily, 3) AS control_change_daily,
    ROUND(ps.did_daily, 3) AS did_daily,
    ROUND(ps.did_daily * w.campaign_days, 2) AS incremental_spend_per_matched_target,
    ROUND(100.0 * ps.did_daily / NULLIF(ps.matched_target_pre_daily, 0), 1) AS did_pct_of_matched_pre_daily_spend
FROM intermediate.campaign_windows c
JOIN target_counts t USING (campaign)
JOIN pool_counts p USING (campaign)
JOIN pair_stats ps USING (campaign)
JOIN (SELECT campaign, ANY_VALUE(campaign_days) AS campaign_days FROM intermediate.campaign_windows GROUP BY campaign) w
  ON w.campaign = c.campaign
ORDER BY c.start_day;
