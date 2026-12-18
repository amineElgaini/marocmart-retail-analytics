DROP TABLE IF EXISTS association_rules;
DROP TABLE IF EXISTS fact_sales;
DROP TABLE IF EXISTS dim_time;
DROP TABLE IF EXISTS dim_product;
DROP TABLE IF EXISTS dim_store;
DROP TABLE IF EXISTS dim_customer;

CREATE TABLE dim_time (
    time_key    SERIAL PRIMARY KEY,
    full_date   DATE,
    day_of_week VARCHAR(10),
    month       INT,
    month_name  VARCHAR(20),
    quarter     INT,
    year        INT,
    is_weekend  BOOLEAN
);

CREATE TABLE dim_product (
    product_key  SERIAL PRIMARY KEY,
    product_code VARCHAR(20),
    product_name VARCHAR(100),
    brand        VARCHAR(50),
    sub_category VARCHAR(50),
    category     VARCHAR(50)
);

CREATE TABLE dim_store (
    store_key      SERIAL PRIMARY KEY,
    store_code     VARCHAR(20),
    store_name     VARCHAR(100),
    city           VARCHAR(50),
    region         VARCHAR(50),
    store_size_sqm INT
);

CREATE TABLE dim_customer (
    customer_key      SERIAL PRIMARY KEY,
    customer_code     VARCHAR(20),
    customer_name     VARCHAR(100),
    gender            VARCHAR(10),
    age_group         VARCHAR(20),
    loyalty_tier      VARCHAR(10),
    preferred_payment VARCHAR(10),
    cluster_id        INT,
    cluster_label     VARCHAR(50)
);

CREATE TABLE fact_sales (
    sales_key     SERIAL PRIMARY KEY,
    receipt_id    VARCHAR(30),
    time_key      INT REFERENCES dim_time(time_key),
    product_key   INT REFERENCES dim_product(product_key),
    customer_key  INT REFERENCES dim_customer(customer_key),
    store_key     INT REFERENCES dim_store(store_key),
    quantity_sold INT,
    unit_price    NUMERIC(10,2),
    total_amount  NUMERIC(12,2)
);

CREATE TABLE association_rules (
    rule_id       SERIAL PRIMARY KEY,
    cluster_id    INT,
    cluster_label VARCHAR(50),
    antecedents   TEXT,
    consequents   TEXT,
    support       NUMERIC(8,6),
    confidence    NUMERIC(8,6),
    lift          NUMERIC(10,6),
    leverage      NUMERIC(10,6)
);
