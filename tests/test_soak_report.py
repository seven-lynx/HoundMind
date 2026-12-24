"""The SE5 device soak report's reader: complete and clean, or a named problem.

The owner's 30-minute Pi 4 soak writes `summary.md`. These tests pin the reader against fixtures
in that exact shape: the four phases in order, every number the session log records, and one case
for each kind of problem the reader must name.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tools import soak_report
from tools.soak_report import REPORT_TITLE, STACK_ORDER, parse_summary


def _row(
    module: str,
    *,
    samples: str = "450",
    hz: str = "9.98 (9.9-10.0)",
    tick: str = "12.5/30.2",
    overruns: str = "0",
    cpu: str = "41.0",
    temp: str = "61.2",
    vetoes: str = "0: none",
    findings: str = "none",
) -> str:
    return (
        f"| {module} | {samples} | {hz} | {tick} | {overruns} | "
        f"{cpu} | {temp} | {vetoes} | {findings} |"
    )


def _rows() -> list[str]:
    return [
        _row("sensor_health", vetoes="5: sag=4, obstacle=1"),
        _row("safety", cpu="44.0", temp="62.0", vetoes="2: policy=2"),
        _row("balance", cpu="45.0", temp="63.5"),
        _row("health", cpu="48.0", temp="64.1"),
    ]


def _report(
    rows: list[str] | None = None,
    *,
    host: str = "pidog-linux",
    commit: str = "abc1234",
) -> str:
    body = _rows() if rows is None else rows
    return "\n".join(
        [
            REPORT_TITLE,
            "",
            "- Started: 2026-12-24T02:00:00+00:00",
            f"- Host: {host}",
            f"- Commit: {commit}",
            "- Total requested: 1800.0 s in 4 phase(s) (sensor_health, safety, balance, health)",
            "- Python: 3.11.2",
            "- Service stopped for the session: True",
            "- Service restored: True",
            "",
            "| Module | Samples | tick Hz avg (min-max) | tick ms avg/max | overrun warnings "
            "| CPU max % | Temp max C | Veto events | Findings |",
            "|---|---:|---|---|---:|---:|---:|---:|---|",
            *body,
            "",
            "## Per-phase detail",
            "",
        ]
    )


def _file(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "summary.md"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_clean_report_parses_every_phase_number(capsys: Any, tmp_path: Path) -> None:
    path = _file(tmp_path, _report())

    assert soak_report.main([str(path), "--json"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["problems"] == []
    assert payload["meta"]["host"] == "pidog-linux"
    assert payload["meta"]["commit"] == "abc1234"
    assert [phase["module"] for phase in payload["phases"]] == list(STACK_ORDER)
    first = payload["phases"][0]
    assert first["samples"] == 450
    assert first["tick_hz_mean"] == pytest.approx(9.98)
    assert first["tick_hz_min"] == pytest.approx(9.9)
    assert first["tick_hz_max"] == pytest.approx(10.0)
    assert first["tick_ms_mean"] == pytest.approx(12.5)
    assert first["tick_ms_max"] == pytest.approx(30.2)
    assert first["overrun_warnings"] == 0
    assert first["cpu_max_pct"] == pytest.approx(41.0)
    assert first["temp_max_c"] == pytest.approx(61.2)
    assert first["veto_events"] == 5
    assert first["veto_reasons"] == {"sag": 4, "obstacle": 1}
    assert first["findings"] == []


def test_the_text_output_carries_the_numbers_the_session_log_records(
    capsys: Any, tmp_path: Path
) -> None:
    path = _file(tmp_path, _report())

    assert soak_report.main([str(path)]) == 0

    out = capsys.readouterr().out
    assert "started: 2026-12-24T02:00:00+00:00" in out
    assert "sensor_health: samples=450 tick_hz=9.98 (9.9-10.0) tick_ms=12.5/30.2" in out
    assert "vetoes=5 (sag=4, obstacle=1)" in out
    assert "health: samples=450 tick_hz=9.98 (9.9-10.0)" in out
    assert "soak_report: PASS (4 phases, 0 problems)" in out


def test_a_missing_phase_is_a_named_problem(capsys: Any, tmp_path: Path) -> None:
    rows = _rows()
    del rows[2]
    path = _file(tmp_path, _report(rows))

    assert soak_report.main([str(path)]) == 1

    out = capsys.readouterr().out
    assert "problem: missing phase: balance" in out
    assert "soak_report: FAIL" in out


def test_out_of_order_phases_are_a_named_problem(capsys: Any, tmp_path: Path) -> None:
    rows = _rows()
    rows[1], rows[2] = rows[2], rows[1]
    path = _file(tmp_path, _report(rows))

    assert soak_report.main([str(path)]) == 1

    assert "problem: phases out of order: sensor_health, balance, safety, health" in (
        capsys.readouterr().out
    )


def test_a_duplicate_phase_is_a_named_problem_and_its_missing_neighbour_too(
    capsys: Any, tmp_path: Path
) -> None:
    rows = _rows()
    rows[3] = _row("safety")
    path = _file(tmp_path, _report(rows))

    assert soak_report.main([str(path)]) == 1

    out = capsys.readouterr().out
    assert "problem: duplicate phase: safety" in out
    assert "problem: missing phase: health" in out


def test_a_zero_sample_phase_is_a_named_problem(capsys: Any, tmp_path: Path) -> None:
    rows = _rows()
    rows[0] = _row("sensor_health", samples="0", hz="None (None-None)", tick="None/None")
    path = _file(tmp_path, _report(rows))

    assert soak_report.main([str(path)]) == 1

    out = capsys.readouterr().out
    assert "problem: sensor_health: 0 samples" in out
    assert "problem: sensor_health: missing tick rate numbers" in out
    assert "problem: sensor_health: missing tick ms numbers" in out


def test_a_phase_finding_is_a_named_problem(capsys: Any, tmp_path: Path) -> None:
    rows = _rows()
    rows[3] = _row("health", findings="thermal: temperature reached 80.0 C")
    path = _file(tmp_path, _report(rows))

    assert soak_report.main([str(path)]) == 1

    assert (
        "problem: health: finding: thermal: temperature reached 80.0 C"
        in capsys.readouterr().out
    )


def test_missing_cpu_and_temperature_numbers_are_named_problems(
    capsys: Any, tmp_path: Path
) -> None:
    rows = _rows()
    rows[1] = _row("safety", cpu="None", temp="None")
    path = _file(tmp_path, _report(rows))

    assert soak_report.main([str(path)]) == 1

    out = capsys.readouterr().out
    assert "problem: safety: missing CPU max" in out
    assert "problem: safety: missing temperature max" in out


def test_an_unnamed_commit_is_a_named_problem(capsys: Any, tmp_path: Path) -> None:
    path = _file(tmp_path, _report(commit="unknown"))

    assert soak_report.main([str(path)]) == 1

    assert "problem: report does not name the commit under test" in capsys.readouterr().out


def test_an_unreadable_path_exits_two(capsys: Any, tmp_path: Path) -> None:
    assert soak_report.main([str(tmp_path / "missing.md")]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_a_file_that_is_not_an_se5_report_exits_two(capsys: Any, tmp_path: Path) -> None:
    path = _file(tmp_path, "# something else\n\n- Started: today\n")

    assert soak_report.main([str(path)]) == 2

    assert "not an SE5 report" in capsys.readouterr().err


def test_parse_summary_exposes_the_phases_without_the_cli(tmp_path: Path) -> None:
    report = parse_summary(_report())

    assert report.ok is True
    assert tuple(phase.module for phase in report.phases) == STACK_ORDER
    assert report.meta["started"] == "2026-12-24T02:00:00+00:00"
