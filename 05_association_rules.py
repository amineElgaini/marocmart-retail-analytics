import os
from pathlib import Path

import pandas as pd
import psycopg2
from mlxtend.frequent_patterns import apriori, association_rules
from psycopg2.extras import execute_values

# ---------------------------------------------------------------------------
# 1. Configuration & DB Credentials (~/.kettle/kettle.properties)
# ---------------------------------------------------------------------------
MIN_SUPPORT = 0.02       # Itemset must appear in >= 2% of a cluster's receipts
MIN_CONFIDENCE = 0.30    # P(consequent | antecedent) >= 30%
MIN_LIFT = 1.0           # Positive association only (lift > 1)
MIN_LEVERAGE = 0.0       # Above random co-occurrence (leverage > 0)
TOP_N_PRINT = 10         # Top rules to print per cluster


def load_kettle_properties(path: Path) -> dict:
    props = {}
    if not path.exists():
        return props
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        props[k.strip()] = v.strip()
    return props


def get_db_connection():
    props = load_kettle_properties(Path.home() / ".kettle" / "kettle.properties")
    return psycopg2.connect(
        host=os.getenv("DB_HOST", props.get("DB_HOST", "localhost")),
        port=os.getenv("DB_PORT", props.get("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", props.get("DB_NAME", "marocmart")),
        user=os.getenv("DB_USER", props.get("DB_USER", "amine")),
        password=os.getenv("DB_PASSWORD", props.get("DB_PASSWORD", "")),
    )


# ---------------------------------------------------------------------------
# Phase 1 — Selection: Pull Receipt Lines Joined with Product & Cluster
# ---------------------------------------------------------------------------
BASKET_QUERY = """
SELECT
    c.cluster_id,
    c.cluster_label,
    f.receipt_id,
    p.product_name
FROM fact_sales f
JOIN dim_customer c ON c.customer_key = f.customer_key
JOIN dim_product  p ON p.product_key  = f.product_key
WHERE c.cluster_id IS NOT NULL
  AND LOWER(COALESCE(c.cluster_label, '')) <> 'anonymous'
  AND LOWER(COALESCE(c.customer_code, '')) <> 'anonymous'
  AND LOWER(COALESCE(c.customer_name, '')) <> 'anonymous';
"""


def main():
    print("Phase 1 (Selection): Loading receipt line items from PostgreSQL...")
    with get_db_connection() as conn:
        df = pd.read_sql_query(BASKET_QUERY, conn)

    print(f"   Loaded {len(df):,} line items across {df['cluster_id'].nunique()} clusters.")

    all_rules = []

    for (cluster_id, cluster_label), group in df.groupby(["cluster_id", "cluster_label"]):
        print(f"\n--- Cluster {cluster_id}: {cluster_label} ---")

        # -------------------------------------------------------------------
        # Phase 2 — Preprocessing: Build Binary Basket Matrix (receipt × product)
        # -------------------------------------------------------------------
        basket = (
            group.assign(present=1)
            .pivot_table(
                index="receipt_id",
                columns="product_name",
                values="present",
                aggfunc="max",
                fill_value=0,
            )
            .astype(bool)
        )
        print(f"   Baskets: {basket.shape[0]:,} receipts x {basket.shape[1]} products")

        # -------------------------------------------------------------------
        # Phase 3 — Transformation: Frequent Itemsets via Apriori
        # -------------------------------------------------------------------
        frequent_itemsets = apriori(
            basket,
            min_support=MIN_SUPPORT,
            use_colnames=True,
        )
        if frequent_itemsets.empty:
            print(f"   No frequent itemsets found at min_support={MIN_SUPPORT}.")
            continue

        print(f"   Frequent itemsets found: {len(frequent_itemsets)}")

        # -------------------------------------------------------------------
        # Phase 4 — Data Mining: Generate & Filter Association Rules
        # -------------------------------------------------------------------
        rules = association_rules(
            frequent_itemsets,
            num_itemsets=len(basket),
            metric="confidence",
            min_threshold=MIN_CONFIDENCE,
        )
        rules = rules[
            (rules["lift"] > MIN_LIFT) & (rules["leverage"] > MIN_LEVERAGE)
        ].sort_values(["lift", "confidence"], ascending=False)

        if rules.empty:
            print("   No rules passed lift > 1 and leverage > 0.")
            continue

        # -------------------------------------------------------------------
        # Phase 5 — Interpretation: Format Readable Strings
        # -------------------------------------------------------------------
        rules["cluster_id"] = int(cluster_id)
        rules["cluster_label"] = str(cluster_label)
        rules["antecedents"] = rules["antecedents"].apply(lambda s: ", ".join(sorted(s)))
        rules["consequents"] = rules["consequents"].apply(lambda s: ", ".join(sorted(s)))

        keep_cols = [
            "cluster_id",
            "cluster_label",
            "antecedents",
            "consequents",
            "support",
            "confidence",
            "lift",
            "leverage",
        ]
        cleaned = rules[keep_cols].copy()
        cleaned[["support", "confidence", "lift", "leverage"]] = cleaned[
            ["support", "confidence", "lift", "leverage"]
        ].round(4)

        all_rules.append(cleaned)
        print(f"   Valid rules kept: {len(cleaned)}")
        print(cleaned.head(TOP_N_PRINT).to_string(index=False))

    # -----------------------------------------------------------------------
    # Load Results into PostgreSQL (association_rules)
    # -----------------------------------------------------------------------
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE association_rules RESTART IDENTITY;")

            if all_rules:
                final_df = pd.concat(all_rules, ignore_index=True)
                rows = [
                    (
                        int(cluster_id),
                        str(cluster_label),
                        str(antecedents),
                        str(consequents),
                        float(support),
                        float(confidence),
                        float(lift),
                        float(leverage),
                    )
                    for (
                        cluster_id,
                        cluster_label,
                        antecedents,
                        consequents,
                        support,
                        confidence,
                        lift,
                        leverage,
                    ) in final_df.itertuples(index=False, name=None)
                ]

                print(f"\nLoading {len(rows)} rules into PostgreSQL table `association_rules`...")
                execute_values(
                    cur,
                    """
                    INSERT INTO association_rules (
                        cluster_id,
                        cluster_label,
                        antecedents,
                        consequents,
                        support,
                        confidence,
                        lift,
                        leverage
                    )
                    VALUES %s;
                    """,
                    rows,
                    page_size=1000,
                )
            else:
                print(
                    "\nNo rules generated across any cluster. "
                    "Try lowering MIN_SUPPORT or MIN_CONFIDENCE."
                )
        conn.commit()

    print("Done! `association_rules` is ready for Stage 6.")


if __name__ == "__main__":
    main()
