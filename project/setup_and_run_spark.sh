#!/usr/bin/env bash
set -euo pipefail

# Equivalent host-side workflow converted from Dockerfile.spark + spark-entrypoint.sh
SPARK_VERSION="${SPARK_VERSION:-3.1.2}"
HADOOP_PROFILE="${HADOOP_PROFILE:-3.2}"
SPARK_HOME="${SPARK_HOME:-/home/ubuntu/spark3}"
APP_HOME="${APP_HOME:-/home/ubuntu/project}"
REQUIREMENTS_FILE="$APP_HOME/requirements.txt"
VENV_DIR="${VENV_DIR:-$APP_HOME/venv}"
PYTHON_BIN="${PYTHON_BIN:-python3.10}"
SPARK_TGZ="spark-${SPARK_VERSION}-bin-hadoop${HADOOP_PROFILE}.tgz"
SPARK_URL="https://archive.apache.org/dist/spark/spark-${SPARK_VERSION}/${SPARK_TGZ}"
INSTALL_BASE="/home/ubuntu"

export DEBIAN_FRONTEND=noninteractive
export SPARK_HOME
export PATH="$SPARK_HOME/bin:$SPARK_HOME/sbin:$PATH"
export PYSPARK_PYTHON="${PYSPARK_PYTHON:-$PYTHON_BIN}"
export PYSPARK_DRIVER_PYTHON="${PYSPARK_DRIVER_PYTHON:-$PYTHON_BIN}"
export FULL_LOAD="${FULL_LOAD:-true}"

if [[ "$(id -u)" -ne 0 ]]; then
  SUDO="sudo"
else
  SUDO=""
fi

echo "[1/6] Install OS dependencies"
$SUDO apt-get update
$SUDO apt-get install -y --no-install-recommends \
  software-properties-common \
  python3-pip \
  python3-venv \
  openjdk-11-jdk-headless \
  curl \
  ca-certificates \
  tini \
  procps

if ! $SUDO apt-get install -y --no-install-recommends python3.10 python3.10-venv; then
  echo "[WARN] python3.10 packages not found in default repo, trying deadsnakes PPA"
  $SUDO add-apt-repository -y ppa:deadsnakes/ppa
  $SUDO apt-get update
  $SUDO apt-get install -y --no-install-recommends python3.10 python3.10-venv
fi

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "[FAILED] $(date '+%Y-%m-%d %H:%M:%S') $PYTHON_BIN not found after install"
  exit 1
fi

if [[ -z "${JAVA_HOME:-}" ]]; then
  if [[ -d "/usr/lib/jvm/java-11-openjdk-amd64" ]]; then
    export JAVA_HOME="/usr/lib/jvm/java-11-openjdk-amd64"
  else
    JAVA_BIN_PATH="$(readlink -f "$(command -v java)")"
    export JAVA_HOME="$(cd "$(dirname "$JAVA_BIN_PATH")/.." && pwd)"
  fi
fi

export PATH="$JAVA_HOME/bin:$PATH"

echo "[2/6] Install Spark ${SPARK_VERSION} (Hadoop ${HADOOP_PROFILE})"
if [[ ! -x "$SPARK_HOME/bin/spark-submit" ]]; then
  cd "$INSTALL_BASE"
  curl -fSL "$SPARK_URL" -o "$SPARK_TGZ"
  tar -xzf "$SPARK_TGZ"
  mv "spark-${SPARK_VERSION}-bin-hadoop${HADOOP_PROFILE}" "$SPARK_HOME"
  rm -f "$SPARK_TGZ"
fi

echo "[3/6] Install Python dependencies"
cd "$APP_HOME"
if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

"$VENV_DIR/bin/pip" install --no-cache-dir -r "$REQUIREMENTS_FILE"

export PYSPARK_PYTHON="$VENV_DIR/bin/python"
export PYSPARK_DRIVER_PYTHON="$VENV_DIR/bin/python"

echo "[4/6] Configure Spark defaults"
mkdir -p /tmp/spark-events
cat > "$SPARK_HOME/conf/spark-defaults.conf" <<'EOF'
spark.eventLog.enabled true
spark.eventLog.dir file:/tmp/spark-events
spark.history.fs.logDirectory file:/tmp/spark-events
spark.history.ui.port 18080
EOF

echo "[5/6] Start Spark History Server"
exec "$APP_HOME/auto_update.sh"
