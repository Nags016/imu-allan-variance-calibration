#!/usr/bin/env python3
"""Copy Allan-estimated IMU noise values into a Kalibr imu.yaml file.

Only these four keys are updated:
  accelerometer_noise_density
  accelerometer_random_walk
  gyroscope_noise_density
  gyroscope_random_walk
"""

from __future__ import annotations

import argparse
import re
import shutil
from datetime import datetime
from pathlib import Path


KEYS = (
    "accelerometer_noise_density",
    "accelerometer_random_walk",
    "gyroscope_noise_density",
    "gyroscope_random_walk",
)


def load_values(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, value = stripped.split(":", 1)
        key = key.strip()
        if key in KEYS:
            value = value.strip()
            if not value or value.lower() == "nan":
                raise SystemExit(f"Invalid value for {key!r} in {path}: {value!r}")
            values[key] = value
    missing = [key for key in KEYS if key not in values]
    if missing:
        raise SystemExit(f"Missing keys in {path}: {', '.join(missing)}")
    return values


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("result_yaml", type=Path, help="*_kalibr_imu_noise.yaml output from analyze_allan.py")
    parser.add_argument(
        "--target",
        type=Path,
        required=True,
        help="Path to the Kalibr imu.yaml file to update",
    )
    parser.add_argument("--yes", action="store_true", help="Apply without interactive confirmation")
    args = parser.parse_args()

    if not args.result_yaml.exists():
        raise SystemExit(f"Result YAML not found: {args.result_yaml}")
    if not args.target.exists():
        raise SystemExit(f"Target YAML not found: {args.target}")

    result_text = args.result_yaml.read_text()
    if "WARNING:" in result_text:
        print("The result file contains WARNING lines. Review them before applying:")
        for line in result_text.splitlines():
            if "WARNING:" in line:
                print(line)
        if not args.yes:
            answer = input("Type APPLY to continue anyway: ")
            if answer.strip() != "APPLY":
                raise SystemExit("Cancelled.")

    values = load_values(args.result_yaml)
    original = args.target.read_text()
    updated = original
    for key, value in values.items():
        pattern = re.compile(rf"^({re.escape(key)}\s*:\s*).*$", re.MULTILINE)
        if not pattern.search(updated):
            raise SystemExit(f"Target YAML does not contain key: {key}")
        updated = pattern.sub(rf"\g<1>{value}", updated)

    if updated == original:
        print("No changes needed; target already has these values.")
        return

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = args.target.with_suffix(args.target.suffix + f".bak_{stamp}")
    shutil.copy2(args.target, backup)
    args.target.write_text(updated)

    print(f"Updated {args.target}")
    print(f"Backup saved to {backup}")


if __name__ == "__main__":
    main()
