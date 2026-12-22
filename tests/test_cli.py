import csv

import pytest

from elevator_sim.cli import main


def write_requests(tmp_path, text):
    path = tmp_path / "requests.csv"
    path.write_text(text, encoding="utf-8")
    return path


def args(path, out, **extra):
    values = {"--elevators": "3", "--floors": "60", "--capacity": "8", "--algorithm": "nearest_car"}
    values.update(extra)
    argv = ["--input", str(path), "--output-dir", str(out)]
    for key, value in values.items():
        argv += [key, value]
    return argv


SAMPLE = "time,id,source,dest\n0,passenger1,1,51\n0,passenger2,1,37\n10,passenger3,20,1\n"


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


def test_success_writes_three_files_and_report(tmp_path, capsys):
    out = tmp_path / "out"
    assert main(args(write_requests(tmp_path, SAMPLE + "5,bad,1,99\n"), out)) == 0

    positions = read_csv(out / "elevator_positions.csv")
    stats = read_csv(out / "passenger_stats.csv")
    rejected = read_csv(out / "rejected_requests.csv")
    assert positions[0] == ["time", "E1", "E2", "E3"]
    assert positions[1] == ["0", "1", "1", "1"]
    assert [row[0] for row in stats[1:]] == ["passenger1", "passenger2", "passenger3"]
    assert rejected[1] == ["5", "5", "bad", "1", "99", "source/dest floor out of range 1..60"]

    report = capsys.readouterr().out
    for text in ("=== Configuration ===", "NEAREST_CAR", "Rejected: 1", "Wait time", "Total time",
                 "Travel time", "=== Observations ==="):
        assert text in report


def test_all_rows_rejected_still_succeeds(tmp_path, capsys):
    out = tmp_path / "out"
    assert main(args(write_requests(tmp_path, "time,id,source,dest\n0,a,1,1\n"), out)) == 0
    assert len(read_csv(out / "elevator_positions.csv")) == 2      # header + T=0
    assert "N/A" in capsys.readouterr().out


@pytest.mark.parametrize("extra", [{"--floors": "1"}, {"--elevators": "0"}, {"--algorithm": "magic"}])
def test_invalid_config_exit_1_no_output(tmp_path, capsys, extra):
    out = tmp_path / "out"
    assert main(args(write_requests(tmp_path, SAMPLE), out, **extra)) == 1
    assert "Error:" in capsys.readouterr().err
    assert not out.exists()


def test_empty_file_exit_1(tmp_path, capsys):
    out = tmp_path / "out"
    assert main(args(write_requests(tmp_path, "time,id,source,dest\n"), out)) == 1
    assert "no data rows" in capsys.readouterr().err


def test_guard_exit_3(tmp_path, capsys):
    out = tmp_path / "out"
    assert main(args(write_requests(tmp_path, SAMPLE), out, **{"--max-ticks": "20"})) == 3
    assert "max ticks" in capsys.readouterr().err
    assert (out / "elevator_positions.csv").exists()


def test_missing_argument_exit_2(tmp_path):
    with pytest.raises(SystemExit) as exc:
        main(["--input", "x.csv"])
    assert exc.value.code == 2
