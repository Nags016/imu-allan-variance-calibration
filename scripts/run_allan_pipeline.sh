#!/usr/bin/env bash
# =============================================================================
# Allan Variance Pipeline Runner
# =============================================================================
# Usage:
#   ./run_allan_pipeline.sh <ros2_bag_dir> [topic_name] [result_name]
# =============================================================================

set -euo pipefail

if [ "$#" -lt 1 ] || [ "$#" -gt 3 ]; then
  echo "Usage: $0 <ros2_bag_dir> [topic_name] [result_name]" >&2
  exit 2
fi

BAG_DIR="$1"
TOPIC="${2:-/camera/imu}"
NAME="${3:-$(basename "$BAG_DIR")}"

# Resolve repository directories dynamically relative to script location
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
CSV="$ROOT_DIR/data/${NAME}.csv"

echo "[allan] Extracting IMU topic '$TOPIC' to CSV..."
python3 "$SCRIPT_DIR/extract_imu_csv.py" "$BAG_DIR" \
  --topic "$TOPIC" \
  --output "$CSV"

echo ""
echo "[allan] Running Allan Variance deviation analysis..."
python3 "$SCRIPT_DIR/analyze_allan.py" "$CSV" \
  --name "$NAME" \
  --output-dir "$ROOT_DIR/results"

echo ""
echo "[allan] Pipeline complete. Results written to: $ROOT_DIR/results/"
