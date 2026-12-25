-- Layer 1: staging
-- Raw CSV columns are renamed to snake_case. No business rules are applied here.

CREATE OR REPLACE TABLE staging.transactions AS
SELECT
    household_key,
    basket_id,
    day,
    product_id,
    quantity,
    sales_value,
    store_id,
    retail_disc,
    trans_time,
    week_no,
    coupon_disc,
    coupon_match_disc
FROM read_csv_auto('data/raw/transaction_data.csv', header = true, sample_size = 20000);

CREATE OR REPLACE TABLE staging.products AS
SELECT
    product_id,
    manufacturer,
    department,
    brand,
    commodity_desc,
    sub_commodity_desc,
    curr_size_of_product
FROM read_csv_auto('data/raw/product.csv', header = true, sample_size = 20000);

CREATE OR REPLACE TABLE staging.campaigns AS
SELECT
    description,
    campaign,
    start_day,
    end_day
FROM read_csv_auto('data/raw/campaign_desc.csv', header = true);

CREATE OR REPLACE TABLE staging.campaign_targets AS
SELECT
    description,
    household_key,
    campaign
FROM read_csv_auto('data/raw/campaign_table.csv', header = true);

CREATE OR REPLACE TABLE staging.coupons AS
SELECT
    coupon_upc,
    product_id,
    campaign
FROM read_csv_auto('data/raw/coupon.csv', header = true, sample_size = 20000);

CREATE OR REPLACE TABLE staging.coupon_redemptions AS
SELECT
    household_key,
    day,
    coupon_upc,
    campaign
FROM read_csv_auto('data/raw/coupon_redempt.csv', header = true);

CREATE OR REPLACE TABLE staging.household_demographics AS
SELECT
    age_desc,
    marital_status_code,
    income_desc,
    homeowner_desc,
    hh_comp_desc,
    household_size_desc,
    kid_category_desc,
    household_key
FROM read_csv_auto('data/raw/hh_demographic.csv', header = true);
