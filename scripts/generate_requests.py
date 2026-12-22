"""Generate a reproducible request CSV for experiments.

Profiles:
  up_peak    most trips start at the lobby (floor 1) and go up (morning)
  down_peak  most trips go down to the lobby (evening)
  mixed      a blend of lobby trips and random inter-floor trips

Example:
  python scripts/generate_requests.py --profile mixed --count 300 --floors 30 \
      --duration 600 --seed 7 --output data/mixed_traffic.csv
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path


def random_trip(rng: random.Random, profile: str, floors: int):
    roll = rng.random()
    if profile == "up_peak":
        lobby_up, lobby_down = 0.85, 0.05
    elif profile == "down_peak":
        lobby_up, lobby_down = 0.05, 0.85
    else:
        lobby_up, lobby_down = 0.35, 0.35
    if roll < lobby_up:
        return 1, rng.randint(2, floors)
    if roll < lobby_up + lobby_down:
        return rng.randint(2, floors), 1
    source = rng.randint(1, floors)
    dest = rng.randint(1, floors - 1)
    if dest >= source:
        dest += 1
    return source, dest


def generate(profile: str, count: int, floors: int, duration: int, seed: int):
    rng = random.Random(seed)
    times = sorted(rng.randint(0, duration) for _ in range(count))
    for index, t in enumerate(times, start=1):
        source, dest = random_trip(rng, profile, floors)
        yield t, f"p{index}", source, dest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", choices=["up_peak", "down_peak", "mixed"], default="mixed")
    parser.add_argument("--count", type=int, default=300)
    parser.add_argument("--floors", type=int, default=30)
    parser.add_argument("--duration", type=int, default=600, help="requests arrive in [0, duration]")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time", "id", "source", "dest"])
        writer.writerows(generate(args.profile, args.count, args.floors, args.duration, args.seed))
    print(f"wrote {args.count} requests to {args.output}")


if __name__ == "__main__":
    main()
