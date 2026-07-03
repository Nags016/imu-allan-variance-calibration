#!/usr/bin/env python3
"""Compute Allan deviation and Kalibr-style IMU noise estimates from CSV.

Input CSV columns must be:
  t_sec,gx,gy,gz,ax,ay,az

Gyros are assumed to be in rad/s, accelerometers in m/s^2.
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

import numpy as np


AXES = ("x", "y", "z")


def read_csv(path: Path) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    data = np.genfromtxt(path, delimiter=",", names=True)
    if data.size == 0:
        raise SystemExit(f"No data in {path}")
    data = np.atleast_1d(data)
    t = np.asarray(data["t_sec"], dtype=float)
    values = {name: np.asarray(data[name], dtype=float) for name in ("gx", "gy", "gz", "ax", "ay", "az")}
    return t, values


def cluster_sizes(sample_count: int, rate_hz: float) -> np.ndarray:
    min_m = 1
    max_m = max(2, sample_count // 10)
    raw = np.unique(np.logspace(0, math.log10(max_m), 80).astype(int))
    return raw[raw >= min_m]


def overlapping_allan_deviation(y: np.ndarray, rate_hz: float, m_values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    y = np.asarray(y, dtype=float)
    y = y[np.isfinite(y)]
    if y.size < 10:
        raise ValueError("Not enough finite samples")

    theta = np.cumsum(y) / rate_hz
    theta = np.concatenate(([0.0], theta))
    taus = []
    adevs = []
    n = y.size
    for m in m_values:
        if 2 * m >= n:
            continue
        diff = theta[2 * m :] - 2.0 * theta[m : n + 1 - m] + theta[: n + 1 - 2 * m]
        variance = np.mean(diff * diff) / (2.0 * (m / rate_hz) ** 2)
        if variance > 0 and np.isfinite(variance):
            taus.append(m / rate_hz)
            adevs.append(math.sqrt(variance))
    return np.asarray(taus), np.asarray(adevs)


def fit_region(taus: np.ndarray, adevs: np.ndarray, target_slope: float, min_tau: float | None = None) -> tuple[float, float, float, float]:
    log_tau = np.log10(taus)
    log_adev = np.log10(adevs)
    best: tuple[float, float, float, float] | None = None
    min_points = 5

    for start in range(0, max(1, len(taus) - min_points + 1)):
        for end in range(start + min_points, len(taus) + 1):
            if min_tau is not None and taus[start] < min_tau:
                continue
            x = log_tau[start:end]
            y = log_adev[start:end]
            slope, intercept = np.polyfit(x, y, 1)
            pred = slope * x + intercept
            rmse = float(np.sqrt(np.mean((y - pred) ** 2)))
            slope_error = abs(float(slope) - target_slope)
            score = slope_error + 0.25 * rmse - 0.002 * (end - start)
            candidate = (score, float(slope), float(intercept), float(rmse), float(taus[start]), float(taus[end - 1]))
            if best is None or candidate[0] < best[0]:
                best = candidate

    if best is None:
        raise ValueError("Could not fit Allan region")
    _, slope, intercept, rmse, tau_start, tau_end = best
    return slope, intercept, rmse, tau_start, tau_end


def estimate_axis(taus: np.ndarray, adevs: np.ndarray) -> dict[str, float]:
    white_slope, white_intercept, white_rmse, white_start, white_end = fit_region(taus, adevs, -0.5)
    noise_density = 10.0 ** white_intercept

    result = {
        "noise_density": noise_density,
        "white_slope": white_slope,
        "white_rmse": white_rmse,
        "white_tau_start": white_start,
        "white_tau_end": white_end,
    }

    long_enough = taus[-1] >= 30.0 and np.count_nonzero(taus >= 10.0) >= 5
    if long_enough:
        rw_slope, rw_intercept, rw_rmse, rw_start, rw_end = fit_region(taus, adevs, 0.5, min_tau=10.0)
        random_walk = (10.0 ** rw_intercept) * math.sqrt(3.0)
        result.update(
            {
                "random_walk": random_walk,
                "rw_slope": rw_slope,
                "rw_rmse": rw_rmse,
                "rw_tau_start": rw_start,
                "rw_tau_end": rw_end,
            }
        )
    else:
        result.update(
            {
                "random_walk": float("nan"),
                "rw_slope": float("nan"),
                "rw_rmse": float("nan"),
                "rw_tau_start": float("nan"),
                "rw_tau_end": float("nan"),
            }
        )
    return result


def median_finite(values: list[float]) -> float:
    finite = [v for v in values if np.isfinite(v)]
    return float(np.median(finite)) if finite else float("nan")


def write_allan_csv(path: Path, curves: dict[str, tuple[np.ndarray, np.ndarray]]) -> None:
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["signal", "tau_sec", "allan_deviation"])
        for signal, (taus, adevs) in curves.items():
            for tau, adev in zip(taus, adevs):
                writer.writerow([signal, f"{tau:.9g}", f"{adev:.12g}"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path, help="Input IMU CSV file")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "results",
        help="Directory to write output files",
    )
    parser.add_argument("--name", default="imu", help="Base name for output files")
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    t, values = read_csv(args.csv)
    dt = np.diff(t)
    dt = dt[np.isfinite(dt) & (dt > 0)]
    if dt.size == 0:
        raise SystemExit("Could not estimate sample rate from timestamps.")

    rate_hz = 1.0 / float(np.median(dt))
    duration = float(t[-1] - t[0])
    m_values = cluster_sizes(t.size, rate_hz)

    print(f"Samples: {t.size}")
    print(f"Duration: {duration:.2f} s ({duration / 3600.0:.2f} h)")
    print(f"Estimated rate: {rate_hz:.3f} Hz")
    if duration < 3 * 3600:
        print("WARNING: duration is below 3 hours. Random-walk estimates are not final-quality.")

    gyro_rms = math.sqrt(float(np.mean(values["gx"] ** 2 + values["gy"] ** 2 + values["gz"] ** 2)))
    accel_norm = np.sqrt(values["ax"] ** 2 + values["ay"] ** 2 + values["az"] ** 2)
    accel_norm_std = float(np.std(accel_norm))
    accel_norm_mean = float(np.mean(accel_norm))
    stationary_warning = gyro_rms > 0.03 or accel_norm_std > 0.15
    print(f"Gyro vector RMS: {gyro_rms:.6g} rad/s")
    print(f"Accel norm mean/std: {accel_norm_mean:.6g} / {accel_norm_std:.6g} m/s^2")
    if stationary_warning:
        print("WARNING: IMU does not look stationary. Do not use these values for calibration.")

    curves: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    estimates: dict[str, dict[str, float]] = {}
    for signal in ("gx", "gy", "gz", "ax", "ay", "az"):
        taus, adevs = overlapping_allan_deviation(values[signal], rate_hz, m_values)
        curves[signal] = (taus, adevs)
        estimates[signal] = estimate_axis(taus, adevs)

    gyro_noise = median_finite([estimates[f"g{axis}"]["noise_density"] for axis in AXES])
    accel_noise = median_finite([estimates[f"a{axis}"]["noise_density"] for axis in AXES])
    gyro_rw = median_finite([estimates[f"g{axis}"]["random_walk"] for axis in AXES])
    accel_rw = median_finite([estimates[f"a{axis}"]["random_walk"] for axis in AXES])

    allan_csv = args.output_dir / f"{args.name}_allan_curve.csv"
    write_allan_csv(allan_csv, curves)

    result_path = args.output_dir / f"{args.name}_kalibr_imu_noise.yaml"
    with result_path.open("w") as f:
        f.write("# Stochastic noise values from Allan deviation analysis.\n")
        f.write(f"# Source CSV: {args.csv}\n")
        f.write(f"# Duration: {duration:.2f} s, estimated_rate: {rate_hz:.3f} Hz\n")
        f.write(f"# Gyro vector RMS: {gyro_rms:.12g} rad/s\n")
        f.write(f"# Accel norm mean/std: {accel_norm_mean:.12g} / {accel_norm_std:.12g} m/s^2\n")
        if duration < 3 * 3600:
            f.write("# WARNING: recording is shorter than 3 hours; use only as a pipeline test.\n")
        if stationary_warning:
            f.write("# WARNING: IMU does not look stationary; do not use these values for calibration.\n")
        f.write("accelerometer_noise_density: {:.12g}\n".format(accel_noise))
        f.write("accelerometer_random_walk: {:.12g}\n".format(accel_rw))
        f.write("gyroscope_noise_density: {:.12g}\n".format(gyro_noise))
        f.write("gyroscope_random_walk: {:.12g}\n".format(gyro_rw))
        f.write("\n# Per-axis diagnostics\n")
        for signal in ("gx", "gy", "gz", "ax", "ay", "az"):
            est = estimates[signal]
            f.write(f"# {signal}: noise_density={est['noise_density']:.12g}, ")
            f.write(f"white_slope={est['white_slope']:.3f}, tau=[{est['white_tau_start']:.3g}, {est['white_tau_end']:.3g}] s, ")
            f.write(f"random_walk={est['random_walk']:.12g}, ")
            f.write(f"rw_slope={est['rw_slope']:.3f}, tau=[{est['rw_tau_start']:.3g}, {est['rw_tau_end']:.3g}] s\n")

    print(f"Wrote Allan curve CSV: {allan_csv}")
    print(f"Wrote Kalibr noise YAML: {result_path}")
    print("\nEstimated stochastic parameters:")
    print(f"accelerometer_noise_density: {accel_noise:.12g}")
    print(f"accelerometer_random_walk: {accel_rw:.12g}")
    print(f"gyroscope_noise_density: {gyro_noise:.12g}")
    print(f"gyroscope_random_walk: {gyro_rw:.12g}")


if __name__ == "__main__":
    main()
