-- RFM segmentation
-- Recency: 711 - last observed purchase day (lower is better)
-- Frequency: distinct shopping baskets over the 102-week observation window
-- Monetary: net sales value over the same window
-- Scores are quintiles from 1 (weakest) to 5 (strongest) within this 2,500-household panel.

CREATE OR REPLACE TABLE marts.household_rfm AS
WITH scored AS (
    SELECT
        p.*,
        6 - NTILE(5) OVER (ORDER BY recency_days ASC, household_key ASC) AS r_score,
        NTILE(5) OVER (ORDER BY baskets ASC, household_key ASC) AS f_score,
        NTILE(5) OVER (ORDER BY total_sales ASC, household_key ASC) AS m_score
    FROM intermediate.household_profile p
)
SELECT
    *,
    CAST(r_score AS VARCHAR) || '-' || CAST(f_score AS VARCHAR) || '-' || CAST(m_score AS VARCHAR) AS rfm_cell,
    CASE
        WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4 THEN 'Champions'
        WHEN m_score >= 4 AND r_score <= 2 THEN 'High-Value At Risk'
        WHEN r_score >= 4 AND f_score <= 2 THEN 'Recent Low-Frequency'
        WHEN r_score >= 3 AND f_score >= 3 THEN 'Loyal Mainstay'
        WHEN r_score <= 2 AND m_score <= 2 THEN 'Hibernating Low-Value'
        ELSE 'Mid-Value Developing'
    END AS segment
FROM scored;

CREATE OR REPLACE TABLE marts.rfm_segment_summary AS
SELECT
    segment,
    COUNT(*) AS households,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS household_share_pct,
    ROUND(SUM(total_sales), 2) AS total_sales,
    ROUND(100.0 * SUM(total_sales) / SUM(SUM(total_sales)) OVER (), 1) AS sales_share_pct,
    ROUND(AVG(total_sales), 2) AS avg_household_sales,
    ROUND(AVG(baskets), 1) AS avg_baskets,
    ROUND(AVG(avg_basket_value), 2) AS avg_basket_value,
    ROUND(AVG(recency_days), 1) AS avg_recency_days,
    ROUND(AVG(r_score), 2) AS avg_r_score,
    ROUND(AVG(f_score), 2) AS avg_f_score,
    ROUND(AVG(m_score), 2) AS avg_m_score,
    ROUND(100.0 * AVG(promo_share), 1) AS avg_promo_share_pct,
    ROUND(100.0 * AVG(discount_depth), 1) AS avg_discount_depth_pct
FROM marts.household_rfm
GROUP BY segment;

-- Category mix by segment: useful for differentiated CRM content and cross-sell.
CREATE OR REPLACE TABLE marts.segment_department_mix AS
WITH agg AS (
    SELECT
        r.segment,
        t.department,
        SUM(t.sales_value) AS sales,
        COUNT(DISTINCT t.household_key) AS buying_households
    FROM intermediate.transactions_enriched t
    JOIN marts.household_rfm r USING (household_key)
    WHERE t.department IS NOT NULL
    GROUP BY r.segment, t.department
)
SELECT
    segment,
    department,
    ROUND(sales, 2) AS sales,
    buying_households,
    ROUND(100.0 * sales / SUM(sales) OVER (PARTITION BY segment), 2) AS segment_sales_share_pct,
    RANK() OVER (PARTITION BY segment ORDER BY sales DESC) AS sales_rank_in_segment
FROM agg;
