"""CSV writers and the terminal report (system design §9)."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import List, Optional, TextIO

from .config import SimulationConfig
from .metrics import Stat, summarize
from .models import Passenger, RejectedRow
from .request_loader import LoadResult
from .simulation import SimulationResult

POSITIONS_FILE = "elevator_positions.csv"
PASSENGER_STATS_FILE = "passenger_stats.csv"
REJECTED_FILE = "rejected_requests.csv"
MAX_REJECTIONS_SHOWN = 5


class PositionLogWriter:
    """Streams one row per tick: time,E1,E2,...,EM (no large in-memory log)."""

    def __init__(self, path: Path, elevator_count: int) -> None:
        """Open the log file and write its header.

        Args:
            path: Output CSV path.
            elevator_count: Number of elevators (one column each).

        Returns:
            None.

        Raises:
            OSError: If the file cannot be opened for writing.
        """
        self.path = path
        self._handle: Optional[TextIO] = path.open("w", encoding="utf-8", newline="")
        self._writer = csv.writer(self._handle)
        self._writer.writerow(["time"] + [f"E{i}" for i in range(1, elevator_count + 1)])

    def __call__(self, t: int, floors: List[int]) -> None:
        """Write one row; lets the writer be used as the simulation's position sink.

        Args:
            t: Current tick.
            floors: Floor of each elevator, in ID order.

        Returns:
            None.
        """
        self._writer.writerow([t] + floors)

    def close(self) -> None:
        """Close the file. Safe to call more than once.

        Returns:
            None.
        """
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    def __enter__(self) -> "PositionLogWriter":
        """Enter a ``with`` block.

        Returns:
            This writer.
        """
        return self

    def __exit__(self, *exc) -> None:
        """Leave a ``with`` block and close the file, even after an exception.

        Args:
            *exc: Exception type, value and traceback (ignored).

        Returns:
            None, so any exception is propagated.
        """
        self.close()


def write_passenger_stats(path: Path, completed: List[Passenger]) -> None:
    """Write one row per completed passenger, sorted by input line.

    Args:
        path: Output CSV path.
        completed: Passengers who have arrived.

    Returns:
        None.

    Raises:
        OSError: If the file cannot be written.
    """
    rows = sorted(completed, key=lambda p: p.input_line)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "passenger_id", "request_time", "pickup_time", "dropoff_time",
            "wait_time", "travel_time", "total_time", "elevator_id",
        ])
        for p in rows:
            writer.writerow([
                p.id, p.request_time, p.pickup_time, p.dropoff_time,
                p.wait_time, p.travel_time, p.total_time, p.elevator_id,
            ])


def write_rejected(path: Path, rejected: List[RejectedRow]) -> None:
    """Write every rejected input row with its reason (header only if none).

    Args:
        path: Output CSV path.
        rejected: Rows that failed validation.

    Returns:
        None.

    Raises:
        OSError: If the file cannot be written.
    """
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["line_number", "time", "id", "source", "dest", "reason"])
        for row in rejected:
            # Short rows are padded with empty strings so every line has 6 columns.
            writer.writerow(
                [row.line_number] + [row.field_or_empty(i) for i in range(4)] + [row.reason]
            )


# ----- terminal report ----------------------------------------------------------
def format_config(config: SimulationConfig) -> str:
    """Build the "Configuration" section of the terminal report.

    Args:
        config: The run configuration.

    Returns:
        Multi-line text with algorithm, elevators, floors, capacity, max ticks and input path.
    """
    return "\n".join([
        "=== Configuration ===",
        f"Algorithm: {config.algorithm} | Elevators: {config.elevators} | "
        f"Floors: {config.floors} | Capacity: {config.capacity} | Max ticks: {config.max_ticks}",
        f"Input: {config.input_path}",
    ])


def format_requests(load: LoadResult, rejected_path: Path) -> str:
    """Build the "Requests" section of the terminal report.

    Args:
        load: Result of loading the request file.
        rejected_path: Path of the rejected-rows CSV, mentioned when rows were rejected.

    Returns:
        Multi-line text with row counts and up to ``MAX_REJECTIONS_SHOWN`` rejection reasons.
    """
    lines = [
        "",
        "=== Requests ===",
        f"Rows read: {load.rows_read} | Accepted: {len(load.accepted)} | "
        f"Rejected: {len(load.rejected)}"
        + (f" (see {rejected_path})" if load.rejected else ""),
    ]
    # Show only the first few reasons; the CSV has the full list.
    for row in load.rejected[:MAX_REJECTIONS_SHOWN]:
        lines.append(f"  line {row.line_number}: {row.reason}")
    if len(load.rejected) > MAX_REJECTIONS_SHOWN:
        lines.append(f"  ... {len(load.rejected) - MAX_REJECTIONS_SHOWN} more")
    return "\n".join(lines)


def _cell(value) -> str:
    """Format a statistic for the results table.

    Args:
        value: An int, a float, or None.

    Returns:
        ``"N/A"`` for None, two decimals for a float, otherwise ``str(value)``.
    """
    if value is None:
        return "N/A"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def format_results(result: SimulationResult) -> str:
    """Build the "Results" and "Observations" sections of the terminal report.

    Args:
        result: The finished simulation result.

    Returns:
        Multi-line text with the end time, min/max/avg time table, per-elevator
        statistics, the longest wait and total time, and the queue peak.
    """
    # Step 1: overall result and the time statistics table.
    summary = summarize(result.completed)
    lines = [
        "",
        "=== Results ===",
        f"Simulation ended at T={result.end_time} | Completed passengers: {len(result.completed)}",
        f"{'':<12}{'min':>8}{'max':>8}{'avg':>10}",
    ]
    for name, stat in summary.items():
        lines.append(
            f"{name:<12}{_cell(stat.minimum):>8}{_cell(stat.maximum):>8}{_cell(stat.average):>10}"
        )

    # Step 2: per-elevator statistics.
    lines += ["", "=== Observations ===", f"{'Elevator':<10}{'Served':>8}{'Floors travelled':>18}"]
    for e in result.elevators:
        lines.append(f"{'E' + str(e.id):<10}{e.passengers_served:>8}{e.floors_travelled:>18}")
    # Step 3: worst-case passengers; ties go to the earlier input line.
    if result.completed:
        longest_wait = max(result.completed, key=lambda p: (p.wait_time, -p.input_line))
        longest_total = max(result.completed, key=lambda p: (p.total_time, -p.input_line))
        lines.append(
            f"Longest wait: {longest_wait.id} ({longest_wait.wait_time} ticks) | "
            f"Longest total: {longest_total.id} ({longest_total.total_time} ticks)"
        )
    # Step 4: queue peak.
    lines.append(
        f"Peak waiting-queue length (unassigned passengers): {result.peak_queue_length}"
        + (f" at T={result.peak_queue_time}" if result.peak_queue_length else "")
    )
    return "\n".join(lines)


__all__ = [
    "POSITIONS_FILE", "PASSENGER_STATS_FILE", "REJECTED_FILE",
    "PositionLogWriter", "write_passenger_stats", "write_rejected",
    "format_config", "format_requests", "format_results", "Stat",
]
