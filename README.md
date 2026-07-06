# Vehicle Speed Detection on AWS
<p align="center">
  <img src="AWS_reference_architecture/未命名绘图.jpg">
</p>
Vehicle Speed Detection on AWS is a driving-behavior analytics platform that turns raw telemetry into live driver insights. It combines Spark-based batch or streaming processing with a Flask dashboard so teams can monitor overspeeding, fatigue risk, speed trends, and time-window summaries in one place.

The system is designed for a practical end-to-end workflow:

- Driving data is stored in Amazon S3.
- Spark reads and aggregates the telemetry.
- Processed results are published to Amazon Kinesis.
- The API layer returns summary, speed, and meta data to the dashboard.
- The Flask UI presents KPIs, tables, charts, and alerts in the browser.

## Highlights

- Real-time style dashboard for driving behavior monitoring
- Driver-level summary counts for overspeed and fatigue events
- Speed trend chart with automatic refresh
- Incremental Spark processing with checkpoint support
- Dockerized Spark runtime for easier local development
- Clean dashboard layout with modern typography and visual styling

## Technology Stack

- Python 3
- Flask
- Apache Spark 3.1.2 with Hadoop 3.2
- PySpark
- boto3
- Amazon S3
- Amazon Kinesis
- Docker and Docker Compose
- HTML, CSS, JavaScript
- Bootstrap 5
- Chart.js
- schedule for periodic Spark execution

## Repository Structure

```text
project/
├── app.py
├── README.md
├── DOCKER_SPARK.md
├── Dockerfile.spark
├── docker-compose.spark.yml
├── requirements.txt
├── schema.py
├── setup_and_run_spark.sh
├── spark_job.py
├── spark_streaming_kinesis.py
├── static/
│   └── script.js
└── templates/
    └── index.html
```

Supporting assets in the workspace:

- `../data/` contains sample driving records used by the project.
- `../AWS_reference_architecture/` contains the architecture drawing.
- `../service/` contains systemd service definitions for deployment.
- `../shell/` contains helper scripts for automation.

## How It Works

```mermaid
flowchart LR
    A[Driving data in S3] --> B[Spark processing job]
    B --> C[Driver summary]
    B --> D[Speed timeline]
    B --> E[Meta time window]
    C --> F[Kinesis stream]
    D --> F
    E --> F
    F --> G[Backend API]
    G --> H[Flask dashboard]
    H --> I[Browser UI]
```

## Main Components

### [app.py](app.py)

Flask entry point for the dashboard.

- Serves the home page at `/`
- Loads the UI from `templates/index.html`
- Runs on port `8080`

### [schema.py](schema.py)

Defines the Spark schema for telemetry input.

- Keeps the CSV parsing consistent
- Covers driver, vehicle, location, speed, and event fields
- Shared by the Spark jobs

### [spark_job.py](spark_job.py)

Main batch processing job.

- Reads CSV records from S3
- Adds source file metadata to each record
- Uses an S3 checkpoint to avoid reprocessing files when `FULL_LOAD=false`
- Cleans and aggregates telemetry
- Builds driver summary, speed, and meta outputs
- Sends records to Kinesis
- Runs repeatedly on a 15-minute schedule

### [spark_streaming_kinesis.py](spark_streaming_kinesis.py)

Streaming-oriented Spark pipeline.

- Reads telemetry in a streaming pattern
- Cleans incoming data batches
- Publishes processed records to Kinesis

### [templates/index.html](templates/index.html)

Dashboard layout and visual styling.

- Hero section with product-style introduction
- KPI cards for drivers, overspeed events, fatigue events, and max speed
- Overspeed alerts panel
- Summary and overspeed tables
- Driver speed trend chart

### [static/script.js](static/script.js)

Client-side dashboard logic.

- Fetches meta, summary, and speed data from the API
- Renders tables and charts
- Updates KPIs and alert banners
- Refreshes the dashboard every 30 seconds

### [Dockerfile.spark](Dockerfile.spark)

Builds the Spark runtime image.

- Includes Java, Python, Spark, and project dependencies
- Supports Spark UI and history UI usage

### [docker-compose.spark.yml](docker-compose.spark.yml)

Docker Compose setup for Spark development.

- Builds the Spark image
- Exposes Spark UI ports
- Persists checkpoint data in a volume

### [requirements.txt](requirements.txt)

Python package list for the project.

- Flask and supporting web packages
- PySpark and AWS dependencies
- Data libraries such as pandas and numpy

### [setup_and_run_spark.sh](setup_and_run_spark.sh)

Helper script for Unix-like environments.

- Useful for WSL, Linux, or macOS
- Simplifies repeatable Spark startup

### [DOCKER_SPARK.md](DOCKER_SPARK.md)

Additional notes for the Docker-based Spark workflow.

## Local Development Guide

### 1. Create and activate a Python environment

```bash
python -m venv .venv
```

Windows PowerShell:

```bash
.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Start the Flask dashboard

```bash
python app.py
```

Open the app in your browser:

```text
http://localhost:8080
```

### 4. Run the Spark job with Docker

```bash
docker build -f Dockerfile.spark -t driving-spark:3.1.2 .
docker compose -f docker-compose.spark.yml up --build
```

## Development Workflow

1. Update the data model in [schema.py](schema.py) when the telemetry format changes.
2. Adjust the processing logic in [spark_job.py](spark_job.py) or [spark_streaming_kinesis.py](spark_streaming_kinesis.py).
3. Refresh the dashboard UI in [templates/index.html](templates/index.html) and [static/script.js](static/script.js).
4. Rebuild the Spark container if dependencies or runtime packages change.
5. Verify the dashboard at `http://localhost:8080` and the Spark UI at port `4040`.

## Configuration Notes

- Set `FULL_LOAD=true` to reprocess all files from S3.
- Leave `FULL_LOAD=false` for incremental runs using the checkpoint file.
- The dashboard API base URL is configured in [static/script.js](static/script.js).
- The Spark application uses port `4040`, and the Spark history UI uses `18080`.

## Ports

- Flask dashboard: `8080`
- Spark application UI: `4040`
- Spark History UI: `18080`

## Suggested Improvements

- Add environment variable examples in a `.env.example` file.
- Replace the hard-coded API base URL with environment-based configuration.
- Add screenshots of the dashboard to make the README more visual.
- Add a small architecture section in [DOCKER_SPARK.md](DOCKER_SPARK.md) for deployment notes.

## Notes

- The repo currently contains the dashboard frontend and Spark processing code.
- The API layer shown in [structure.jpg](structure.jpg) is part of the overall system design and must be available for the dashboard to show live data.
- `venv/`, `__pycache__/`, and `update.log` are local or generated files and are not part of the core application logic.