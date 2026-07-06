from pyspark.sql.types import *

def get_schema():
    return StructType([
        StructField("driverID", StringType(), True),
        StructField("carPlateNumber", StringType(), True),
        StructField("Latitude", DoubleType(), True),
        StructField("Longitude", DoubleType(), True),
        StructField("Speed", IntegerType(), True),
        StructField("Direction", IntegerType(), True),
        StructField("siteName", StringType(), True),
        StructField("Time", StringType(), True),
        StructField("isRapidlySpeedup", IntegerType(), True),
        StructField("isRapidlySlowdown", IntegerType(), True),
        StructField("isNeutralSlide", IntegerType(), True),
        StructField("isNeutralSlideFinished", IntegerType(), True),
        StructField("neutralSlideTime", IntegerType(), True),
        StructField("isOverspeed", IntegerType(), True),
        StructField("isOverspeedFinished", IntegerType(), True),
        StructField("overspeedTime", IntegerType(), True),
        StructField("isFatigueDriving", IntegerType(), True),
        StructField("isHthrottleStop", IntegerType(), True),
        StructField("isOilLeak", IntegerType(), True),
    ])
