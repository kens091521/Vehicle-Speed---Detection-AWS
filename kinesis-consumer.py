import json
import base64
import boto3
from datetime import datetime
from decimal import Decimal

TABLE = "vehicle-telemetry"

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE)


def lambda_handler(event, context):

    for record in event['Records']:

        try:
            payload = json.loads(
                base64.b64decode(record['kinesis']['data'])
            )

            t = payload.get("type")

            # =========================
            # SPEED
            # =========================
            if t == "speed":

                ts_raw = payload.get("Time")

                ts = datetime.strptime(
                    ts_raw, "%Y-%m-%d %H:%M:%S"
                ).strftime("%Y-%m-%dT%H:%M:%S")

                item = {
                    "driverID": str(payload.get("driverID")),   
                    "type#Time": f"speed#{ts}",          
                    "type": "speed",
                    "Time": ts,
                    "Speed": Decimal(str(payload.get("Speed", 0))),
                    "carPlateNumber": payload.get("carPlateNumber"),
                    "record_date": str(payload.get("record_date"))
                }

                table.put_item(Item=item)


            # =========================
            # SUMMARY
            # =========================
            elif t == "summary":

                now = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")

                item = {
                    "driverID": str(payload.get("driverID")),
                    "type#Time": f"summary#{now}",
                    "type": "summary",
                    "Time": now,
                    "carPlateNumber": str(payload.get("carPlateNumber", "") or ""),
                    "overspeed_count": int(payload.get("overspeed_count", 0)),
                    "fatigue_count": int(payload.get("fatigue_count", 0)),
                    "overspeed_time": Decimal(str(payload.get("overspeed_time", 0))),
                    "neutral_slide_time": Decimal(str(payload.get("neutral_slide_time", 0)))
                }

                table.put_item(Item=item)


            # =========================
            # META
            # =========================
            elif t == "meta":

                item = {
                    "driverID": "SYSTEM",
                    "type#Time": "meta#latest",
                    "type": "meta",
                    "Time": "9999-12-31T23:59:59",
                    "min_time": payload.get("min_time"),
                    "max_time": payload.get("max_time")
                }

                table.put_item(Item=item)

        except Exception as e:
            print("ERROR:", e)  

    return {
        "statusCode": 200,
        "body": json.dumps("OK")
    }