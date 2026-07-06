from pyspark.sql import SparkSession
from pyspark.sql.functions import *
from schema import get_schema
import boto3
import json
import time
import logging
import os

BUCKET = "comp4442-bucket-ken"
STREAM_NAME = "vehicle-telemetry-stream"
REGION = "ap-southeast-2"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# =========================
# Kinesis Producer
# =========================
def send_partition_to_kinesis(rows):
    kinesis = boto3.client("kinesis", region_name=REGION)

    for row in rows:
        try:
            data = row.asDict()

            kinesis.put_record(
                StreamName=STREAM_NAME,
                Data=json.dumps(data, default=str),
                PartitionKey=str(data.get("driverID", "unknown"))
            )

        except Exception as e:
            logger.error(f"Kinesis send error: {e}")


# =========================
# Main Spark Job
# =========================
def run():
    spark = SparkSession.builder \
        .appName("VehicleTelemetryStreaming") \
        .getOrCreate()

    logger.info("Spark started...")

    # 🔥 用 structured streaming（重點）
    df = spark.readStream \
        .option("sep", ",") \
        .schema(get_schema()) \
        .csv(f"s3a://{BUCKET}/data/")

    df = df.fillna(0)

    # ====== 清洗 + 必要欄位 ======
    df_clean = df.select(
        col("driverID"),
        col("carPlateNumber"),
        col("Speed"),
        col("Time"),
        col("isOverspeed"),
        col("overspeedTime")
    )

    # =========================
    # 🚀 送去 Kinesis（核心🔥）
    # =========================
    query = df_clean.writeStream \
        .foreachBatch(lambda batch_df, batch_id: send_batch(batch_df)) \
        .outputMode("append") \
        .start()

    query.awaitTermination()


# =========================
# Batch handler（重要🔥）
# =========================
def send_batch(batch_df):
    logger.info(f"Processing batch...")

    # 🚀 coalesce 減少 connection
    batch_df = batch_df.coalesce(1)

    batch_df.foreachPartition(send_partition_to_kinesis)


if __name__ == "__main__":
    run()