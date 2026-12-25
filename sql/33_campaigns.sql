-- Coupon campaign engagement funnel.
-- Unit of analysis for the funnel is a household x campaign target exposure.
-- Redemption = at least one coupon redemption by that household in that campaign.

CREATE OR REPLACE TABLE marts.campaign_performance AS
WITH coupon_counts AS (
    SELECT campaign, COUNT(DISTINCT coupon_upc) AS distinct_coupons_redeemed
    FROM staging.coupon_redemptions
    GROUP BY campaign
)
SELECT
    e.description,
    e.campaign,
    e.start_day,
    e.end_day,
    e.campaign_days,
    COUNT(DISTINCT e.household_key) AS targeted_households,
    SUM(e.redeemed_any) AS redeemed_households,
    ROUND(100.0 * SUM(e.redeemed_any) / COUNT(DISTINCT e.household_key), 1) AS redemption_rate_pct,
    SUM(e.redemption_rows) AS total_redemptions,
    ROUND(SUM(e.redemption_rows) / NULLIF(SUM(e.redeemed_any), 0), 2) AS redemptions_per_redeemer,
    ROUND(100.0 * SUM(e.repeat_redeemer) / NULLIF(SUM(e.redeemed_any), 0), 1) AS repeat_redeemer_share_pct,
    COALESCE(MAX(cc.distinct_coupons_redeemed), 0) AS distinct_coupons_redeemed
FROM intermediate.campaign_exposures e
LEFT JOIN coupon_counts cc USING (campaign)
GROUP BY e.description, e.campaign, e.start_day, e.end_day, e.campaign_days;

CREATE OR REPLACE TABLE marts.campaign_type_funnel AS
WITH base AS (
    SELECT
        description,
        COUNT(*) AS exposures,
        COUNT(DISTINCT household_key) AS unique_targeted_households,
        SUM(redeemed_any) AS redeemed_exposures,
        SUM(repeat_redeemer) AS repeat_redeemer_exposures,
        SUM(redemption_rows) AS total_redemptions,
        COUNT(DISTINCT campaign) AS campaigns
    FROM intermediate.campaign_exposures
    GROUP BY description
),
overall AS (
    SELECT
        'All types' AS description,
        COUNT(*) AS exposures,
        COUNT(DISTINCT household_key) AS unique_targeted_households,
        SUM(redeemed_any) AS redeemed_exposures,
        SUM(repeat_redeemer) AS repeat_redeemer_exposures,
        SUM(redemption_rows) AS total_redemptions,
        COUNT(DISTINCT campaign) AS campaigns
    FROM intermediate.campaign_exposures
),
combined AS (
    SELECT * FROM base
    UNION ALL
    SELECT * FROM overall
)
SELECT
    description AS campaign_type,
    campaigns,
    exposures,
    unique_targeted_households,
    redeemed_exposures,
    repeat_redeemer_exposures,
    total_redemptions,
    ROUND(100.0 * redeemed_exposures / exposures, 1) AS exposure_redemption_rate_pct,
    ROUND(100.0 * repeat_redeemer_exposures / NULLIF(redeemed_exposures, 0), 1) AS repeat_share_of_redeemers_pct,
    ROUND(total_redemptions / NULLIF(redeemed_exposures, 0), 2) AS redemptions_per_redeeming_exposure
FROM combined;

-- Targeting is strongly related to historical value: useful context before reading any lift.
CREATE OR REPLACE TABLE marts.targeting_value_bias AS
WITH ever_targeted AS (
    SELECT DISTINCT household_key FROM intermediate.campaign_exposures
)
SELECT
    CASE WHEN e.household_key IS NOT NULL THEN 'Ever targeted' ELSE 'Never targeted' END AS targeting_group,
    COUNT(*) AS households,
    ROUND(AVG(p.total_sales), 2) AS avg_historical_sales,
    ROUND(MEDIAN(p.total_sales), 2) AS median_historical_sales,
    ROUND(AVG(p.baskets), 1) AS avg_baskets,
    ROUND(AVG(p.promo_share) * 100, 1) AS avg_promo_share_pct
FROM intermediate.household_profile p
LEFT JOIN ever_targeted e USING (household_key)
GROUP BY 1;
