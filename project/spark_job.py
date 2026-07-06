from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    sum, min, max,
    input_file_name,
    regexp_extract,
    to_date,
    col
)
from schema import get_schema

import boto3
import json
import logging
import os
import hashlib
import schedule
import time

# =========================
# CONFIG
# =========================
BUCKET = "comp4442-bucket-ken"
CHECKPOINT_KEY = "checkpoint/processed_files.json"
KINESIS_STREAM = "vehicle-telemetry-stream"
REGION = "ap-southeast-2"

FULL_LOAD = os.getenv("FULL_LOAD", "false").lower() == "true"
UPDATE_INTERVAL_MINUTES = 15

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

s3 = boto3.client("s3")

# =========================
# CHECKPOINT (S3)
# =========================
def load_checkpoint():
    try:
        obj = s3.get_object(Bucket=BUCKET, Key=CHECKPOINT_KEY)
        data = json.loads(obj["Body"].read())
        logger.info(f"Loaded checkpoint: {len(data)} files")
        return set(data)
    except Exception as e:
        logger.warning(f"No checkpoint found or error: {e}")
        return set()


def save_checkpoint(files):
    s3.put_object(
        Bucket=BUCKET,
        Key=CHECKPOINT_KEY,
        Body=json.dumps(list(files))
    )
    logger.info(f"Checkpoint saved: {len(files)} files")


# =========================
# EVENT ID
# =========================
def generate_event_id(d, record_type):
    raw = f"{d.get('driverID')}-{d.get('Time','')}-{d.get('Speed','')}-{record_type}"
    return hashlib.md5(raw.encode()).hexdigest()


# =========================
# KINESIS SEND
# =========================
def send_partition(rows, record_type):
    kinesis = boto3.client("kinesis", region_name=REGION)
    records = []

    for row in rows:
        d = row.asDict()

        event_id = generate_event_id(d, record_type)

        payload = {
            "type": record_type,
            "event_id": event_id,
            **d
        }

        records.append({
            "Data": json.dumps(payload, default=str),
            "PartitionKey": str(d.get("driverID", "unknown"))
        })

        if len(records) == 500:
            kinesis.put_records(StreamName=KINESIS_STREAM, Records=records)
            records = []

    if records:
        kinesis.put_records(StreamName=KINESIS_STREAM, Records=records)


# =========================
# MAIN JOB
# =========================
def update_summary(spark):
    try:
        logger.info(f"START JOB | FULL_LOAD={FULL_LOAD}")

        df = (
            spark.read.option("sep", ",")
            .schema(get_schema())
            .csv(f"s3a://{BUCKET}/data/")
            .withColumn("source_file", input_file_name())
        )

        logger.info(f"Rows BEFORE filter: {df.count()}")

        # =========================
        # NORMALIZE FILE NAME
        # =========================
        df = df.withColumn(
            "file_name",
            regexp_extract(col("source_file"), r"([^/]+$)", 1)
        )

        # =========================
        # INCREMENTAL FILTER
        # =========================
        if not FULL_LOAD:
            processed_files = load_checkpoint()

            logger.info(f"Checkpoint contains {len(processed_files)} files")

            df = df.filter(~col("file_name").isin(list(processed_files)))

            logger.info(f"Rows AFTER filter: {df.count()}")

            if df.count() == 0:
                logger.warning("No new data after filtering")
                return

        # =========================
        # CLEAN
        # =========================
        df = df.fillna(0)

        # =========================
        # SUMMARY
        # =========================
        summary_df = df.groupBy("driverID", "carPlateNumber").agg(
            sum("isOverspeed").alias("overspeed_count"),
            sum("isFatigueDriving").alias("fatigue_count"),
            sum("overspeedTime").alias("overspeed_time"),
            sum("neutralSlideTime").alias("neutral_slide_time"),
        )

        summary_df = summary_df.dropDuplicates(["driverID"])

        summary_df.foreachPartition(lambda r: send_partition(r, "summary"))

        # =========================
        # SPEED
        # =========================
        df = df.withColumn(
            "record_date", to_date(col("Time"))
        )

        speed_df = df.select(
            "driverID",
            "carPlateNumber",
            "Speed",
            "Time",
            "record_date"
        )

        speed_df = speed_df.dropDuplicates(["driverID", "Time", "Speed"])

        speed_df.foreachPartition(lambda r: send_partition(r, "speed"))

        # =========================
        # META
        # =========================
        time_range = df.select(
            min("Time").alias("min_time"),
            max("Time").alias("max_time")
        ).collect()[0]

        kinesis = boto3.client("kinesis", region_name=REGION)

        meta = {
            "type": "meta",
            "event_id": "meta_latest",
            "min_time": str(time_range["min_time"]),
            "max_time": str(time_range["max_time"])
        }

        kinesis.put_record(
            StreamName=KINESIS_STREAM,
            Data=json.dumps(meta),
            PartitionKey="SYSTEM"
        )

        # =========================
        # SAVE CHECKPOINT
        # =========================
        if not FULL_LOAD:
            new_files = df.select("file_name").distinct().collect()
            processed_files.update([r["file_name"] for r in new_files])
            save_checkpoint(processed_files)

        logger.info("JOB SUCCESS")

    except Exception as e:
        logger.error(f"ERROR: {e}", exc_info=True)


# =========================
# RUN LOOP
# =========================
def run():
    spark = SparkSession.builder.appName("VehicleTelemetryStable").config("spark.ui.port", "4040").config("spark.driver.bindAddress", "0.0.0.0").getOrCreate()

    update_summary(spark)

    schedule.every(UPDATE_INTERVAL_MINUTES).minutes.do(update_summary, spark=spark)

    while True:
        schedule.run_pending()
        time.sleep(1)


if __name__ == "__main__":
    run()