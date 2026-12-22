"""Command-line entry point (system design §3, §10).

Exit codes: 0 success, 1 startup error, 2 usage error (argparse), 3 max-tick guard.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from .config import ALGORITHMS, DEFAULT_MAX_TICKS, DEFAULT_OUTPUT_DIR, SimulationConfig
from .errors import ConfigError, InputFileError, SimulationGuardError
from .output import (
    PASSENGER_STATS_FILE,
    POSITIONS_FILE,
    REJECTED_FILE,
    PositionLogWriter,
    format_config,
    format_requests,
    format_results,
    write_passenger_stats,
    write_rejected,
)
from .request_loader import load_requests
from .simulation import Simulation

EXIT_OK = 0
EXIT_STARTUP_ERROR = 1
EXIT_GUARD = 3


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line parser.

    Returns:
        A parser with required ``--input``, ``--elevators``, ``--floors``,
        ``--capacity``, ``--algorithm`` and optional ``--output-dir``, ``--max-ticks``.
    """
    parser = argparse.ArgumentParser(
        prog="python -m elevator_sim",
        description="Discrete-time destination-dispatch elevator simulation.",
    )
    parser.add_argument("--input", required=True, type=Path,
                        help="request CSV with header time,id,source,dest")
    parser.add_argument("--elevators", required=True, type=int, help="number of elevators (>= 1)")
    parser.add_argument("--floors", required=True, type=int, help="number of floors N (>= 2)")
    parser.add_argument("--capacity", required=True, type=int,
                        help="maximum passengers per elevator (>= 1)")
    parser.add_argument("--algorithm", required=True, type=str,
                        help=f"scheduling algorithm: {', '.join(ALGORITHMS)} (case-insensitive)")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR,
                        help=f"directory for CSV output (default: {DEFAULT_OUTPUT_DIR})")
    parser.add_argument("--max-ticks", type=int, default=DEFAULT_MAX_TICKS,
                        help=f"safety limit on simulation time (default: {DEFAULT_MAX_TICKS})")
    return parser


def _error(message: str) -> None:
    """Print ``Error: <message>`` to standard error.

    Args:
        message: The error text.

    Returns:
        None.
    """
    print(f"Error: {message}", file=sys.stderr)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the simulator from the command line.

    Args:
        argv: Command-line arguments without the program name. Uses ``sys.argv``
            when None.

    Returns:
        Exit code: 0 on success, 1 on a startup error (bad config, bad input file,
        output directory not creatable), 3 when the max-tick guard fires.

    Raises:
        SystemExit: Raised by argparse with code 2 on usage errors (or 0 for ``--help``).
    """
    # Step 1: parse arguments.
    args = build_parser().parse_args(argv)  # usage errors exit with code 2

    # Step 2: build the config and load the request file.
    try:
        config = SimulationConfig(
            elevators=args.elevators,
            floors=args.floors,
            capacity=args.capacity,
            algorithm=args.algorithm,
            input_path=args.input,
            output_dir=args.output_dir,
            max_ticks=args.max_ticks,
        )
        load = load_requests(config.input_path, config.floors, config.max_ticks)
    except (ConfigError, InputFileError) as exc:
        _error(str(exc))
        return EXIT_STARTUP_ERROR

    # Step 3: make sure the output directory exists.
    out = config.output_dir
    try:
        out.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        _error(f"cannot create output directory {out}: {exc}")
        return EXIT_STARTUP_ERROR

    positions_path = out / POSITIONS_FILE
    stats_path = out / PASSENGER_STATS_FILE
    rejected_path = out / REJECTED_FILE

    # Step 4: print the config and request summary, and write rejected rows.
    print(format_config(config))
    print(format_requests(load, rejected_path))
    write_rejected(rejected_path, load.rejected)

    # Step 5: run the simulation, streaming positions to the CSV.
    try:
        with PositionLogWriter(positions_path, config.elevators) as position_log:
            result = Simulation(config, load.accepted, position_sink=position_log).run()
    except SimulationGuardError as exc:
        _error(f"{exc} (partial position log kept at {positions_path})")
        return EXIT_GUARD

    # Step 6: write passenger statistics and print the results.
    write_passenger_stats(stats_path, result.completed)
    print(format_results(result))
    print(f"\nOutput files: {positions_path}, {stats_path}, {rejected_path}")
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
