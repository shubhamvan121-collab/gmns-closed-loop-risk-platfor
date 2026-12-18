import os
import shutil
import pandas as pd
from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

os.makedirs("data_spark_in", exist_ok=True)
os.makedirs("data_out", exist_ok=True)

print("1/3 Preparing microsecond-safe Parquet inputs for PySpark...")
for name in ["merchants", "cardholders", "transactions"]:
    df_tmp = pd.read_parquet(f"data/{name}.parquet")
    df_tmp.to_parquet(
        f"data_spark_in/{name}.parquet",
        index=False,
        coerce_timestamps="us",
        allow_truncated_timestamps=True,
    )

spark = (
    SparkSession.builder
    .appName("GMNS_ClosedLoop_Feature_Pipeline")
    .master("local[*]")
    .config("spark.driver.memory", "4g")
    .config("spark.sql.shuffle.partitions", "8")
    .config("spark.sql.ansi.enabled", "false")
    .getOrCreate()
)
spark.sparkContext.setLogLevel("ERROR")
print(f"2/3 PySpark {spark.version} started! Running feature engineering...")

merchants = spark.read.parquet("data_spark_in/merchants.parquet")
cardholders = spark.read.parquet("data_spark_in/cardholders.parquet")
txns = spark.read.parquet("data_spark_in/transactions.parquet")

peer_ticket = (
    txns.join(merchants.select("merchant_id", "mcc_category"), "merchant_id", "left")
    .groupBy("mcc_category")
    .agg(F.expr("percentile_approx(amount_inr, 0.5)").alias("peer_category_median_ticket"))
)

peer_disc = (
    txns.join(merchants.select("merchant_id", "mcc_category"), "merchant_id", "left")
    .groupBy("mcc_category", "is_festive_season")
    .agg(F.expr("percentile_approx(discount_pct, 0.5)").alias("peer_category_median_disc"))
)

df = (
    txns
    .join(
        merchants.select(
            "merchant_id", "merchant_name", "mcc_category", "city", "channel_type",
            "has_website", "domain_age_days", "avg_rating", "review_count",
            "typical_ticket_median", "category_normal_margin_pct",
            "category_max_normal_discount_pct", "historical_trust_score",
        ),
        "merchant_id",
        "left",
    )
    .join(
        cardholders.select(
            "cardholder_id", "card_tier", "credit_limit_inr",
            "min_due_only_months_6m", "billing_due_day", "tenure_months", "home_pin_prefix",
        ),
        "cardholder_id",
        "left",
    )
    .join(peer_ticket, "mcc_category", "left")
    .join(peer_disc, ["mcc_category", "is_festive_season"], "left")
)

df = (
    df
    .withColumn("txn_ts_sec", F.unix_timestamp(F.col("txn_timestamp")))
    .withColumn(
        "is_round_amount",
        F.when((F.col("amount_inr") >= 20000) & ((F.col("amount_inr") % 5000) == 0), 1).otherwise(0),
    )
    .withColumn(
        "is_threshold_avoidance",
        F.when(
            ((F.col("amount_inr") >= 48000) & (F.col("amount_inr") < 50000))
            | ((F.col("amount_inr") >= 98000) & (F.col("amount_inr") < 100000)),
            1,
        ).otherwise(0),
    )
    .withColumn(
        "is_round_or_thresh",
        F.when((F.col("is_round_amount") == 1) | (F.col("is_threshold_avoidance") == 1), 1).otherwise(0),
    )
    .withColumn("txn_to_peer_ticket_ratio", F.round(F.col("amount_inr") / F.greatest(F.col("peer_category_median_ticket"), F.lit(1.0)), 3))
    .withColumn("txn_to_merch_median_ratio", F.round(F.col("amount_inr") / F.greatest(F.col("typical_ticket_median"), F.lit(1.0)), 3))
    .withColumn("is_kiting_window", F.when(F.col("days_to_due_date") <= 3, 1).otherwise(0))
    .withColumn(
        "card_stress_flag",
        F.when((F.col("card_util_at_txn_pct") >= 82.0) & (F.col("min_due_only_months_6m") >= 2), 1).otherwise(0),
    )
    .withColumn("discount_vs_peer_gap", F.round(F.col("discount_pct") - F.col("peer_category_median_disc"), 2))
    .withColumn(
        "discount_above_margin_flag",
        F.when(F.col("discount_pct") > F.col("category_max_normal_discount_pct"), 1).otherwise(0),
    )
    .withColumn(
        "weak_digital_footprint_flag",
        F.when(
            (F.col("channel") == "ONLINE")
            & (F.coalesce(F.col("domain_age_days"), F.lit(999.0)) <= 60.0)
            & (F.col("review_count") <= 25),
            1,
        ).otherwise(0),
    )
    .withColumn(
        "shipping_pin_mismatch_flag",
        F.when(
            (F.col("channel") == "ONLINE")
            & F.col("shipping_pin_prefix").isNotNull()
            & (F.col("shipping_pin_prefix") != F.col("home_pin_prefix")),
            1,
        ).otherwise(0),
    )
)

w_m_30d = Window.partitionBy("merchant_id").orderBy("txn_ts_sec").rangeBetween(-30 * 86400, 0)
w_m_prev30d = Window.partitionBy("merchant_id").orderBy("txn_ts_sec").rangeBetween(-60 * 86400, -30 * 86400 - 1)
w_mc_30d = Window.partitionBy("merchant_id", "cardholder_id").orderBy("txn_ts_sec").rangeBetween(-30 * 86400, 0)

df = (
    df
    .withColumn("merchant_30d_txn_cnt", F.count("txn_id").over(w_m_30d))
    .withColumn("merchant_30d_volume_inr", F.round(F.sum("amount_inr").over(w_m_30d), 2))
    .withColumn("merchant_30d_round_ratio", F.round(F.avg("is_round_or_thresh").over(w_m_30d), 4))
    .withColumn("merchant_30d_avg_disc_pct", F.round(F.avg("discount_pct").over(w_m_30d), 2))
    .withColumn("merchant_prev30d_avg_disc_pct", F.round(F.avg("discount_pct").over(w_m_prev30d), 2))
    .withColumn("merchant_30d_avg_promised_days", F.round(F.avg("promised_delivery_days").over(w_m_30d), 2))
    .withColumn("same_card_merchant_30d_cnt", F.count("txn_id").over(w_mc_30d))
    .withColumn(
        "discount_jump_30d",
        F.round(
            F.when(
                F.col("merchant_prev30d_avg_disc_pct").isNotNull(),
                F.col("merchant_30d_avg_disc_pct") - F.col("merchant_prev30d_avg_disc_pct"),
            ).otherwise(0.0),
            2,
        ),
    )
    .drop("txn_ts_sec")
)

out_dir = "data_out/pyspark_features_dir"
if os.path.exists(out_dir):
    shutil.rmtree(out_dir)

df.coalesce(1).write.mode("overwrite").parquet(out_dir)
part_files = [f for f in os.listdir(out_dir) if f.endswith(".parquet")]
shutil.copy(f"{out_dir}/{part_files[0]}", "data_out/pyspark_features.parquet")

print(f"3/3 PySpark feature table saved: data_out/pyspark_features.parquet ({df.count():,} rows, {len(df.columns)} cols)")
spark.stop()
