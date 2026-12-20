-- ============================================================
-- MarocMart Data Warehouse — Stage 3: OLAP Exploration
-- Target: PostgreSQL star schema (dim_store, dim_product, dim_time, fact_sales)
-- Run: psql -U <user> -d marocmart -f sql/03_olap_queries.sql
-- Note: dim_time.quarter is an integer (1..4), not a string ('Q1'..'Q4').
-- ============================================================

-- 1. Roll-Up (Store -> City -> Region)
-- Produces store rows, city subtotals, region subtotals, and a grand total.
SELECT
    COALESCE(s.region, 'ALL REGIONS')    AS region,
    COALESCE(s.city, 'ALL CITIES')       AS city,
    COALESCE(s.store_name, 'ALL STORES') AS store_name,
    SUM(f.total_amount)                  AS total_revenue,
    SUM(f.quantity_sold)                 AS total_units
FROM fact_sales f
JOIN dim_store s ON f.store_key = s.store_key
GROUP BY ROLLUP (s.region, s.city, s.store_name)
ORDER BY s.region NULLS LAST, s.city NULLS LAST, s.store_name NULLS LAST;

-- 2. Drill-Down (Year -> Quarter -> Month)
-- Breaks revenue down chronologically from year/quarter to individual months.
SELECT
    t.year,
    t.quarter,
    t.month,
    t.month_name,
    COUNT(DISTINCT f.receipt_id) AS total_receipts,
    SUM(f.total_amount)          AS total_revenue
FROM fact_sales f
JOIN dim_time t ON f.time_key = t.time_key
GROUP BY t.year, t.quarter, t.month, t.month_name
ORDER BY t.year, t.quarter, t.month;

-- 3. Slice (Single Dimension Filter)
-- Isolates Q2 sales across product categories.
SELECT
    p.category,
    SUM(f.quantity_sold) AS total_units,
    SUM(f.total_amount)  AS total_revenue
FROM fact_sales f
JOIN dim_time t    ON f.time_key = t.time_key
JOIN dim_product p ON f.product_key = p.product_key
WHERE t.quarter = 2
GROUP BY p.category
ORDER BY total_revenue DESC;

-- 4. Dice (Multiple Dimension Filters)
-- Weekend sales in Safi for the Dairy category.
SELECT
    s.city,
    p.category,
    p.product_name,
    SUM(f.quantity_sold) AS total_units,
    SUM(f.total_amount)  AS total_revenue
FROM fact_sales f
JOIN dim_store s   ON f.store_key = s.store_key
JOIN dim_product p ON f.product_key = p.product_key
JOIN dim_time t    ON f.time_key = t.time_key
WHERE s.city = 'Safi'
  AND p.category = 'Dairy'
  AND t.is_weekend = TRUE
GROUP BY s.city, p.category, p.product_name
ORDER BY total_revenue DESC;

-- 5. Pivot (Quarters as Columns)
-- Rotates quarterly revenue from rows into columns per city.
SELECT
    s.city,
    ROUND(SUM(f.total_amount) FILTER (WHERE t.quarter = 1), 2) AS q1_revenue,
    ROUND(SUM(f.total_amount) FILTER (WHERE t.quarter = 2), 2) AS q2_revenue,
    ROUND(SUM(f.total_amount) FILTER (WHERE t.quarter = 3), 2) AS q3_revenue,
    ROUND(SUM(f.total_amount) FILTER (WHERE t.quarter = 4), 2) AS q4_revenue,
    ROUND(SUM(f.total_amount), 2)                              AS yearly_total
FROM fact_sales f
JOIN dim_store s ON f.store_key = s.store_key
JOIN dim_time t  ON f.time_key = t.time_key
GROUP BY s.city
ORDER BY yearly_total DESC;
