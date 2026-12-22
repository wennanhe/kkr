"""Run all three scheduling algorithms on the same input and print a comparison table.

Example:
  python scripts/compare_algorithms.py --input data/mixed_traffic.csv \
      --elevators 4 --floors 30 --capacity 8
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from elevator_sim.config import ALGORITHMS, DEFAULT_MAX_TICKS, SimulationConfig  # noqa: E402
from elevator_sim.metrics import summarize  # noqa: E402
from elevator_sim.request_loader import load_requests  # noqa: E402
from elevator_sim.simulation import Simulation  # noqa: E402


def fmt(value) -> str:
    if value is None:
        return "N/A"
    return f"{value:.2f}" if isinstance(value, float) else str(value)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare the three scheduling algorithms.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--elevators", type=int, required=True)
    parser.add_argument("--floors", type=int, required=True)
    parser.add_argument("--capacity", type=int, required=True)
    parser.add_argument("--max-ticks", type=int, default=DEFAULT_MAX_TICKS)
    args = parser.parse_args()

    load = load_requests(args.input, args.floors, args.max_ticks)
    print(f"Input: {args.input} | accepted {len(load.accepted)} | rejected {len(load.rejected)}")
    print(f"Elevators {args.elevators} | Floors {args.floors} | Capacity {args.capacity}\n")
    header = f"{'Algorithm':<13}{'avg total':>10}{'max total':>10}{'avg wait':>10}{'max wait':>10}{'avg travel':>11}{'end T':>7}"
    print(header)
    print("-" * len(header))
    for algorithm in ALGORITHMS:
        config = SimulationConfig(
            elevators=args.elevators, floors=args.floors, capacity=args.capacity,
            algorithm=algorithm, max_ticks=args.max_ticks,
        )
        # Fresh passenger objects for every run.
        passengers = load_requests(args.input, args.floors, args.max_ticks).accepted
        result = Simulation(config, passengers).run()
        s = summarize(result.completed)
        print(
            f"{algorithm:<13}{fmt(s['Total time'].average):>10}{fmt(s['Total time'].maximum):>10}"
            f"{fmt(s['Wait time'].average):>10}{fmt(s['Wait time'].maximum):>10}"
            f"{fmt(s['Travel time'].average):>11}{result.end_time:>7}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
