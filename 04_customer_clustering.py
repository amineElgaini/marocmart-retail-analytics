import os
from pathlib import Path
import numpy as np
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
import matplotlib.pyplot as plt
from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from scipy.cluster.hierarchy import linkage, dendrogram, fcluster

# ---------------------------------------------------------------------------
# 1. Configuration & DB Credentials (~/.kettle/kettle.properties)
# ---------------------------------------------------------------------------
OUTPUT_DIR = Path.home() / "Desktop" / "marocmart" / "plots"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

K_SELECTED = 4        # Adjust after inspecting the Elbow & Dendrogram plots
RANDOM_STATE = 42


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
# 2. Extract Customer Features from PostgreSQL (excluding Anonymous)
# ---------------------------------------------------------------------------
CUSTOMER_QUERY = """
SELECT
    c.customer_key,
    c.customer_code,
    c.gender,
    c.age_group,
    c.loyalty_tier,
    c.preferred_payment,
    COUNT(DISTINCT f.receipt_id)                         AS frequency,
    COALESCE(SUM(f.quantity_sold), 0)                    AS total_qty,
    COALESCE(SUM(f.total_amount), 0.0)                   AS total_spend,
    COALESCE(
        SUM(f.total_amount) / NULLIF(COUNT(DISTINCT f.receipt_id), 0),
        0.0
    )                                                    AS avg_basket,
    COUNT(DISTINCT p.category)                           AS distinct_categories,
    COALESCE(
        AVG(CASE WHEN t.is_weekend THEN 1.0 ELSE 0.0 END),
        0.0
    )                                                    AS weekend_ratio
FROM dim_customer c
LEFT JOIN fact_sales f   ON f.customer_key = c.customer_key
LEFT JOIN dim_product p  ON p.product_key  = f.product_key
LEFT JOIN dim_time t     ON t.time_key     = f.time_key
WHERE LOWER(COALESCE(c.customer_code, '')) <> 'anonymous'
  AND LOWER(COALESCE(c.customer_name, '')) <> 'anonymous'
GROUP BY
    c.customer_key,
    c.customer_code,
    c.gender,
    c.age_group,
    c.loyalty_tier,
    c.preferred_payment
ORDER BY c.customer_key;
"""


# ---------------------------------------------------------------------------
# 3. Gower Dissimilarity Matrix (Mixed Numerical + Categorical)
# ---------------------------------------------------------------------------
def compute_gower_distance(df: pd.DataFrame, num_cols: list, cat_cols: list) -> np.ndarray:
    n = len(df)
    total_sim = np.zeros((n, n), dtype=np.float64)
    total_weight = np.zeros((n, n), dtype=np.float64)

    # Numerical features: 1 - |x_i - x_j| / range
    for col in num_cols:
        vals = df[col].astype(float).to_numpy()
        valid = ~np.isnan(vals)
        col_range = np.nanmax(vals) - np.nanmin(vals)
        if col_range == 0 or np.isnan(col_range):
            continue
        pair_valid = np.outer(valid, valid)
        diff = np.abs(vals[:, None] - vals[None, :]) / col_range
        sim = np.where(pair_valid, 1.0 - diff, 0.0)
        total_sim += sim
        total_weight += pair_valid

    # Categorical features: 1 if equal else 0
    for col in cat_cols:
        vals = df[col].astype(str).to_numpy()
        valid = ~df[col].isna().to_numpy()
        pair_valid = np.outer(valid, valid)
        sim = np.where(pair_valid, (vals[:, None] == vals[None, :]).astype(float), 0.0)
        total_sim += sim
        total_weight += pair_valid

    with np.errstate(divide="ignore", invalid="ignore"):
        gower_dist = np.where(total_weight > 0, 1.0 - (total_sim / total_weight), 0.0)

    np.fill_diagonal(gower_dist, 0.0)
    return gower_dist


# ---------------------------------------------------------------------------
# 4. PAM (K-Medoids: BUILD + SWAP) on Precomputed Distance Matrix
# ---------------------------------------------------------------------------
def pam_kmedoids(dist_matrix: np.ndarray, k: int, max_iter: int = 100) -> tuple[np.ndarray, np.ndarray, float]:
    n = dist_matrix.shape[0]

    # BUILD phase: pick first medoid with lowest total distance
    medoids = [int(np.argmin(dist_matrix.sum(axis=1)))]
    while len(medoids) < k:
        best_candidate = None
        best_cost = np.inf
        current_min = dist_matrix[:, medoids].min(axis=1)
        for c in range(n):
            if c in medoids:
                continue
            cost = np.minimum(current_min, dist_matrix[:, c]).sum()
            if cost < best_cost:
                best_cost = cost
                best_candidate = c
        medoids.append(best_candidate)

    medoids = np.array(medoids, dtype=int)
    current_cost = dist_matrix[:, medoids].min(axis=1).sum()

    # SWAP phase
    for _ in range(max_iter):
        improved = False
        best_swap = None
        best_cost = current_cost
        medoid_set = set(medoids.tolist())
        non_medoids = [i for i in range(n) if i not in medoid_set]

        for m_idx in range(k):
            for cand in non_medoids:
                trial = medoids.copy()
                trial[m_idx] = cand
                cost = dist_matrix[:, trial].min(axis=1).sum()
                if cost + 1e-9 < best_cost:
                    best_cost = cost
                    best_swap = (m_idx, cand)

        if best_swap is not None:
            medoids[best_swap[0]] = best_swap[1]
            current_cost = best_cost
            improved = True

        if not improved:
            break

    labels = np.argmin(dist_matrix[:, medoids], axis=1)
    return labels, medoids, float(current_cost)


# ---------------------------------------------------------------------------
# 5. Human-Readable Cluster Labels from Business Profiles
# ---------------------------------------------------------------------------
def build_cluster_labels(df: pd.DataFrame, cluster_col: str) -> dict[int, str]:
    summary = (
        df.groupby(cluster_col)[["total_spend", "frequency", "avg_basket", "weekend_ratio"]]
        .mean()
        .sort_values("total_spend", ascending=False)
    )
    ordered_ids = summary.index.tolist()
    tier_names = [
        "VIP / High-Value",
        "Regular Loyal",
        "Moderate Occasional",
        "Low-Spend / At-Risk",
        "Budget Shoppers",
        "Light Visitors",
    ]
    return {
        int(cid): tier_names[idx] if idx < len(tier_names) else f"Segment {cid}"
        for idx, cid in enumerate(ordered_ids)
    }


# ---------------------------------------------------------------------------
# 6. Main Pipeline
# ---------------------------------------------------------------------------
def main():
    print("1) Pulling customer features from PostgreSQL...")
    with get_db_connection() as conn:
        df = pd.read_sql_query(CUSTOMER_QUERY, conn)

    print(f"   Loaded {len(df)} non-Anonymous customers.")

    num_cols = ["frequency", "total_qty", "total_spend", "avg_basket", "distinct_categories", "weekend_ratio"]
    cat_cols = ["gender", "age_group", "loyalty_tier", "preferred_payment"]

    # Ensure clean types
    for col in num_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    for col in cat_cols:
        df[col] = df[col].fillna("Unknown").astype(str)

    # Z-score standardization (numerical features)
    print("2) Computing Z-score standardization and Gower dissimilarity...")
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(df[num_cols])

    # Gower dissimilarity (mixed numerical + categorical)
    gower_dist = compute_gower_distance(df, num_cols, cat_cols)

    # -----------------------------------------------------------------------
    # K-Means + Elbow Curve & Silhouette
    # -----------------------------------------------------------------------
    print("3) Running K-Means Elbow & Silhouette sweep (k=2..8)...")
    k_range = list(range(2, 9))
    inertias = []
    sil_scores = []

    for k in k_range:
        km = KMeans(n_clusters=k, init="k-means++", n_init=20, random_state=RANDOM_STATE)
        lbl = km.fit_predict(X_scaled)
        inertias.append(km.inertia_)
        sil_scores.append(silhouette_score(X_scaled, lbl))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5))
    ax1.plot(k_range, inertias, marker="o", linewidth=2)
    ax1.axvline(K_SELECTED, color="crimson", linestyle="--", label=f"Selected k={K_SELECTED}")
    ax1.set_title("K-Means Elbow Curve (Inertia / W(C))")
    ax1.set_xlabel("Number of Clusters (k)")
    ax1.set_ylabel("Inertia (Within-Cluster SSE)")
    ax1.legend()
    ax1.grid(alpha=0.3)

    ax2.plot(k_range, sil_scores, marker="s", color="teal", linewidth=2)
    ax2.axvline(K_SELECTED, color="crimson", linestyle="--", label=f"Selected k={K_SELECTED}")
    ax2.set_title("K-Means Silhouette Score")
    ax2.set_xlabel("Number of Clusters (k)")
    ax2.set_ylabel("Mean Silhouette Score")
    ax2.legend()
    ax2.grid(alpha=0.3)

    plt.tight_layout()
    elbow_path = OUTPUT_DIR / "kmeans_elbow_silhouette.png"
    plt.savefig(elbow_path, dpi=150)
    plt.close()

    kmeans_final = KMeans(n_clusters=K_SELECTED, init="k-means++", n_init=20, random_state=RANDOM_STATE)
    df["kmeans_cluster"] = kmeans_final.fit_predict(X_scaled)
    km_sil = silhouette_score(X_scaled, df["kmeans_cluster"])

    # -----------------------------------------------------------------------
    # PAM (K-Medoids) on Gower Dissimilarity
    # -----------------------------------------------------------------------
    print(f"4) Running PAM (K-Medoids) on Gower matrix (k={K_SELECTED})...")
    pam_labels, medoids, pam_cost = pam_kmedoids(gower_dist, k=K_SELECTED)
    df["pam_cluster"] = pam_labels
    pam_sil = silhouette_score(gower_dist, pam_labels, metric="precomputed")

    # -----------------------------------------------------------------------
    # CAH (Agglomerative Hierarchical Clustering - Ward's Criterion)
    # -----------------------------------------------------------------------
    print("5) Running CAH (Ward's Dendrogram) on Z-score features...")
    Z = linkage(X_scaled, method="ward")
    df["cah_cluster"] = fcluster(Z, t=K_SELECTED, criterion="maxclust") - 1
    cah_sil = silhouette_score(X_scaled, df["cah_cluster"])

    plt.figure(figsize=(12, 5.5))
    dendrogram(
        Z,
        truncate_mode="lastp",
        p=30,
        leaf_rotation=90,
        leaf_font_size=9,
        show_contracted=True,
    )
    plt.title("MarocMart Customers — CAH Dendrogram (Ward's Method, Truncated to 30 Leaves)")
    plt.xlabel("Customer Cluster (Leaf Count in Parentheses)")
    plt.ylabel("Merge Height (Ward Inertia)")
    plt.tight_layout()
    dendro_path = OUTPUT_DIR / "cah_ward_dendrogram.png"
    plt.savefig(dendro_path, dpi=150)
    plt.close()

    # -----------------------------------------------------------------------
    # Print Comparison & Export Profile Plot
    # -----------------------------------------------------------------------
    print("\n=== Algorithm Comparison (k =", K_SELECTED, ") ===")
    print(f"K-Means (Z-score, Euclidean)  Silhouette: {km_sil:.4f}")
    print(f"PAM     (Mixed, Gower)        Silhouette: {pam_sil:.4f} | Total Cost: {pam_cost:.2f}")
    print(f"CAH     (Z-score, Ward)       Silhouette: {cah_sil:.4f}")

    label_map = build_cluster_labels(df, "kmeans_cluster")
    df["cluster_id"] = df["kmeans_cluster"].astype(int)
    df["cluster_label"] = df["cluster_id"].map(label_map)

    print("\n=== K-Means Cluster Profiles (Written to PostgreSQL) ===")
    profile = df.groupby(["cluster_id", "cluster_label"])[num_cols].agg(["count", "mean"]).round(2)
    print(profile)

    # Bar chart of cluster sizes & average spend
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5))
    counts = df.groupby("cluster_label")["customer_key"].count().sort_values(ascending=False)
    avg_spend = df.groupby("cluster_label")["total_spend"].mean().reindex(counts.index)

    counts.plot(kind="bar", ax=ax1, color="steelblue", edgecolor="black")
    ax1.set_title("Customer Count per Cluster")
    ax1.set_ylabel("Customers")
    ax1.tick_params(axis="x", rotation=20)

    avg_spend.plot(kind="bar", ax=ax2, color="darkorange", edgecolor="black")
    ax2.set_title("Average Total Spend per Cluster (MAD)")
    ax2.set_ylabel("Avg Total Spend")
    ax2.tick_params(axis="x", rotation=20)

    plt.tight_layout()
    profile_path = OUTPUT_DIR / "cluster_profiles.png"
    plt.savefig(profile_path, dpi=150)
    plt.close()

    # -----------------------------------------------------------------------
    # Write cluster_id & cluster_label back to dim_customer
    # -----------------------------------------------------------------------
    print("\n6) Updating dim_customer in PostgreSQL...")
    rows = list(
        df[["cluster_id", "cluster_label", "customer_key"]].itertuples(index=False, name=None)
    )

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            # Keep Anonymous cleanly unclustered
            cur.execute("""
                UPDATE dim_customer
                SET cluster_id = NULL, cluster_label = 'Anonymous'
                WHERE LOWER(COALESCE(customer_code, '')) = 'anonymous'
                   OR LOWER(COALESCE(customer_name, '')) = 'anonymous';
            """)
            execute_values(
                cur,
                """
                UPDATE dim_customer AS d
                SET cluster_id    = v.cluster_id,
                    cluster_label = v.cluster_label
                FROM (VALUES %s) AS v(cluster_id, cluster_label, customer_key)
                WHERE d.customer_key = v.customer_key;
                """,
                rows,
                template="(%s::int, %s::text, %s::int)",
            )
        conn.commit()

    print(f"   Updated {len(rows)} rows in dim_customer.")
    print(f"   Plots saved to: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
