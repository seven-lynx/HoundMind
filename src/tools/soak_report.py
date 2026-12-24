"""Read an SE5 supervised 30-minute device soak report and print its numbers.

SE5's run on the Pi 4 writes `summary.md` beside its samples and decision logs. This tool reads
only that report: it does not touch the device, the runtime or the network. It requires the four
safety-stack phases in PLAN 6.1 order (`sensor_health`, `safety`, `balance`, `health`), each with a
sample count and its tick-Hz, tick-ms, CPU, temperature and veto numbers, and it reports a named
problem when a phase is missing, repeated or out of order, has no samples, carries a finding, or
lacks one of those numbers.

Exit codes: 0 the report is complete and clean; 1 at least one named problem; 2 the path cannot be
read or is not an SE5 report.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

__all__ = ["REPORT_TITLE", "STACK_ORDER", "Phase", "Report", "main", "parse_summary"]

REPORT_TITLE = "# SE5 supervised 30-minute device soak"
STACK_ORDER = ("sensor_health", "safety", "balance", "health")
_NUM = r"-?\d+(?:\.\d+)?"
_HZ_RE = re.compile(rf"^({_NUM}) \(({_NUM})-({_NUM})\)$")
_TICK_RE = re.compile(rf"^({_NUM})/({_NUM})$")


@dataclass(frozen=True)
class Phase:
    module: str
    samples: int
    tick_hz_mean: float | None
    tick_hz_min: float | None
    tick_hz_max: float | None
    tick_ms_mean: float | None
    tick_ms_max: float | None
    overrun_warnings: int
    cpu_max_pct: float | None
    temp_max_c: float | None
    veto_events: int
    veto_reasons: dict[str, int]
    findings: tuple[str, ...]


@dataclass(frozen=True)
class Report:
    meta: dict[str, str]
    phases: tuple[Phase, ...]
    problems: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.problems


def _float(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def _int(text: str) -> int | None:
    try:
        return int(text)
    except ValueError:
        return None


def _meta(lines: Sequence[str], table_at: int) -> dict[str, str]:
    meta: dict[str, str] = {}
    for line in lines[:table_at]:
        stripped = line.strip()
        if not stripped.startswith("- ") or ":" not in stripped:
            continue
        key, _, value = stripped[2:].partition(":")
        meta[key.strip().lower()] = value.strip()
    return meta


def _table(lines: Sequence[str]) -> tuple[list[list[str]], int]:
    start = None
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("|") and "Module" in stripped and "Samples" in stripped:
            start = index
            break
    if start is None:
        raise ValueError("no phase table")
    rows: list[list[str]] = []
    for line in lines[start + 2 :]:
        stripped = line.strip()
        if not stripped.startswith("|"):
            break
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) != 9:
            raise ValueError(f"phase row has {len(cells)} columns, expected 9")
        rows.append(cells)
    if not rows:
        raise ValueError("phase table has no rows")
    return rows, start


def _vetoes(cell: str, module: str, problems: list[str]) -> tuple[int, dict[str, int]]:
    count_text, sep, reason_text = cell.partition(":")
    count = _int(count_text.strip())
    if count is None:
        problems.append(f"{module}: missing veto count")
        count = 0
    reasons: dict[str, int] = {}
    reason_text = reason_text.strip()
    if sep and reason_text and reason_text != "none":
        for item in reason_text.split(","):
            name, _, value = item.strip().partition("=")
            name = name.strip()
            parsed = _int(value.strip())
            if name == "" or parsed is None:
                problems.append(f"{module}: bad veto reason {item.strip()!r}")
                continue
            reasons[name] = parsed
    return count, reasons


def _phase(cells: Sequence[str], problems: list[str]) -> Phase:
    module = cells[0]
    samples = _int(cells[1])
    if samples is None:
        problems.append(f"{module}: missing sample count")
        samples = 0
    elif samples <= 0:
        problems.append(f"{module}: {samples} samples")

    hz = _HZ_RE.match(cells[2])
    if hz is None:
        problems.append(f"{module}: missing tick rate numbers")
        hz_mean = hz_min = hz_max = None
    else:
        hz_mean, hz_min, hz_max = (float(value) for value in hz.groups())

    tick = _TICK_RE.match(cells[3])
    if tick is None:
        problems.append(f"{module}: missing tick ms numbers")
        tick_mean = tick_max = None
    else:
        tick_mean, tick_max = (float(value) for value in tick.groups())

    overruns = _int(cells[4])
    if overruns is None:
        problems.append(f"{module}: missing overrun warning count")
        overruns = 0

    cpu = _float(cells[5])
    if cpu is None:
        problems.append(f"{module}: missing CPU max")

    temp = _float(cells[6])
    if temp is None:
        problems.append(f"{module}: missing temperature max")

    veto_events, veto_reasons = _vetoes(cells[7], module, problems)

    findings_text = cells[8].strip()
    if findings_text in ("", "none"):
        findings: tuple[str, ...] = ()
    else:
        findings = tuple(item.strip() for item in findings_text.split(";") if item.strip())
        for item in findings:
            problems.append(f"{module}: finding: {item}")

    return Phase(
        module=module,
        samples=samples,
        tick_hz_mean=hz_mean,
        tick_hz_min=hz_min,
        tick_hz_max=hz_max,
        tick_ms_mean=tick_mean,
        tick_ms_max=tick_max,
        overrun_warnings=overruns,
        cpu_max_pct=cpu,
        temp_max_c=temp,
        veto_events=veto_events,
        veto_reasons=veto_reasons,
        findings=findings,
    )


def parse_summary(text: str) -> Report:
    lines = text.splitlines()
    header = next((line.strip() for line in lines if line.strip()), "")
    if header != REPORT_TITLE:
        raise ValueError("not an SE5 device soak report (missing the SE5 title)")
    rows, table_at = _table(lines)
    meta = _meta(lines, table_at)
    problems: list[str] = []
    if not meta.get("host"):
        problems.append("report does not name the host")
    if meta.get("commit", "") in ("", "unknown"):
        problems.append("report does not name the commit under test")
    phases = [_phase(cells, problems) for cells in rows]
    seen = [phase.module for phase in phases]
    duplicates = sorted({module for module in seen if seen.count(module) > 1})
    for module in duplicates:
        problems.append(f"duplicate phase: {module}")
    missing = [module for module in STACK_ORDER if module not in seen]
    for module in missing:
        problems.append(f"missing phase: {module}")
    extra = [module for module in seen if module not in STACK_ORDER]
    for module in extra:
        problems.append(f"unexpected phase: {module}")
    if not missing and not extra and not duplicates and tuple(seen) != STACK_ORDER:
        problems.append("phases out of order: " + ", ".join(seen))
    return Report(meta=meta, phases=tuple(phases), problems=tuple(problems))


def _hz_cell(phase: Phase) -> str:
    if phase.tick_hz_mean is None:
        return "n/a"
    return f"{phase.tick_hz_mean} ({phase.tick_hz_min}-{phase.tick_hz_max})"


def _tick_cell(phase: Phase) -> str:
    if phase.tick_ms_mean is None:
        return "n/a"
    return f"{phase.tick_ms_mean}/{phase.tick_ms_max}"


def _lines(report: Report) -> list[str]:
    lines: list[str] = []
    for key in ("started", "host", "commit"):
        if report.meta.get(key):
            lines.append(f"{key}: {report.meta[key]}")
    for phase in report.phases:
        vetoes = ", ".join(f"{name}={count}" for name, count in phase.veto_reasons.items()) or "none"
        lines.append(
            f"{phase.module}: samples={phase.samples} tick_hz={_hz_cell(phase)} "
            f"tick_ms={_tick_cell(phase)} overruns={phase.overrun_warnings} "
            f"cpu_max={phase.cpu_max_pct} temp_max={phase.temp_max_c} "
            f"vetoes={phase.veto_events} ({vetoes})"
        )
    for problem in report.problems:
        lines.append(f"problem: {problem}")
    if report.ok:
        lines.append(f"soak_report: PASS ({len(report.phases)} phases, 0 problems)")
    else:
        lines.append(
            f"soak_report: FAIL ({len(report.phases)} phases, {len(report.problems)} problem(s))"
        )
    return lines


def _payload(report: Report) -> dict[str, Any]:
    return {
        "ok": report.ok,
        "meta": report.meta,
        "phases": [asdict(phase) for phase in report.phases],
        "problems": list(report.problems),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tools.soak_report",
        description="Read an SE5 device soak summary.md and print the numbers to record.",
    )
    parser.add_argument("report", help="path to the SE5 device soak summary.md")
    parser.add_argument("--json", action="store_true", help="print one JSON object instead of lines")
    args = parser.parse_args(argv)
    try:
        text = Path(args.report).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"soak_report: cannot read {args.report}: {exc}", file=sys.stderr)
        return 2
    try:
        report = parse_summary(text)
    except ValueError as exc:
        print(f"soak_report: not an SE5 report: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(_payload(report), indent=2, sort_keys=True))
    else:
        for line in _lines(report):
            print(line)
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
