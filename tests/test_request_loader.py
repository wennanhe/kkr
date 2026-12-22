import pytest

from elevator_sim.errors import InputFileError
from elevator_sim.request_loader import load_requests, validate_rows

FLOORS = 10
MAX_TICKS = 100


def check(rows):
    numbered = [(index + 2, row) for index, row in enumerate(rows)]
    return validate_rows(numbered, FLOORS, MAX_TICKS)


def reasons(result):
    return [r.reason for r in result.rejected]


def test_valid_rows_accepted_in_order():
    result = check([["0", "a", "1", "5"], ["0", "b", "3", "1"], ["4", "c", "2", "9"]])
    assert [p.id for p in result.accepted] == ["a", "b", "c"]
    assert [p.input_line for p in result.accepted] == [2, 3, 4]
    assert not result.rejected


@pytest.mark.parametrize(
    "row, expected",
    [
        (["0", "a", "1"], "expected 4 columns, got 3"),
        (["0", "a", "1", "2", "x"], "expected 4 columns, got 5"),
        (["0", " ", "1", "2"], "empty passenger id"),
        (["zero", "a", "1", "2"], "time is not an integer"),
        (["0", "a", "1.5", "2"], "source is not an integer"),
        (["0", "a", "1", "1_0"], "dest is not an integer"),
        (["-1", "a", "1", "2"], "negative request time"),
        (["101", "a", "1", "2"], "request time 101 exceeds max ticks 100"),
        (["0", "a", "0", "2"], "source/dest floor out of range 1..10"),
        (["0", "a", "1", "11"], "source/dest floor out of range 1..10"),
        (["0", "a", "3", "3"], "source equals destination"),
    ],
)
def test_single_row_rejections(row, expected):
    result = check([row])
    assert reasons(result) == [expected]
    assert result.rejected[0].line_number == 2
    assert not result.accepted


def test_first_failing_check_wins():
    # negative time AND out-of-range floor: time check comes first
    assert reasons(check([["-5", "a", "99", "99"]])) == ["negative request time"]


def test_whitespace_is_tolerated():
    result = check([[" 0 ", " a ", " 1 ", " 5 "]])
    assert result.accepted[0].id == "a"


def test_duplicate_id_keeps_first_accepted():
    result = check([["0", "a", "1", "5"], ["1", "a", "2", "6"]])
    assert [p.id for p in result.accepted] == ["a"]
    assert reasons(result) == ["duplicate passenger id (first seen on line 2)"]


def test_rejected_row_does_not_reserve_id():
    result = check([["0", "a", "1", "99"], ["1", "a", "2", "6"]])
    assert [p.request_time for p in result.accepted] == [1]


def test_out_of_order_baseline_ignores_rejected_rows():
    rows = [
        ["5", "a", "1", "2"],
        ["3", "b", "1", "2"],   # rejected: earlier than 5
        ["9", "c", "1", "99"],  # rejected: floor; must NOT move the baseline to 9
        ["6", "d", "1", "2"],   # accepted: 6 >= 5
        ["6", "e", "2", "1"],   # accepted: equal time is fine
    ]
    result = check(rows)
    assert [p.id for p in result.accepted] == ["a", "d", "e"]
    assert reasons(result)[0] == "request time 3 earlier than previous accepted time 5"


def test_all_rows_rejected_is_not_an_error():
    result = check([["0", "a", "1", "1"], ["0", "b", "1", "50"]])
    assert result.accepted == [] and len(result.rejected) == 2


# ----- file level ---------------------------------------------------------------
def write(tmp_path, text, name="req.csv", encoding="utf-8"):
    path = tmp_path / name
    path.write_bytes(text.encode(encoding))
    return path


def test_load_file_with_bom_crlf_and_blank_lines(tmp_path):
    path = write(tmp_path, "﻿time,id,source,dest\r\n0,a,1,5\r\n\r\n2,b,5,1\r\n", encoding="utf-8")
    result = load_requests(path, FLOORS, MAX_TICKS)
    assert [p.id for p in result.accepted] == ["a", "b"]
    assert [p.input_line for p in result.accepted] == [2, 4]


def test_header_with_spaces_accepted(tmp_path):
    path = write(tmp_path, "time, id, source, dest\n0,a,1,5\n")
    assert len(load_requests(path, FLOORS, MAX_TICKS).accepted) == 1


@pytest.mark.parametrize(
    "text, message",
    [
        ("", "empty"),
        ("   \n", "empty"),
        ("time,id,source,dest\n", "no data rows"),
        ("time,id,source,dest\n\n\n", "no data rows"),
        ("t,id,from,to\n0,a,1,2\n", "invalid header"),
    ],
)
def test_file_level_errors(tmp_path, text, message):
    with pytest.raises(InputFileError, match=message):
        load_requests(write(tmp_path, text), FLOORS, MAX_TICKS)


def test_missing_file(tmp_path):
    with pytest.raises(InputFileError, match="not found"):
        load_requests(tmp_path / "nope.csv", FLOORS, MAX_TICKS)


def test_non_utf8_file(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_bytes(b"time,id,source,dest\n0,\xff\xfe,1,2\n")
    with pytest.raises(InputFileError, match="cannot read"):
        load_requests(path, FLOORS, MAX_TICKS)
