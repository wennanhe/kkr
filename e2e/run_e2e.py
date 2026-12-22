"""End-to-end (black-box) tests.

Every case writes a request file to e2e/inputs/, runs the program exactly as a user
would (`python -m elevator_sim ...` in a subprocess), and checks the exit code, the
terminal output, and the CSV files. Runs that complete are also verified by the
independent checker in check_outputs.py.

Usage (from the project root):
    python e2e/run_e2e.py
"""

from __future__ import annotations

import csv
import filecmp
import json
import os
import platform
import random
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
E2E = ROOT / "e2e"
INPUTS = E2E / "inputs"
OUTPUTS = E2E / "outputs"
sys.path.insert(0, str(E2E))

# Make `python -m elevator_sim` resolve to src/ whether or not the package is installed.
ENV = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [str(ROOT / "src"), os.environ.get("PYTHONPATH")])))

from check_outputs import check_run, read_csv  # noqa: E402

HEADER = "time,id,source,dest\n"


@dataclass
class Ctx:
    case: "Case"
    input_path: Path
    out_dir: Path
    exit_code: int
    stdout: str
    stderr: str
    seconds: float

    def stats(self) -> Dict[str, tuple]:
        """passenger_id -> (request, pickup, dropoff, elevator_id)"""
        rows = read_csv(self.out_dir / "passenger_stats.csv")[1:]
        return {r[0]: (int(r[1]), int(r[2]), int(r[3]), int(r[7])) for r in rows}

    def rejected(self) -> List[List[str]]:
        return read_csv(self.out_dir / "rejected_requests.csv")[1:]

    def positions(self) -> List[List[str]]:
        return read_csv(self.out_dir / "elevator_positions.csv")


Check = Callable[[Ctx], List[str]]


@dataclass
class Case:
    id: str
    category: str
    title: str
    input_text: Optional[str]          # None: use input_file as is
    args: Dict[str, str]
    expect_exit: int = 0
    check: Optional[Check] = None
    input_file: Optional[str] = None   # existing file relative to ROOT
    verify_outputs: bool = True        # run the independent checker when exit code is 0
    extra_argv: List[str] = field(default_factory=list)


# ----- expectation helpers ------------------------------------------------------
def expect_stats(expected: Dict[str, tuple]) -> Check:
    def check(ctx: Ctx) -> List[str]:
        actual = ctx.stats()
        problems = []
        for pid, want in expected.items():
            got = actual.get(pid)
            if got is None:
                problems.append(f"{pid} missing from passenger_stats.csv")
            elif got[: len(want)] != want:
                problems.append(f"{pid}: expected {want}, got {got[:len(want)]}")
        if set(actual) != set(expected):
            problems.append(f"completed set {sorted(actual)} != expected {sorted(expected)}")
        return problems
    return check


def expect_in_stderr(*texts: str) -> Check:
    def check(ctx: Ctx) -> List[str]:
        return [f"stderr lacks {t!r}" for t in texts if t not in ctx.stderr]
    return check


def expect_in_stdout(*texts: str) -> Check:
    def check(ctx: Ctx) -> List[str]:
        return [f"stdout lacks {t!r}" for t in texts if t not in ctx.stdout]
    return check


def expect_no_output_dir(ctx: Ctx) -> List[str]:
    return [f"output directory {ctx.out_dir} was created"] if ctx.out_dir.exists() else []


def combine(*checks: Check) -> Check:
    def check(ctx: Ctx) -> List[str]:
        problems: List[str] = []
        for c in checks:
            problems += c(ctx)
        return problems
    return check


# ----- generated inputs ---------------------------------------------------------
def burst_input(count: int, floors: int, window: int, seed: int) -> str:
    rng = random.Random(seed)
    times = sorted(rng.randint(0, window) for _ in range(count))
    lines = [HEADER.strip()]
    for i, t in enumerate(times):
        a = rng.randint(1, floors)
        b = rng.randint(1, floors - 1)
        b = b + 1 if b >= a else b
        lines.append(f"{t},p{i},{a},{b}")
    return "\n".join(lines) + "\n"


PDF = HEADER + "0,passenger1,1,51\n0,passenger2,1,37\n10,passenger3,20,1\n"
PDF_TIMES = {"passenger1": (0, 0, 50), "passenger2": (0, 0, 36), "passenger3": (10, 29, 48)}

INVALID_MIX = HEADER + (
    "0,ok1,1,5\n"        # line 2  valid
    "0,a,1\n"            # line 3  3 columns
    "0,,1,5\n"           # line 4  empty id
    "x,b,1,5\n"          # line 5  time not integer
    "-1,c,1,5\n"         # line 6  negative time
    "0,d,0,5\n"          # line 7  floor out of range
    "0,e,3,3\n"          # line 8  source == dest
    "0,ok1,2,6\n"        # line 9  duplicate id
    "2,ok2,5,1\n"        # line 10 valid
    "1,f,1,5\n"          # line 11 earlier than previous accepted time
    "20000,g,1,5\n"      # line 12 above max ticks
    "3,ok3,4,9\n"        # line 13 valid
    "0,h,1,5,extra\n"    # line 14 5 columns
)
INVALID_EXPECTED = {
    3: "expected 4 columns, got 3",
    4: "empty passenger id",
    5: "time is not an integer",
    6: "negative request time",
    7: "source/dest floor out of range 1..10",
    8: "source equals destination",
    9: "duplicate passenger id (first seen on line 2)",
    11: "request time 1 earlier than previous accepted time 2",
    12: "request time 20000 exceeds max ticks 10000",
    14: "expected 4 columns, got 5",
}


def check_invalid_mix(ctx: Ctx) -> List[str]:
    got = {int(r[0]): r[5] for r in ctx.rejected()}
    problems = [f"line {k}: expected {v!r}, got {got.get(k)!r}" for k, v in INVALID_EXPECTED.items()
                if got.get(k) != v]
    if set(got) != set(INVALID_EXPECTED):
        problems.append(f"rejected lines {sorted(got)} != {sorted(INVALID_EXPECTED)}")
    if sorted(ctx.stats()) != ["ok1", "ok2", "ok3"]:
        problems.append(f"completed {sorted(ctx.stats())} != ['ok1','ok2','ok3']")
    return problems + expect_in_stdout("Rows read: 13 | Accepted: 3 | Rejected: 10")(ctx)


def check_all_rejected(ctx: Ctx) -> List[str]:
    problems = expect_in_stdout("Accepted: 0", "N/A")(ctx)
    if len(ctx.positions()) != 2:
        problems.append(f"position log should have header + T=0 only, has {len(ctx.positions())} rows")
    if len(ctx.rejected()) != 2:
        problems.append("expected 2 rejected rows")
    return problems


def check_guard(ctx: Ctx) -> List[str]:
    problems = expect_in_stderr("exceeded max ticks (20)", "partial position log")(ctx)
    rows = ctx.positions()
    if [r[0] for r in rows[1:]] != [str(t) for t in range(0, 21)]:
        problems.append("partial log should contain T=0..20")
    if (ctx.out_dir / "passenger_stats.csv").exists():
        problems.append("passenger_stats.csv should not be written when the guard fires")
    return problems


def check_idle_gap(ctx: Ctx) -> List[str]:
    rows = ctx.positions()[1:]
    problems = expect_stats({"late": (5, 5, 7)})(ctx)
    if [int(r[0]) for r in rows] != list(range(0, 8)):
        problems.append("log rows should be T=0..7")
    if any(r[1] != "1" for r in rows[:6]):
        problems.append("car should stay at floor 1 while idle (T=0..5)")
    return problems


def check_zone_many_cars(ctx: Ctx) -> List[str]:
    stats = ctx.stats()
    problems = []
    # Zones for N=5, M=10: E1..E5 one floor each; E6..E10 have no zone (fallback only).
    for pid, dest_home in (("to5", 5), ("to3", 3), ("to1", 1)):
        if stats[pid][3] != dest_home:
            problems.append(f"{pid} should go to E{dest_home}, got E{stats[pid][3]}")
    return problems


def run_pair_identical(case: Case, first: Ctx) -> List[str]:
    second_dir = OUTPUTS / f"{case.id}_second_run"
    shutil.rmtree(second_dir, ignore_errors=True)
    argv = build_argv(case, first.input_path, second_dir)
    subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, env=ENV)
    problems = []
    for name in ("elevator_positions.csv", "passenger_stats.csv", "rejected_requests.csv"):
        if not filecmp.cmp(first.out_dir / name, second_dir / name, shallow=False):
            problems.append(f"{name} differs between two identical runs")
    return problems


def expect_elevators(mapping: Dict[str, int]) -> Check:
    def check(ctx: Ctx) -> List[str]:
        stats = ctx.stats()
        return [f"{pid}: expected E{e}, got E{stats[pid][3]}" for pid, e in mapping.items()
                if stats[pid][3] != e]
    return check


# ----- cases --------------------------------------------------------------------
BASE = {"--elevators": "1", "--floors": "20", "--capacity": "4", "--algorithm": "NEAREST_CAR"}


def args(**overrides) -> Dict[str, str]:
    values = dict(BASE)
    values.update({f"--{k.replace('_', '-')}": str(v) for k, v in overrides.items()})
    return values


CASES: List[Case] = [
    # A. Functional behavior with hand-computed timelines
    Case("A01", "Functional", "PDF sample, Round Robin", PDF,
         args(elevators=3, floors=60, capacity=8, algorithm="ROUND_ROBIN"),
         check=combine(expect_stats(PDF_TIMES),
                       expect_elevators({"passenger1": 1, "passenger2": 2, "passenger3": 3}))),
    Case("A02", "Functional", "PDF sample, Nearest Car", PDF,
         args(elevators=3, floors=60, capacity=8, algorithm="NEAREST_CAR"),
         check=combine(expect_stats(PDF_TIMES),
                       expect_elevators({"passenger1": 1, "passenger2": 1, "passenger3": 2}))),
    Case("A03", "Functional", "PDF sample, Zone-based (destination zones)", PDF,
         args(elevators=3, floors=60, capacity=8, algorithm="ZONE_BASED"),
         check=combine(expect_stats(PDF_TIMES),
                       expect_elevators({"passenger1": 3, "passenger2": 2, "passenger3": 1}))),
    Case("A04", "Functional", "Same-tick pickup at the car's floor", HEADER + "0,q,1,10\n", args(),
         check=expect_stats({"q": (0, 0, 9)})),
    Case("A05", "Functional", "Turnaround: 5->1 boards on arrival tick", HEADER + "0,p,5,1\n", args(),
         check=expect_stats({"p": (0, 4, 8)})),
    Case("A06", "Functional", "Capacity reservation example A/B/C",
         HEADER + "0,A,10,12\n0,B,10,12\n0,C,1,5\n", args(capacity=2),
         check=expect_stats({"A": (0, 9, 11), "B": (0, 9, 11), "C": (0, 23, 27)})),
    Case("A07", "Functional", "Opposite-direction passenger served after reversal",
         HEADER + "0,a,1,10\n1,b,5,2\n", args(),
         check=expect_stats({"a": (0, 0, 9), "b": (1, 14, 17)})),
    Case("A08", "Functional", "Intermediate same-direction pickup",
         HEADER + "0,a,1,10\n1,b,5,8\n", args(),
         check=expect_stats({"a": (0, 0, 9), "b": (1, 4, 7)})),
    Case("A09", "Functional", "Idle gap: every tick is logged", HEADER + "5,late,1,3\n", args(),
         check=check_idle_gap),
    Case("A10", "Functional", "FIFO with capacity 1",
         HEADER + "0,a,1,3\n0,b,1,3\n0,c,1,3\n", args(capacity=1),
         check=expect_stats({"a": (0, 0, 2), "b": (0, 5, 7), "c": (0, 10, 12)})),
    Case("A11", "Functional", "Round Robin cycles over cars",
         HEADER + "".join(f"0,r{i},1,{i + 2}\n" for i in range(6)),
         args(elevators=3, algorithm="ROUND_ROBIN"),
         check=expect_elevators({f"r{i}": i % 3 + 1 for i in range(6)})),
    Case("A12", "Functional", "Zone-based maps by destination floor",
         HEADER + "0,z1,1,5\n0,z2,1,15\n0,z3,1,25\n0,z4,30,12\n0,z5,20,1\n",
         args(elevators=3, floors=30, algorithm="ZONE_BASED"),
         check=expect_elevators({"z1": 1, "z2": 2, "z3": 3, "z4": 2, "z5": 1})),
    Case("A13", "Functional", "Nearest Car chooses by position and direction",
         HEADER + "0,a,1,20\n10,b,12,15\n10,c,2,1\n", args(elevators=2),
         check=combine(expect_elevators({"a": 1, "b": 1, "c": 2}),
                       expect_stats({"a": (0, 0, 19), "b": (10, 11, 14), "c": (10, 11, 12)}))),
    Case("A14", "Functional", "Minimal building: 2 floors",
         HEADER + "0,u,1,2\n0,d,2,1\n1,u2,1,2\n", args(floors=2, capacity=1),
         # capacity 1: capacity freed at T is assignable at T+1 (AMB-30)
         check=expect_stats({"u": (0, 0, 1), "d": (0, 2, 3), "u2": (1, 4, 5)})),
    Case("A15", "Functional", "More cars than floors (Zone-based, M=10, N=5)",
         HEADER + "0,to5,1,5\n0,to3,1,3\n0,to1,4,1\n", args(elevators=10, floors=5, algorithm="ZONE_BASED"),
         check=check_zone_many_cars),

    # B. Input validation
    Case("B01", "Validation", "Ten kinds of invalid rows mixed with valid rows", INVALID_MIX,
         args(floors=10), check=check_invalid_mix),
    Case("B02", "Validation", "Excel-style file: BOM, CRLF, blank lines",
         "﻿time,id,source,dest\r\n0,a,1,5\r\n\r\n2,b,5,1\r\n", args(floors=10),
         check=expect_stats({"a": (0, 0, 4), "b": (2, 4, 8)})),
    Case("B03", "Validation", "All rows invalid: run with zero passengers",
         HEADER + "0,a,1,1\n0,b,1,99\n", args(), check=check_all_rejected),

    # C. Startup errors (exit 1, nothing written)
    Case("C01", "Startup error", "Empty file (0 bytes)", "", args(), expect_exit=1,
         check=combine(expect_in_stderr("request file is empty"), expect_no_output_dir)),
    Case("C02", "Startup error", "Header only", HEADER, args(), expect_exit=1,
         check=combine(expect_in_stderr("no data rows"), expect_no_output_dir)),
    Case("C03", "Startup error", "Wrong header", "t,id,from,to\n0,a,1,2\n", args(), expect_exit=1,
         check=combine(expect_in_stderr("invalid header"), expect_no_output_dir)),
    Case("C04", "Startup error", "Input file does not exist", None, args(), expect_exit=1,
         input_file="e2e/inputs/does_not_exist.csv",
         check=combine(expect_in_stderr("not found"), expect_no_output_dir)),
    Case("C05", "Startup error", "Floors = 1", PDF, args(floors=1), expect_exit=1,
         check=combine(expect_in_stderr("floor count must be >= 2"), expect_no_output_dir)),
    Case("C06", "Startup error", "Elevators = 0", PDF, args(elevators=0), expect_exit=1,
         check=combine(expect_in_stderr("elevator count must be >= 1"), expect_no_output_dir)),
    Case("C07", "Startup error", "Capacity = 0", PDF, args(capacity=0), expect_exit=1,
         check=combine(expect_in_stderr("capacity must be >= 1"), expect_no_output_dir)),
    Case("C08", "Startup error", "Unknown algorithm", PDF, args(algorithm="FASTEST"), expect_exit=1,
         check=combine(expect_in_stderr("unsupported algorithm"), expect_no_output_dir)),
    Case("C09", "Usage error", "Non-integer argument", PDF, args(elevators="three"), expect_exit=2,
         check=expect_in_stderr("invalid int value")),
    Case("C10", "Usage error", "Missing required argument", PDF,
         {k: v for k, v in args().items() if k != "--capacity"}, expect_exit=2,
         check=expect_in_stderr("--capacity")),

    # D. Safety guard
    Case("D01", "Safety guard", "--max-ticks 20 stops a longer run (exit 3)", PDF,
         args(elevators=3, floors=60, capacity=8, max_ticks=20), expect_exit=3, check=check_guard),
    Case("D02", "Safety guard", "Request near the 10,000 limit cannot finish (documented limitation)",
         HEADER + "9990,late,1,30\n", args(floors=30), expect_exit=3,
         check=expect_in_stderr("exceeded max ticks (10000)")),
    Case("D03", "Safety guard", "Same input with --max-ticks raised completes",
         HEADER + "9990,late,1,30\n", args(floors=30, max_ticks=20000),
         check=expect_stats({"late": (9990, 9990, 10019)})),

    # E. Realistic traffic, load, determinism (verified by the independent checker)
    *[
        Case(f"E0{i + 1}", "Traffic", f"{profile} traffic, {alg}", None,
             args(elevators=4, floors=30, capacity=8, algorithm=alg), input_file=f"data/{profile}.csv")
        for i, (profile, alg) in enumerate(
            [(p, a) for p in ("up_peak", "down_peak", "mixed")
             for a in ("ROUND_ROBIN", "NEAREST_CAR", "ZONE_BASED")]
        )
    ],
    Case("E10", "Load", "Overload: 2,000 passengers in 100 ticks, 4 cars x 4 seats",
         burst_input(2000, 20, 100, seed=11), args(elevators=4, capacity=4, max_ticks=200000),
         check=expect_in_stdout("Completed passengers: 2000")),
    Case("E11", "Determinism", "Two identical runs give byte-identical files", None,
         args(elevators=4, floors=30, capacity=8, algorithm="NEAREST_CAR"),
         input_file="data/mixed.csv", check=None),
    Case("E12", "Usability", "Lower-case algorithm name and nested output directory", PDF,
         args(elevators=3, floors=60, capacity=8, algorithm="zone_based"),
         check=expect_in_stdout("Algorithm: ZONE_BASED")),
]


# ----- runner -------------------------------------------------------------------
def build_argv(case: Case, input_path: Path, out_dir: Path) -> List[str]:
    argv = [sys.executable, "-m", "elevator_sim", "--input", str(input_path), "--output-dir", str(out_dir)]
    for key, value in case.args.items():
        argv += [key, value]
    return argv + case.extra_argv


def run_case(case: Case) -> dict:
    if case.input_text is not None:
        input_path = INPUTS / f"{case.id}.csv"
        input_path.write_bytes(case.input_text.encode("utf-8"))
    else:
        input_path = ROOT / case.input_file
    out_dir = OUTPUTS / case.id
    if case.id == "E12":
        out_dir = OUTPUTS / case.id / "nested" / "dir"
    shutil.rmtree(OUTPUTS / case.id, ignore_errors=True)

    started = time.perf_counter()
    proc = subprocess.run(build_argv(case, input_path, out_dir), cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", env=ENV)
    seconds = time.perf_counter() - started
    ctx = Ctx(case, input_path, out_dir, proc.returncode, proc.stdout, proc.stderr, seconds)

    problems: List[str] = []
    if proc.returncode != case.expect_exit:
        problems.append(f"exit code {proc.returncode}, expected {case.expect_exit}")
    else:
        if case.check:
            problems += case.check(ctx)
        if case.id == "E11":
            problems += run_pair_identical(case, ctx)
        if proc.returncode == 0 and case.verify_outputs:
            floors = int(case.args["--floors"])
            capacity = int(case.args["--capacity"])
            problems += [f"checker: {p}" for p in check_run(input_path, out_dir, floors, capacity)]

    if out_dir.exists():
        (out_dir / "stdout.txt").write_text(proc.stdout, encoding="utf-8")
        (out_dir / "stderr.txt").write_text(proc.stderr, encoding="utf-8")

    command = "python -m elevator_sim --input " + str(input_path.relative_to(ROOT)).replace("\\", "/") + \
        " " + " ".join(f"{k} {v}" for k, v in case.args.items())
    return {
        "id": case.id, "category": case.category, "title": case.title, "command": command,
        "expected_exit": case.expect_exit, "exit": proc.returncode, "seconds": round(seconds, 2),
        "passed": not problems, "problems": problems,
        "stdout_tail": proc.stdout.strip().splitlines()[-16:],
        "stderr": proc.stderr.strip(),
    }


def main() -> int:
    INPUTS.mkdir(parents=True, exist_ok=True)
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    results = [run_case(case) for case in CASES]
    passed = sum(r["passed"] for r in results)
    summary = {
        "python": platform.python_version(), "platform": platform.platform(),
        "total": len(results), "passed": passed, "failed": len(results) - passed, "results": results,
    }
    (E2E / "results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"{r['id']:<5}{status:<6}exit={r['exit']:<3}{r['seconds']:>6.2f}s  {r['title']}")
        for p in r["problems"]:
            print(f"        - {p}")
    print(f"\n{passed}/{len(results)} passed  (Python {summary['python']})")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
