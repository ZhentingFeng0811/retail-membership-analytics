-- Layer 2: intermediate
-- Cleaning, enrichment, business definitions and reusable household-level facts.

-- One row per transaction line, enriched with product hierarchy and discount flags.
CREATE OR REPLACE TABLE intermediate.transactions_enriched AS
SELECT
    t.household_key,
    t.basket_id,
    t.day,
    t.week_no,
    t.store_id,
    t.product_id,
    t.quantity,
    t.sales_value,
    p.department,
    p.commodity_desc,
    p.sub_commodity_desc,
    p.brand,
    -COALESCE(t.retail_disc, 0) AS retail_discount_amt,
    -COALESCE(t.coupon_disc, 0) AS coupon_discount_amt,
    -COALESCE(t.coupon_match_disc, 0) AS coupon_match_amt,
    -(COALESCE(t.retail_disc, 0) + COALESCE(t.coupon_disc, 0) + COALESCE(t.coupon_match_disc, 0)) AS total_discount_amt,
    t.sales_value
        - (COALESCE(t.retail_disc, 0) + COALESCE(t.coupon_disc, 0) + COALESCE(t.coupon_match_disc, 0)) AS gross_sales_value,
    CASE
        WHEN COALESCE(t.retail_disc, 0) < 0
          OR COALESCE(t.coupon_disc, 0) < 0
          OR COALESCE(t.coupon_match_disc, 0) < 0
        THEN 1 ELSE 0
    END AS is_promoted,
    CASE
        WHEN COALESCE(t.coupon_disc, 0) < 0 OR COALESCE(t.coupon_match_disc, 0) < 0
        THEN 1 ELSE 0
    END AS is_coupon_linked,
    CASE WHEN t.quantity > 0 THEN t.quantity ELSE 0 END AS positive_quantity
FROM staging.transactions t
LEFT JOIN staging.products p USING (product_id);

-- Basket / trip grain. A basket is a shopping trip by one household.
CREATE OR REPLACE TABLE intermediate.baskets AS
SELECT
    household_key,
    basket_id,
    MIN(day) AS day,
    ANY_VALUE(week_no) AS week_no,
    ANY_VALUE(store_id) AS store_id,
    COUNT(*) AS line_items,
    SUM(sales_value) AS basket_sales,
    SUM(total_discount_amt) AS discount_amt,
    SUM(CASE WHEN is_promoted = 1 THEN sales_value ELSE 0 END) AS promo_sales,
    MAX(is_coupon_linked) AS had_coupon
FROM intermediate.transactions_enriched
GROUP BY household_key, basket_id;

-- Household value, engagement and promotion-dependence facts.
CREATE OR REPLACE TABLE intermediate.household_profile AS
WITH agg AS (
    SELECT
        household_key,
        MIN(day) AS first_day,
        MAX(day) AS last_day,
        COUNT(DISTINCT day) AS shopping_days,
        COUNT(DISTINCT basket_id) AS baskets,
        COUNT(DISTINCT product_id) AS unique_products,
        COUNT(DISTINCT department) AS departments,
        COUNT(DISTINCT store_id) AS stores,
        SUM(sales_value) AS total_sales,
        SUM(total_discount_amt) AS discount_amt,
        SUM(gross_sales_value) AS gross_sales,
        SUM(CASE WHEN is_promoted = 1 THEN sales_value ELSE 0 END) AS promo_sales,
        SUM(CASE WHEN is_coupon_linked = 1 THEN sales_value ELSE 0 END) AS coupon_linked_sales
    FROM intermediate.transactions_enriched
    GROUP BY household_key
)
SELECT
    household_key,
    first_day,
    last_day,
     711 - last_day AS recency_days,
    last_day - first_day AS tenure_days,
    shopping_days,
    baskets,
    unique_products,
    departments,
    stores,
    ROUND(total_sales, 2) AS total_sales,
    ROUND(baskets / NULLIF(tenure_days, 0), 4) AS trips_per_day,
    ROUND(total_sales / NULLIF(baskets, 0), 2) AS avg_basket_value,
    ROUND(discount_amt, 2) AS discount_amt,
    ROUND(gross_sales, 2) AS gross_sales,
    ROUND(promo_sales, 2) AS promo_sales,
    ROUND(coupon_linked_sales, 2) AS coupon_linked_sales,
    ROUND(promo_sales / NULLIF(total_sales, 0), 4) AS promo_share,
    ROUND(discount_amt / NULLIF(gross_sales, 0), 4) AS discount_depth,
    ROUND(coupon_linked_sales / NULLIF(total_sales, 0), 4) AS coupon_linked_share
FROM agg;

-- Campaign redemptions aggregated to the household x campaign exposure grain.
CREATE OR REPLACE TABLE intermediate.campaign_redemptions AS
SELECT
    campaign,
    household_key,
    COUNT(*) AS redemption_rows,
    COUNT(DISTINCT coupon_upc) AS distinct_coupons_redeemed,
    MIN(day) AS first_redemption_day,
    MAX(day) AS last_redemption_day
FROM staging.coupon_redemptions
GROUP BY campaign, household_key;

-- One row per household-campaign target exposure, with observed redemption behaviour.
CREATE OR REPLACE TABLE intermediate.campaign_exposures AS
SELECT
    d.description,
    d.campaign,
    d.start_day,
    d.end_day,
    d.end_day - d.start_day + 1 AS campaign_days,
    ct.household_key,
    COALESCE(r.redemption_rows, 0) AS redemption_rows,
    COALESCE(r.distinct_coupons_redeemed, 0) AS distinct_coupons_redeemed,
    r.first_redemption_day,
    r.last_redemption_day,
    CASE WHEN r.redemption_rows > 0 THEN 1 ELSE 0 END AS redeemed_any,
    CASE WHEN r.redemption_rows > 1 THEN 1 ELSE 0 END AS repeat_redeemer
FROM staging.campaigns d
JOIN staging.campaign_targets ct USING (campaign)
LEFT JOIN intermediate.campaign_redemptions r
  ON r.campaign = ct.campaign AND r.household_key = ct.household_key;

-- Type A campaigns are the large, broad-reach campaigns used for the matched lift study.
CREATE OR REPLACE TABLE intermediate.campaign_windows AS
SELECT
    campaign,
    description,
    start_day,
    end_day,
    end_day - start_day + 1 AS campaign_days,
    start_day - 42 AS pre_start_day,
    start_day - 1 AS pre_end_day
FROM staging.campaigns
WHERE description = 'TypeA';
