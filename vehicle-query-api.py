import json
import base64
import math
import boto3
from boto3.dynamodb.conditions import Key
from boto3.dynamodb.conditions import Attr
from decimal import Decimal
from collections import defaultdict
from datetime import datetime

TABLE = "vehicle-telemetry"

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE)

LARGE_RANGE_DAYS = 2
MAX_POINTS_PER_DAY_PER_DRIVER = 12
AGG_BUCKET_HOURS = 2
OVERSPEED_THRESHOLD = 80
OVERSPEED_PAGE_LIMIT = 1000
OVERSPEED_MAX_ROWS = 5000


def normalize_text(value):
    if value is None:
        return ""
    return str(value).strip()


def normalize_datetime(value):
    raw = normalize_text(value)
    if not raw:
        return ""
    raw = raw.replace(" ", "T")
    if len(raw) == 16:
        return f"{raw}:00"
    return raw


def parse_iso_datetime(value):
    text = normalize_datetime(value)
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S")
    except Exception:
        return None


def is_large_range(start_time, end_time):
    s = parse_iso_datetime(start_time)
    e = parse_iso_datetime(end_time)
    if not s or not e or e <= s:
        return False
    return (e - s).total_seconds() >= LARGE_RANGE_DAYS * 24 * 3600


def aggregate_speed_points(items):
    # Step 1: bucket by driver/day/2-hour window and compute median speed.
    bucket = {}
    for item in items:
        ts = parse_iso_datetime(item.get("Time"))
        if not ts:
            continue

        driver = item.get("driverID", "unknown")
        day_key = ts.strftime("%Y-%m-%d")
        bucket_hour = (ts.hour // AGG_BUCKET_HOURS) * AGG_BUCKET_HOURS
        key = (driver, day_key, bucket_hour)

        if key not in bucket:
            bucket[key] = {
                "sample": item,
                "speeds": [],
            }

        try:
            bucket[key]["speeds"].append(float(item.get("Speed", 0)))
        except Exception:
            bucket[key]["speeds"].append(0.0)

    aggregated = []
    for (driver, day_key, bucket_hour), info in bucket.items():
        sample = dict(info["sample"])
        speeds = sorted(info["speeds"])
        if not speeds:
            continue
        mid = len(speeds) // 2
        median_speed = speeds[mid] if len(speeds) % 2 == 1 else (speeds[mid - 1] + speeds[mid]) / 2

        sample["driverID"] = driver
        sample["Speed"] = median_speed
        sample["Time"] = f"{day_key}T{bucket_hour:02d}:00:00"
        sample["record_date"] = day_key
        aggregated.append(sample)

    # Step 2: enforce max 12 points per driver per day.
    by_driver_day = defaultdict(list)
    for row in aggregated:
        driver = row.get("driverID", "unknown")
        day_key = normalize_text(row.get("record_date")) or normalize_text(row.get("Time"))[:10]
        by_driver_day[(driver, day_key)].append(row)

    limited = []
    for _, rows in by_driver_day.items():
        rows.sort(key=lambda r: normalize_text(r.get("Time")))
        if len(rows) <= MAX_POINTS_PER_DAY_PER_DRIVER:
            limited.extend(rows)
            continue

        step = math.ceil(len(rows) / MAX_POINTS_PER_DAY_PER_DRIVER)
        sampled = rows[::step][:MAX_POINTS_PER_DAY_PER_DRIVER]
        limited.extend(sampled)

    return limited


def parse_int(value, default=1):
    try:
        return int(str(value).strip())
    except Exception:
        return default


def encode_cursor(last_key):
    if not last_key:
        return None
    raw = json.dumps(last_key)
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("utf-8")


def decode_cursor(cursor_text):
    text = normalize_text(cursor_text)
    if not text:
        return None
    try:
        raw = base64.urlsafe_b64decode(text.encode("utf-8")).decode("utf-8")
        return json.loads(raw)
    except Exception:
        return None


# =========================
# Decimal convert
# =========================
def decimal_default(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError


# =========================
# Response (CORS)
# =========================
def response(body, status=200):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET,OPTIONS",
            "Access-Control-Allow-Headers": "*"
        },
        "body": json.dumps(body, default=decimal_default)
    }


# =========================
# Lambda handler
# =========================
def lambda_handler(event, context):

    method = (
        event.get("requestContext", {}).get("http", {}).get("method")
        or event.get("httpMethod")
    )

    # CORS preflight
    if method == "OPTIONS":
        return response({"message": "OK"}, 200)

    try:
        params = event.get("queryStringParameters") or {}

        driverID = normalize_text(params.get("driverID")) or None
        data_type = normalize_text(params.get("type")).lower()

        # =========================
        # META
        # =========================
        if data_type == "meta":
            result = table.get_item(
                Key={
                    "driverID": "SYSTEM",
                    "type#Time": "meta#latest"
                }
            )
            return response(result.get("Item", {}))

        # =========================
        # GLOBAL SPEED（GSI）
        # =========================
        if data_type == "speed" and not driverID:
            start_time = normalize_datetime(params.get("start_time"))
            end_time = normalize_datetime(params.get("end_time"))
            limit = max(1, min(parse_int(params.get("limit", 50000), 50000), 50000))
            exclusive_start_key = decode_cursor(params.get("cursor"))

            # -------------------------
            # Key condition
            # -------------------------
            key_expr = Key("type").eq("speed")
            if start_time and end_time:
                key_expr = key_expr & Key("Time").between(start_time, end_time)

            query_params = {
                "IndexName": "type-Time-index",
                "KeyConditionExpression": key_expr,
                "ScanIndexForward": False,
                "Limit": limit,
            }

            if exclusive_start_key:
                query_params["ExclusiveStartKey"] = exclusive_start_key

            # -------------------------
            # Query single page
            # -------------------------
            result = table.query(**query_params)
            items = result.get("Items", [])
            last_key = result.get("LastEvaluatedKey")

            apply_aggregation = is_large_range(start_time, end_time)
            output_items = aggregate_speed_points(items) if apply_aggregation else items

            # -------------------------
            # Group
            # -------------------------
            grouped = defaultdict(list)

            for item in output_items:
                grouped[item["driverID"]].append(item)

            return response({
                "data": grouped,
                "count": len(output_items),
                "nextCursor": encode_cursor(last_key),
                "hasMore": bool(last_key),
                "aggregationApplied": apply_aggregation,
                "aggregationMode": "2h_median_daily_cap_12" if apply_aggregation else "raw",
            })


        # =========================
        # GLOBAL SUMMARY（GSI）
        # =========================
        if data_type == "summary" and not driverID:

            result = table.query(
                IndexName="type-Time-index",
                KeyConditionExpression=Key("type").eq("summary"),
                ScanIndexForward=False,
                Limit=20
            )

            return response(result.get("Items", []))


        # =========================
        # DRIVER SPECIFIC
        # =========================
        if driverID and data_type:

            result = table.query(
                KeyConditionExpression=
                    Key("driverID").eq(driverID) &
                    Key("type#Time").begins_with(f"{data_type}#"),
                ScanIndexForward=False,
                Limit=50
            )

            return response(result.get("Items", []))

        # =========================
        # GLOBAL OVERSPEED（>80）
        # =========================
        if data_type == "overspeed":
            start_time = normalize_datetime(params.get("start_time"))
            end_time = normalize_datetime(params.get("end_time"))

            # Overspeed must follow search bar time range.
            if not start_time or not end_time:
                return response([])

            start_dt = parse_iso_datetime(start_time)
            end_dt = parse_iso_datetime(end_time)
            if not start_dt or not end_dt or end_dt < start_dt:
                return response([])

            key_expr = Key("type").eq("speed") & Key("Time").between(start_time, end_time)

            items = []
            last_key = None
            page = 0

            while len(items) < OVERSPEED_MAX_ROWS:
                query_params = {
                    "IndexName": "type-Time-index",
                    "KeyConditionExpression": key_expr,
                    "FilterExpression": Attr("Speed").gt(OVERSPEED_THRESHOLD),
                    "ScanIndexForward": False,
                    "Limit": OVERSPEED_PAGE_LIMIT,
                }

                if last_key:
                    query_params["ExclusiveStartKey"] = last_key

                result = table.query(**query_params)
                items.extend(result.get("Items", []))
                last_key = result.get("LastEvaluatedKey")
                page += 1

                # Prevent unbounded query loops from hitting Lambda timeout.
                if not last_key or page >= 20:
                    break

            # =========================
            # FILTER overspeed
            # =========================
            overspeed_items = []

            for item in items:
                try:
                    speed = float(item.get("Speed", 0))
                except Exception:
                    speed = 0

                if speed > OVERSPEED_THRESHOLD:
                    overspeed_items.append({
                        "Driver": item.get("driverID"),
                        "Plate": item.get("carPlateNumber"),
                        "Speed": speed,
                        "Time": item.get("Time"),
                        "Date": item.get("record_date")
                    })

            return response(overspeed_items)

        return response({"error": "Invalid parameters"}, 400)

    except Exception as e:
        print("ERROR:", e)  
        return response({"error": str(e)}, 500)