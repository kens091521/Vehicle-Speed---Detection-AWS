# Spark + Hadoop (Docker)

This setup runs Apache Spark (with Hadoop profile) in Docker, keeps the Spark job running in a loop, and exposes both Spark UIs:

- Spark application UI: `4040`
- Spark History UI: `18080`

## 1) Build image

```bash
docker build -f Dockerfile.spark -t driving-spark:3.1.2 .
```

## 2) Run with docker

```bash
docker run --rm -it \
  -p 4040:4040 \
  -p 18080:18080 \
  -e AWS_ACCESS_KEY_ID=your_key \
  -e AWS_SECRET_ACCESS_KEY=your_secret \
  -e AWS_DEFAULT_REGION=us-east-2 \
  -e SPARK_JOB_INTERVAL_SECONDS=60 \
  driving-spark:3.1.2
```

Open Spark UIs:

- http://localhost:4040
- http://localhost:18080

## 3) Run with docker compose

In the same folder, set env vars then run:

```bash
set AWS_ACCESS_KEY_ID=your_key
set AWS_SECRET_ACCESS_KEY=your_secret
set AWS_DEFAULT_REGION=us-east-2
docker compose -f docker-compose.spark.yml up --build
```

## Notes

- Spark job currently reads from S3 bucket defined in `spark_job.py`.
- The container now keeps running by design via `/opt/app/spark-entrypoint.sh`.
- `SPARK_JOB_INTERVAL_SECONDS` controls how often `spark_job.py` reruns.

For EC2 host deployments, prefer exposing Spark UI by binding only `spark.ui.bindAddress`.
Avoid forcing `spark.driver.host` to public IP in local mode, as it can break driver/executor heartbeats.