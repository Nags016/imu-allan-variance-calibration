#!/usr/bin/env python3
"""Extract sensor_msgs/Imu samples from a ROS 2 bag into CSV.

This uses the Python rosbags package, so it does not need a sourced ROS shell.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from rosbags.highlevel import AnyReader
from rosbags.typesys import Stores, get_typestore


def stamp_to_ns(msg: object, fallback_ns: int) -> int:
    stamp = getattr(getattr(msg, "header", None), "stamp", None)
    sec = getattr(stamp, "sec", 0)
    nsec = getattr(stamp, "nanosec", 0)
    if sec or nsec:
        return int(sec) * 1_000_000_000 + int(nsec)
    return int(fallback_ns)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("bag", type=Path, help="ROS 2 bag directory containing metadata.yaml")
    parser.add_argument("--topic", default="/camera/imu", help="IMU topic to extract")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "imu.csv",
        help="Path to output CSV file",
    )
    args = parser.parse_args()

    if not (args.bag / "metadata.yaml").exists():
        raise SystemExit(f"Not a ROS 2 bag directory: {args.bag}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    typestore = get_typestore(Stores.ROS2_JAZZY)

    count = 0
    first_ns: int | None = None
    last_ns: int | None = None

    with AnyReader([args.bag], default_typestore=typestore) as reader:
        connections = [c for c in reader.connections if c.topic == args.topic]
        if not connections:
            available = "\n".join(f"  {c.topic} ({c.msgtype})" for c in reader.connections)
            raise SystemExit(f"Topic {args.topic!r} not found. Available topics:\n{available}")

        with args.output.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["t_sec", "gx", "gy", "gz", "ax", "ay", "az"])
            for connection, bag_time_ns, rawdata in reader.messages(connections=connections):
                msg = reader.deserialize(rawdata, connection.msgtype)
                t_ns = stamp_to_ns(msg, bag_time_ns)
                if first_ns is None:
                    first_ns = t_ns
                last_ns = t_ns
                writer.writerow(
                    [
                        f"{(t_ns - first_ns) * 1e-9:.9f}",
                        f"{msg.angular_velocity.x:.12g}",
                        f"{msg.angular_velocity.y:.12g}",
                        f"{msg.angular_velocity.z:.12g}",
                        f"{msg.linear_acceleration.x:.12g}",
                        f"{msg.linear_acceleration.y:.12g}",
                        f"{msg.linear_acceleration.z:.12g}",
                    ]
                )
                count += 1

    if count < 2 or first_ns is None or last_ns is None:
        raise SystemExit("No IMU samples extracted.")

    duration = (last_ns - first_ns) * 1e-9
    rate = (count - 1) / duration if duration > 0 else 0.0
    print(f"Wrote {count} IMU samples to {args.output}")
    print(f"Duration: {duration:.2f} s, estimated rate: {rate:.2f} Hz")


if __name__ == "__main__":
    main()
