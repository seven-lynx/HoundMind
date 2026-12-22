"""The thermal soak's parsing and pass/fail rules, without a Pi.

The device loop runs `vcgencmd measure_temp` and `vcgencmd get_throttled` once per second; these
tests pin the parsing, the 80 C / undervoltage / sustained-throttle failure conditions, and the
CSV writer through an injected runner.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools import soak_thermal
from tools.soak_thermal import Sample, evaluate, parse_temperature, parse_throttled


def test_parse_the_vendor_lines_and_reject_junk() -> None:
    assert parse_temperature("temp=50.6'C") == pytest.approx(50.6)
    assert parse_temperature("temp=80.0'C") == pytest.approx(80.0)
    assert parse_temperature("error=1") is None
    assert parse_throttled("throttled=0x50000") == 0x50000
    assert parse_throttled("throttled=0x0") == 0
    assert parse_throttled("garbage") is None


def test_a_clean_run_has_no_failures() -> None:
    samples = [Sample(float(i), 50.0 + i * 0.1, 0x0) for i in range(10)]
    assert evaluate(samples) == []


def test_temperature_at_or_above_the_limit_fails() -> None:
    failures = evaluate([Sample(1.0, 79.9, 0), Sample(2.0, 80.0, 0)])
    assert any("temperature reached 80.0 C" in failure for failure in failures)


def test_undervoltage_current_or_sticky_fails() -> None:
    for flag in (0x1, 0x10000, 0x10001):
        failures = evaluate([Sample(1.0, 50.0, flag)])
        assert any("undervoltage flag" in failure for failure in failures), hex(flag)


def test_sustained_throttling_fails_but_a_short_dip_does_not() -> None:
    short = [Sample(float(i), 50.0, 0x4) for i in range(4)]
    assert not any("throttling" in f for f in evaluate(short, sustained_samples=5))
    sustained = [Sample(float(i), 50.0, 0x4) for i in range(5)]
    assert any("throttling for 5 consecutive samples" in f for f in evaluate(sustained))


def test_missing_readings_are_failures() -> None:
    failures = evaluate([Sample(1.0, None, 0), Sample(2.0, 50.0, None)])
    assert any("missing temperature reading" in failure for failure in failures)
    assert any("missing get_throttled reading" in failure for failure in failures)


def test_cli_writes_a_csv_and_fails_a_hot_run(monkeypatch, tmp_path: Path) -> None:
    def fake_vcgencmd(args: list[str]) -> str:
        if args[0] == "measure_temp":
            return "temp=84.2'C"
        return "throttled=0x0"

    monkeypatch.setattr(soak_thermal, "_vcgencmd", fake_vcgencmd)
    out = tmp_path / "thermal.csv"

    code = soak_thermal.main(["--duration-s", "0", "--out", str(out)])

    assert code == 1
    text = out.read_text(encoding="utf-8")
    assert "timestamp,unix_s,temp_c,throttled" in text
    assert "84.2" in text and "0x0" in text


def test_cli_passes_a_cool_run(monkeypatch, tmp_path: Path) -> None:
    def fake_vcgencmd(args: list[str]) -> str:
        if args[0] == "measure_temp":
            return "temp=52.5'C"
        return "throttled=0x0"

    monkeypatch.setattr(soak_thermal, "_vcgencmd", fake_vcgencmd)
    out = tmp_path / "thermal.csv"

    assert soak_thermal.main(["--duration-s", "0", "--out", str(out)]) == 0
    assert "52.5" in out.read_text(encoding="utf-8")


def test_cli_reports_a_missing_vcgencmd(monkeypatch, tmp_path: Path) -> None:
    def fail(args: list[str]) -> str:
        raise OSError("vcgencmd exists but returned an error")

    monkeypatch.setattr(soak_thermal, "_vcgencmd", fail)
    assert soak_thermal.main(["--duration-s", "0", "--out", str(tmp_path / "t.csv")]) == 2
