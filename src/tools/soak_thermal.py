"""Log Pi 4 temperature and throttle flags through a continuous soak.

A Pi 4 throttles Arm cores progressively from 80 C and hard-limits at 85 C, and its 5 V rail
needs a real 3 A supply with under-voltage at 4.63 V. This tool samples the device every second
while the real workload runs (camera, audio, inference), writes a CSV, and exits non-zero when
the soak fails: a temperature at or above 80 C, an under-voltage flag, throttling on consecutive
samples, or a missing `vcgencmd` reading.

It runs on the Pi; CI proves the parsing and the pass/fail rules only.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import re
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "SUSTAINED_THROTTLE_SAMPLES",
    "TEMPERATURE_LIMIT_C",
    "Sample",
    "evaluate",
    "main",
    "parse_temperature",
    "parse_throttled",
]

TEMPERATURE_LIMIT_C = 80.0
SUSTAINED_THROTTLE_SAMPLES = 5
# Current (bits 0/1/2) and sticky-since-boot (bits 16/17/18) flags from `vcgencmd get_throttled`.
UNDERVOLTAGE_BITS = 0x1 | 0x10000
THROTTLE_BITS = 0x2 | 0x4 | 0x20000 | 0x40000

_TEMP_RE = re.compile(r"temp=(-?[0-9]+(?:\.[0-9]+)?)")
_THROTTLED_RE = re.compile(r"throttled=(0x[0-9a-fA-F]+)")


@dataclass(frozen=True)
class Sample:
    at: float
    temp_c: float | None
    throttled: int | None


def parse_temperature(text: str) -> float | None:
    """`temp=50.6'C` -> 50.6; anything else is no reading."""
    match = _TEMP_RE.search(text or "")
    if match is None:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def parse_throttled(text: str) -> int | None:
    """`throttled=0x50000` -> 0x50000; anything else is no reading."""
    match = _THROTTLED_RE.search(text or "")
    if match is None:
        return None
    try:
        return int(match.group(1), 16)
    except ValueError:
        return None


def evaluate(
    samples: Sequence[Sample],
    *,
    temp_limit_c: float = TEMPERATURE_LIMIT_C,
    sustained_samples: int = SUSTAINED_THROTTLE_SAMPLES,
) -> list[str]:
    """Every failure the sample run showed, empty when the soak passed."""
    failures: list[str] = []
    if not samples:
        return ["no samples were recorded"]
    missing_temp = [s for s in samples if s.temp_c is None]
    if missing_temp:
        failures.append(f"missing temperature reading on {len(missing_temp)} sample(s)")
    temperatures = [s.temp_c for s in samples if s.temp_c is not None]
    hot = [value for value in temperatures if value >= temp_limit_c]
    if hot:
        failures.append(
            f"temperature reached {max(hot):.1f} C on {len(hot)} sample(s) "
            f"(limit {temp_limit_c:.0f} C)"
        )
    missing_throttle = [s for s in samples if s.throttled is None]
    if missing_throttle:
        failures.append(f"missing get_throttled reading on {len(missing_throttle)} sample(s)")
    undervoltage = [
        s for s in samples if s.throttled is not None and s.throttled & UNDERVOLTAGE_BITS
    ]
    if undervoltage:
        first = undervoltage[0]
        failures.append(
            f"undervoltage flag 0x{first.throttled:x} on {len(undervoltage)} sample(s)"
            f" (first at {datetime.datetime.fromtimestamp(first.at).isoformat(timespec='seconds')})"
        )
    streak = 0
    worst = 0
    for sample in samples:
        active = sample.throttled is not None and bool(sample.throttled & THROTTLE_BITS)
        if active:
            streak += 1
            worst = max(worst, streak)
        else:
            streak = 0
    if worst >= sustained_samples:
        failures.append(
            f"throttling for {worst} consecutive samples (limit {sustained_samples})"
        )
    return failures


def _vcgencmd(args: list[str]) -> str:
    result = subprocess.run(
        ["vcgencmd", *args],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    if result.returncode != 0:
        raise OSError(result.stderr.strip() or f"vcgencmd exited {result.returncode}")
    return result.stdout.strip()


def read_sample(now: float, runner: Callable[[list[str]], str] | None = None) -> Sample:
    run = runner or _vcgencmd
    temperature = parse_temperature(run(["measure_temp"]))
    throttled = parse_throttled(run(["get_throttled"]))
    return Sample(at=now, temp_c=temperature, throttled=throttled)


def _format_row(sample: Sample) -> list[object]:
    stamp = datetime.datetime.fromtimestamp(sample.at).isoformat(timespec="seconds")
    return [
        stamp,
        f"{sample.at:.3f}",
        "" if sample.temp_c is None else f"{sample.temp_c:.1f}",
        "" if sample.throttled is None else f"0x{sample.throttled:x}",
    ]


def main(
    argv: Sequence[str] | None = None,
    *,
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    parser = argparse.ArgumentParser(
        prog="soak_thermal",
        description="Log vcgencmd temperature/throttling at 1 Hz and fail a hot or brown-out soak.",
    )
    parser.add_argument("--duration-s", type=float, default=1800.0)
    parser.add_argument("--interval-s", type=float, default=1.0)
    parser.add_argument("--out", default="logs/soak_thermal.csv")
    parser.add_argument("--temp-limit-c", type=float, default=TEMPERATURE_LIMIT_C)
    parser.add_argument("--sustained-samples", type=int, default=SUSTAINED_THROTTLE_SAMPLES)
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.interval_s <= 0:
        print("[thermal] --interval-s must be positive", file=sys.stderr)
        return 2
    if args.sustained_samples < 1:
        print("[thermal] --sustained-samples must be at least 1", file=sys.stderr)
        return 2

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    samples: list[Sample] = []
    started = clock()
    try:
        with out.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["timestamp", "unix_s", "temp_c", "throttled"])
            while True:
                now = clock()
                if args.duration_s > 0 and samples and (now - started) >= args.duration_s:
                    break
                try:
                    sample = read_sample(now)
                except (OSError, subprocess.SubprocessError) as exc:
                    print(f"[thermal] vcgencmd failed: {exc}", file=sys.stderr)
                    return 2
                samples.append(sample)
                writer.writerow(_format_row(sample))
                handle.flush()
                if args.duration_s <= 0 or (now - started) >= args.duration_s:
                    break
                sleep(args.interval_s)
    except OSError as exc:
        print(f"[thermal] cannot write {out}: {exc}", file=sys.stderr)
        return 2

    failures = evaluate(
        samples,
        temp_limit_c=args.temp_limit_c,
        sustained_samples=args.sustained_samples,
    )
    temperatures = [s.temp_c for s in samples if s.temp_c is not None]
    last_throttled = next(
        (s.throttled for s in reversed(samples) if s.throttled is not None), None
    )
    summary = (
        f"[thermal] {len(samples)} sample(s) in {clock() - started:.1f} s; "
        f"max temp {max(temperatures):.1f} C; "
        f"last throttled {'n/a' if last_throttled is None else f'0x{last_throttled:x}'}; "
        f"csv {out}"
        if temperatures
        else f"[thermal] {len(samples)} sample(s); no temperature reading; csv {out}"
    )
    print(summary)
    if failures:
        for failure in failures:
            print(f"[thermal] FAIL: {failure}", file=sys.stderr)
        return 1
    print("[thermal] PASS: temperature below the limit, no undervoltage, no sustained throttling")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
