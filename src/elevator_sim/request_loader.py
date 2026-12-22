"""Reading and validating the request CSV (system design §5).

The whole file is validated before the simulation starts. This does not let the
scheduler "peek ahead": the engine only sees a passenger once it is ingested at its
request time.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple, Union

from .errors import InputFileError
from .models import Passenger, RejectedRow

EXPECTED_HEADER = ["time", "id", "source", "dest"]
_INT_RE = re.compile(r"[+-]?\d+")


@dataclass
class LoadResult:
    """Accepted passengers and rejected rows from one request file."""

    accepted: List[Passenger] = field(default_factory=list)
    rejected: List[RejectedRow] = field(default_factory=list)

    @property
    def rows_read(self) -> int:
        """Number of data rows read.

        Returns:
            Accepted rows plus rejected rows.
        """
        return len(self.accepted) + len(self.rejected)


def _parse_int(text: str) -> Union[int, None]:
    """Strictly parse an integer string.

    Args:
        text: Cell text; surrounding whitespace is ignored.

    Returns:
        The integer value, or None if the text is not a plain integer
        (for example ``"1.0"`` or ``"3a"``).
    """
    text = text.strip()
    return int(text) if _INT_RE.fullmatch(text) else None


def _is_blank(row: Sequence[str]) -> bool:
    """Whether every cell in a row is empty or whitespace.

    Args:
        row: The row's cells.

    Returns:
        True if the row is blank, otherwise False.
    """
    return all(not cell.strip() for cell in row)


def validate_rows(
    rows: Iterable[Tuple[int, Sequence[str]]], floors: int, max_ticks: int
) -> LoadResult:
    """Validate data rows given as (line_number, fields). The first failing check wins.

    The duplicate-ID set and the ordering baseline are updated only by accepted rows.

    Args:
        rows: Pairs of (1-based line number, raw cell values).
        floors: Number of floors; valid floors are 1..floors.
        max_ticks: Largest allowed request time.

    Returns:
        A ``LoadResult`` with one ``Passenger`` per valid row and one
        ``RejectedRow`` (with its reason) per invalid row.
    """
    result = LoadResult()
    first_line_of_id: Dict[str, int] = {}
    max_accepted_time = 0

    for line_number, raw in rows:
        fields = [cell.strip() for cell in raw]

        def reject(reason: str) -> None:
            """Record the current row as rejected with ``reason``."""
            result.rejected.append(RejectedRow(line_number, list(fields), reason))

        # Check 1: exactly four columns.
        if len(fields) != 4:
            reject(f"expected 4 columns, got {len(fields)}")
            continue
        time_s, pid, source_s, dest_s = fields
        # Check 2: the passenger ID must not be empty.
        if not pid:
            reject("empty passenger id")
            continue
        # Check 3: time, source and dest must be integers (report the first bad one).
        parsed = {}
        bad_field = None
        for name, text in (("time", time_s), ("source", source_s), ("dest", dest_s)):
            value = _parse_int(text)
            if value is None:
                bad_field = name
                break
            parsed[name] = value
        if bad_field is not None:
            reject(f"{bad_field} is not an integer")
            continue
        t, source, dest = parsed["time"], parsed["source"], parsed["dest"]
        # Check 4: request time must be within 0..max_ticks.
        if t < 0:
            reject("negative request time")
            continue
        if t > max_ticks:
            reject(f"request time {t} exceeds max ticks {max_ticks}")
            continue
        # Check 5: both floors must exist.
        if not (1 <= source <= floors and 1 <= dest <= floors):
            reject(f"source/dest floor out of range 1..{floors}")
            continue
        # Check 6: the trip must go somewhere.
        if source == dest:
            reject("source equals destination")
            continue
        # Check 7: IDs must be unique among accepted rows.
        if pid in first_line_of_id:
            reject(f"duplicate passenger id (first seen on line {first_line_of_id[pid]})")
            continue
        # Check 8: request times must not go backwards.
        if t < max_accepted_time:
            reject(f"request time {t} earlier than previous accepted time {max_accepted_time}")
            continue

        # Row accepted: update the duplicate and ordering baselines, then keep it.
        first_line_of_id[pid] = line_number
        max_accepted_time = t
        result.accepted.append(Passenger(pid, t, source, dest, input_line=line_number))

    return result


def load_requests(path: Union[str, Path], floors: int, max_ticks: int) -> LoadResult:
    """Read and validate a request file. File-level problems raise InputFileError.

    Args:
        path: Path of the request CSV (header ``time,id,source,dest``).
        floors: Number of floors; valid floors are 1..floors.
        max_ticks: Largest allowed request time.

    Returns:
        A ``LoadResult`` with accepted passengers and rejected rows.

    Raises:
        InputFileError: If the file is missing, unreadable, not UTF-8, empty, has
            a wrong header, or has a header but no data rows.
    """
    path = Path(path)
    # Step 1: read the whole file.
    try:
        # utf-8-sig tolerates the BOM Excel writes; newline="" lets csv handle CRLF.
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            content = handle.read()
    except FileNotFoundError:
        raise InputFileError(f"request file not found: {path}") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise InputFileError(f"cannot read request file {path}: {exc}") from None

    # Step 2: reject an empty file.
    if not content.strip():
        raise InputFileError(f"request file is empty: {path}")

    # Step 3: check the header.
    reader = csv.reader(content.splitlines())
    header = next(reader)
    if [cell.strip() for cell in header] != EXPECTED_HEADER:
        raise InputFileError(
            f"invalid header in {path}: expected '{','.join(EXPECTED_HEADER)}', "
            f"got '{','.join(header)}'"
        )

    # Step 4: collect numbered data rows.
    # Line numbers are 1-based with the header on line 1. Fully blank lines are skipped.
    data_rows = [
        (line_number, row)
        for line_number, row in enumerate(reader, start=2)
        if row and not _is_blank(row)
    ]
    if not data_rows:
        raise InputFileError(f"request file has a header but no data rows: {path}")

    # Step 5: validate each row.
    return validate_rows(data_rows, floors, max_ticks)
