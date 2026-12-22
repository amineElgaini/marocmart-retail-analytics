# MarocMart BI & Data Mining Project

An end-to-end, portable retail Data Warehousing, ETL, OLAP, and Data Mining pipeline for **MarocMart**—a multi-branch Moroccan supermarket chain operating across **Safi**, **Marrakech**, and **Casablanca** (~25,000 receipt lines).

Built to combine three core analytics workflows into one automated pipeline:
1. **Data Warehousing & OLAP** (Pentaho PDI + PostgreSQL Star Schema)
2. **Unsupervised Clustering** (Z-score, Gower, K-Means, PAM, CAH)
3. **Market Basket Analysis** (5-Phase KDD + Apriori per cluster)

---

## Pipeline Architecture

```txt
Raw Files (3 city CSVs + products.xlsx + stores.json)
  ──▶ Pentaho PDI (marocmart_etl.kjb via kitchen.sh / cron)
        ──▶ PostgreSQL (Star Schema + association_rules)
              ──▶ SQL OLAP (Roll-Up, Drill-Down, Slice, Dice, Pivot)
                    ──▶ Python Clustering (Z-score, Gower, K-Means, PAM, CAH)
                          ──▶ Python Apriori (5-Phase KDD per Cluster)
                                ──▶ BI Dashboard (Power BI / Metabase / Superset)
```

---

## Tech Stack

- **ETL & Orchestration:** Pentaho Data Integration (PDI CE `11.0.0.2-294` — Spoon & `kitchen.sh`), Linux `cron`
- **Data Warehouse (ROLAP):** PostgreSQL 15+
- **Analytics & Data Mining:** Python (`pandas`, `numpy`, `psycopg2-binary`, `scikit-learn`, `scipy`, `matplotlib`, `mlxtend`)
- **BI Visualization:** Power BI Service

---

## Project Structure

```txt
marocmart/
├── sql/
│   ├── 01_create_dw.sql          # Star schema DDL + unique index
│   └── 03_olap_queries.sql       # OLAP queries (Roll-Up, Drill-Down, Slice, Dice, Pivot)
├── 04_customer_clustering.py     # Z-score, Gower, K-Means, PAM, CAH + DB write-back
├── 05_association_rules.py       # 5-phase KDD + Apriori per customer cluster
├── requirements.txt              # Python dependencies
├── plots/                        # Generated clustering charts
├── scripts/
│   ├── gen_stores.py             # Generates data/stores.json
│   ├── gen_products.py           # Generates data/products.xlsx
│   └── gen_sales.py              # Generates the three city sales CSVs
├── etl/
│   ├── marocmart_etl.kjb         # Master ETL job (chains all loads + CSV archiving)
│   ├── load_stores_products.ktr  # Loads dim_store & dim_product
│   ├── load_customers_time.ktr   # Loads dim_customer & dim_time
│   └── load_fact_sales.ktr       # Cleans, looks up FKs, upserts fact_sales
└── data/
    ├── stores.json               # 6 branches (2 per city)
    ├── products.xlsx             # 40 products with category hierarchy
    ├── incoming/                 # Drop daily sales_*.csv files here
    └── archive/                  # Processed CSVs are moved here automatically
```

---

## Data Warehouse Schema (Star Schema)

| Table | Role | Description |
| --- | --- | --- |
| `fact_sales` | Fact | One row per product line item on a receipt (`quantity_sold`, `unit_price`, `total_amount`) |
| `dim_time` | Dimension | `Day → Month → Quarter → Year` + `is_weekend` *(365 rows)* |
| `dim_product` | Dimension | `Product → Sub-Category → Category` *(40 rows)* |
| `dim_store` | Dimension | `Store → City → Region` *(6 rows)* |
| `dim_customer` | Dimension | Customer attributes + `cluster_id` / `cluster_label` *(825 rows incl. `Anonymous`)* |
| `association_rules` | ML Output | Stores Apriori rules mined per customer cluster |

**Idempotency:** `load_fact_sales.ktr` uses `Insert / update` (upsert) backed by a unique index so re-running the pipeline never creates duplicate rows:

```sql
CREATE UNIQUE INDEX IF NOT EXISTS idx_fact_sales_biz_key
ON fact_sales (receipt_id, store_key, product_key);
```

---

## Setup & Portability Guide

All internal paths in `.kjb` and `.ktr` files use `${Internal.Entry.Current.Directory}`, and database credentials are externalized via Pentaho variables—no hardcoded paths or passwords are committed to this repository.

### 1. Prerequisites
- **Java 11+**
- **Pentaho Data Integration (PDI / Kettle)**
- **PostgreSQL 15+**
- **PostgreSQL JDBC Driver** placed inside your Pentaho `data-integration/lib/` folder

### 2. Generate Raw Data (Fresh Clone)
The `data/` directory is ignored by Git, so regenerate it from the repository root:

```bash
python3 scripts/gen_stores.py
python3 scripts/gen_products.py
python3 scripts/gen_sales.py
```

`gen_products.py` writes `data/products.xlsx` and requires `openpyxl`. Install the Python dependencies with:

```bash
pip install -r requirements.txt
```

### 3. Create the Database Schema
Create a PostgreSQL database named `marocmart` and run:

```bash
psql -U postgres -d marocmart -f sql/01_create_dw.sql
```

### 4. Configure Database Credentials
Create or edit `~/.kettle/kettle.properties` on your machine:

```properties
DB_HOST=localhost
DB_PORT=5432
DB_NAME=marocmart
DB_USER=postgres
DB_PASSWORD=your_password_here
```

Both Spoon and `kitchen.sh` load these variables automatically.

Then create a **shared PostgreSQL connection named `marocmart_dw`** in Spoon using the same variables:

| Connection field | Value |
| --- | --- |
| Host | `${DB_HOST}` |
| Port | `${DB_PORT}` |
| Database | `${DB_NAME}` |
| User | `${DB_USER}` |
| Password | `${DB_PASSWORD}` |

The shared connection name remains `marocmart_dw`, while `DB_NAME` points to the actual `marocmart` database.

---

## Running the Pipeline

### Run Manually (Headless)
```bash
/path/to/data-integration/kitchen.sh \
  -file=/path/to/marocmart/etl/marocmart_etl.kjb \
  -level=Basic
```

Processed `sales*.csv` files in `data/incoming/` are automatically moved to `data/archive/` after `fact_sales` loads successfully.

### Schedule Daily via `cron` (Optional)
Open `crontab -e` and add:

```cron
0 2 * * * /path/to/data-integration/kitchen.sh -file=/path/to/marocmart/etl/marocmart_etl.kjb -level=Basic >> /path/to/marocmart/etl.log 2>&1
```

### Run OLAP Queries
```bash
psql -U postgres -d marocmart -f sql/03_olap_queries.sql
```

### Run Customer Clustering
```bash
python3 04_customer_clustering.py
```

The script reads customer features from PostgreSQL, computes K-Means, PAM (Gower), and CAH (Ward) clusters, saves charts to `plots/`, and writes `cluster_id` / `cluster_label` back to `dim_customer`.

### Run Association Rules
```bash
pip install -r requirements.txt
python3 05_association_rules.py
```

The script applies the 5-phase KDD workflow and Apriori per customer cluster, then replaces the contents of `association_rules` with the filtered rules.

---

## 📊 Power BI Dashboard (`MarocMart_BI_Dashboard`)

Built in **Power BI Service** (web-based Fabric-free workspace) by connecting directly to the exported star-schema workbook ([`exports/marocmart_powerbi.xlsx`](exports/marocmart_powerbi.xlsx)) via its raw GitHub URL—bypassing OneDrive/SharePoint upload limits. The semantic model combines **`sales_flat`** (25,011 sales records) and **`association_rules`** (2,674 market-basket rules) across three interactive pages:

### 1. OLAP Explorer

![OLAP Explorer](assets/bi_olap.png)

- **Visuals:** KPI cards (**756.62K** Total Revenue, **43K** Units Sold, **4.237K** Distinct Receipts), `city` and `category` slicers, a chronological **Revenue Over Time** line chart with `Year → Quarter → Month` drill-down, and a **City × Category** clustered bar chart.
- **Key Findings:** Sales across **Casablanca**, **Marrakech**, and **Safi** stay broadly balanced across categories, with Safi alone contributing **238.95K** in revenue (**14K** units). Monthly revenue across 2025 dips in Q1 (month 3) and mid-year (month 7) before peaking in October (month 10, just above 70K).

### 2. Customer Clusters

![Customer Clusters](assets/bi_clusters.png)

- **Visuals:** **Revenue Share by Cluster** donut chart, **Distinct Customers by Cluster** column chart, **Cluster × City** 100% stacked bar chart, and a **Cluster Profile** summary table (distinct customers, distinct receipts, total revenue, and units sold).
- **Key Findings:** Segments customers into four active profiles—**VIP / High-Value**, **Regular Loyal**, **Moderate Occasional**, and **Low-Spend / At-Risk** (plus **Anonymous**)—allowing direct comparison of each segment's revenue contribution and store-level mix across cities.

### 3. Association Rules

![Association Rules](assets/bi_rules.png)

- **Visuals:** `cluster_label` slicer, **Total Rules** KPI card (**2.674K** rules), **Support vs. Confidence** scatter plot (one bubble per `rule_id`, sized by `lift`, colored by cluster, with `antecedents`/`consequents` hover tooltips), and a **Top Association Rules** table sorted by `lift`.
- **Key Findings:** Surfaces segment-specific cross-sell opportunities at a glance—such as breakfast pairings (`Baguette`, `Butter 250g`, `Coffee 250g`), cooking bundles (`Minced Beef 1kg`, `Pasta 500g`, `Tomatoes 1kg`), and household essentials (`Dish Soap`, `Toilet Paper x6`, `Laundry Powder`).

> **Data Source:** `https://raw.githubusercontent.com/amineElgaini/marocmart-retail-analytics/main/exports/marocmart_powerbi.xlsx` (synthetic retail dataset; connected anonymously via **Link to file**).

---

## Project Progress

- [x] **Stage 1 — Raw Data & Schema:** Multi-source messy datasets generated; PostgreSQL star schema deployed.
- [x] **Stage 2 — ETL, Portability & Automation:** Pentaho `.ktr`/`.kjb` pipeline with upsert logic, relative paths, automatic CSV archiving, `kettle.properties` variables, and verified headless `kitchen.sh` execution.
- [x] **Stage 3 — OLAP Exploration:** Verify Roll-Up, Drill-Down, Slice, Dice, and Pivot SQL queries.
- [x] **Stage 4 — Customer & Store Clustering:** Z-score, Gower similarity, K-Means (Elbow), PAM, and CAH (Ward's Dendrogram).
- [x] **Stage 5 — Association Rules:** 5-phase KDD + Apriori per cluster saved to `association_rules`.
- [x] **Stage 6 — BI Dashboard:** 3-page dashboard (OLAP Explorer, Clusters, Market Basket Rules).
