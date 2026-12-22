"""Independent checker for a finished run.

It reads only the input CSV and the three output CSVs (never the simulator's objects),
so it is a black-box check of the program's observable behavior.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List


def read_csv(path: Path) -> List[List[str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))


def data_row_count(input_path: Path) -> int:
    rows = read_csv(input_path)[1:]
    return sum(1 for r in rows if r and any(cell.strip() for cell in r))


def check_run(input_path: Path, out_dir: Path, floors: int, capacity: int) -> List[str]:
    """Return a list of violations (empty list means the run is consistent)."""
    problems: List[str] = []
    positions = read_csv(out_dir / "elevator_positions.csv")
    stats = read_csv(out_dir / "passenger_stats.csv")
    rejected = read_csv(out_dir / "rejected_requests.csv")

    header, rows = positions[0], positions[1:]
    elevators = len(header) - 1
    log: Dict[int, List[int]] = {}
    for i, row in enumerate(rows):
        t = int(row[0])
        if t != i:
            problems.append(f"position log not contiguous at row {i}: time {t}")
            break
        floors_now = [int(x) for x in row[1:]]
        if any(not 1 <= f <= floors for f in floors_now):
            problems.append(f"floor out of range at T={t}")
        if t > 0 and any(abs(a - b) > 1 for a, b in zip(floors_now, log[t - 1])):
            problems.append(f"elevator moved more than one floor at T={t}")
        log[t] = floors_now
    if rows and log.get(0) != [1] * elevators:
        problems.append("elevators do not start at floor 1")

    completed = stats[1:]
    onboard_intervals: Dict[int, List[tuple]] = {e: [] for e in range(1, elevators + 1)}
    for r in completed:
        pid, req, pick, drop, wait, travel, total, eid = r
        req, pick, drop, wait, travel, total, eid = map(int, (req, pick, drop, wait, travel, total, eid))
        if not (req <= pick < drop):
            problems.append(f"{pid}: times out of order")
        if wait != pick - req or travel != drop - pick or total != drop - req:
            problems.append(f"{pid}: metric arithmetic wrong")
        if wait + travel != total:
            problems.append(f"{pid}: wait + travel != total")
        src = log.get(pick, [None] * elevators)[eid - 1]
        dst = log.get(drop, [None] * elevators)[eid - 1]
        if src is None or dst is None:
            problems.append(f"{pid}: pickup/dropoff tick missing from log")
            continue
        if abs(dst - src) != travel:
            problems.append(f"{pid}: travel {travel} != floor distance {abs(dst - src)} (no detours expected)")
        onboard_intervals[eid].append((pick, drop))
        # remember floors for input comparison
        r.append(str(src)); r.append(str(dst))

    # Compare pickup/dropoff floors with the request file.
    rejected_lines = {int(r[0]) for r in rejected[1:]}
    requests = {
        row[1].strip(): [cell.strip() for cell in row]
        for line_number, row in enumerate(read_csv(input_path), start=1)
        if line_number > 1 and line_number not in rejected_lines and len(row) == 4
    }
    if len(requests) != len(completed):
        problems.append(f"{len(requests)} accepted input rows but {len(completed)} completed passengers")
    for r in completed:
        pid = r[0]
        if pid in requests and len(r) == 10:
            source, dest = int(requests[pid][2]), int(requests[pid][3])
            if int(r[8]) != source or int(r[9]) != dest:
                problems.append(f"{pid}: car at {r[8]}->{r[9]} but request was {source}->{dest}")

    # Capacity from the outside: passengers with pickup <= t < dropoff are on board at t.
    for eid, intervals in onboard_intervals.items():
        events = sorted([(p, 1) for p, _ in intervals] + [(d, -1) for _, d in intervals])
        load = peak = 0
        for _, delta in sorted(events, key=lambda e: (e[0], e[1])):  # alight before board at same t
            load += delta
            peak = max(peak, load)
        if peak > capacity:
            problems.append(f"E{eid}: {peak} passengers on board, capacity {capacity}")

    if completed:
        last_drop = max(int(r[3]) for r in completed)
        if rows and int(rows[-1][0]) != last_drop:
            problems.append(f"last log row T={rows[-1][0]} != last dropoff T={last_drop}")
    elif len(rows) != 1:
        problems.append("no completed passengers but log has more than the T=0 row")

    total_rows = data_row_count(input_path)
    if len(completed) + len(rejected[1:]) != total_rows:
        problems.append(
            f"accounting: {len(completed)} completed + {len(rejected) - 1} rejected != {total_rows} rows"
        )
    return problems
