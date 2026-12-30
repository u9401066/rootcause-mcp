"""Read the preselected MGH/MF records locally. Emit coverage, never samples."""

import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

PLAN_SHA = "3cb0d050fad757ee7b7ac689f78cdfe491a3c1bfc175045c698dd874d9750219"
WINDOW = 360 * 12
N_WINDOWS = 60
COUNT = 40
type Row = tuple[float, float, float, float, float]


class Channel(NamedTuple):
    index: int
    gain: float
    zero: int


def _hash(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def _read(path: Path, expected: str) -> bytes:
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing local input")
    blob = path.read_bytes()
    if _hash(blob) != expected:
        raise ValueError("File does not match the registered revision")
    return blob


def selection(records: list[str]) -> list[str]:
    if len(records) != 250 or set(records) != {f"mgh{i:03d}" for i in range(1, 251)}:
        raise ValueError("Unexpected record collection")
    return sorted(records, key=lambda r: _hash(("r15:" + r).encode("ascii")))[:COUNT]


def _manifest(folder: Path) -> tuple[list[str], dict[str, str]]:
    if (
        not folder.is_absolute()
        or folder.resolve() != folder
        or folder.is_relative_to(Path(__file__).resolve().parents[2])
    ):
        raise ValueError(
            "Use a private normalized absolute path outside this repository"
        )
    plan = json.loads(_read(Path(__file__).with_name("plan.json"), PLAN_SHA))
    manifest = _read(folder / "SHA256SUMS.txt", plan["manifest_sha256"])
    checks = {}
    for line in manifest.decode().splitlines():
        value, name = line.split(maxsplit=1)
        checks[name] = value
    if checks["RECORDS"] != plan["records_sha256"]:
        raise ValueError("Wrong records index")
    records = selection(
        _read(folder / "RECORDS", checks["RECORDS"]).decode().splitlines()
    )
    if len({checks[r + ".dat"] for r in records}) != COUNT:
        raise ValueError("Duplicate recording")
    return records, checks


def _channel(lines: list[list[str]]) -> Channel | None:
    selected = [
        (i, row)
        for i, row in enumerate(lines)
        if len(row) == 9 and row[8].upper() in {"ABP", "ART"}
    ]
    if len(selected) != 1:
        return None
    index, row = selected[0]
    scale = re.fullmatch(r"(\d+(?:\.\d+)?)(?:\((-?\d+)\))?/mmHg", row[2], flags=re.I)
    if not scale or not math.isfinite(float(scale[1])) or float(scale[1]) <= 0:
        return None
    return Channel(
        index, float(scale[1]), int(scale[2] if scale[2] is not None else row[4])
    )


def _samples(blob: bytes, channel: int, begin: int, end: int) -> list[int]:
    # WFDB 212 stores two signed 12-bit values in three bytes. Eight
    # interleaved channels make an entire frame exactly 12 bytes.
    pair, second = divmod(channel, 2)
    start = 12 * begin + 3 * pair
    stop = start + 12 * (end - begin)
    low = blob[start + 2 * second : stop + 2 * second : 12]
    high = blob[start + 1 : stop + 1 : 12]
    return [
        ((a | (((b >> (4 * second)) & 15) << 8)) ^ 2048) - 2048
        for a, b in zip(low, high, strict=True)
    ]


def _mean(values: list[int], channel: Channel) -> tuple[str, float | None]:
    if len(values) != WINDOW:
        raise ValueError("Incomplete sample window")
    levels = sorted(values)
    if levels[0] == -2048:
        return "missing_adc", None
    if (levels[0] - channel.zero) / channel.gain < 20 or (
        levels[-1] - channel.zero
    ) / channel.gain > 260:
        return "outside_range", None
    if (levels[95 * WINDOW // 100] - levels[5 * WINDOW // 100]) / channel.gain < 5:
        return "low_variation", None
    return "accepted", (sum(values) / WINDOW - channel.zero) / channel.gain


def _series(
    name: str, header: bytes, data: bytes, reasons: Counter[str]
) -> list[float | None] | None:
    signals = [
        s.split()
        for s in header.decode("latin-1").splitlines()
        if s and not s.startswith("#")
    ]
    code, width, rate, length, *_ = signals.pop(0)
    if (
        (code, width, rate.split("/")[0]) != (name, "8", "360")
        or len(signals) != 8
        or any(row[:2] != [name + ".dat", "212"] for row in signals)
    ):
        raise ValueError("Unexpected sampling or encoding")
    # WFDB nsamp=0 is an unspecified duration. Use the pinned file's exact
    # count of complete eight-channel 212 frames only in that case.
    count = int(length) or len(data) // 12
    if count <= 0 or len(data) != count * 12:
        raise ValueError("Incorrect frame count")
    channel = _channel(signals)
    if channel is None:
        return None
    series = []
    for t in range(min(N_WINDOWS, count // WINDOW)):
        kind, value = _mean(
            _samples(data, channel.index, t * WINDOW, (t + 1) * WINDOW), channel
        )
        reasons[kind] += 1
        series.append(value)
    return series


def _origins(series: list[float | None]) -> list[Row]:
    rows = []
    for i in range(len(series) - 4):
        a, b, c, d, e = series[i : i + 5]
        if (
            a is not None
            and b is not None
            and c is not None
            and d is not None
            and e is not None
        ):
            rows.append((a, b, c, d, e))
    return rows


def _evaluate(folder: Path) -> tuple[list[list[Row]], dict]:
    records, checks = _manifest(folder)
    groups: list[list[Row]] = []
    reasons: Counter[str] = Counter()
    available = possible = 0
    for name in records:
        header = _read(folder / (name + ".hea"), checks[name + ".hea"])
        data = _read(folder / (name + ".dat"), checks[name + ".dat"])
        series = _series(name, header, data, reasons)
        if series is not None:
            available += 1
            possible += max(0, len(series) - 4)
        groups.append(_origins(series or []))
    return groups, {
        "schema": "external-pressure-coverage/v1",
        "source": "https://doi.org/10.13026/C26K5Q",
        "license": "ODC-By-1.0",
        "plan_sha256": PLAN_SHA,
        "manifest_sha256": json.loads(
            Path(__file__).with_name("plan.json").read_bytes()
        )["manifest_sha256"],
        "records_sha256": checks["RECORDS"],
        "selected_payloads_sha256": _hash(
            "".join(checks[r + ".dat"] for r in records).encode("ascii")
        ),
        "selected_records": len(records),
        "unique_record_keys": len(set(records)),
        "with_arterial_channel": available,
        "without_unambiguous_channel": len(records) - available,
        "windows": reasons.total(),
        "window_quality": dict(reasons),
        "possible_origins": possible,
        "origins": sum(map(len, groups)),
        "scored_records": sum(bool(g) for g in groups),
        "sample_hz": 360,
        "window_seconds": 12,
        "target_seconds": [12, 24],
        "report_times_known": False,
        "cross_source_person_linkage": False,
        "clinical_validation": False,
    }


def pressure_rows(folder: Path) -> list[list[Row]]:
    """Offline scorers only. Keep empty groups. Never log, transmit or persist rows."""
    return _evaluate(folder)[0]


def analyze(folder: Path) -> dict:
    return _evaluate(folder)[1]


def main() -> int:
    try:
        (path,) = sys.argv[1:]
        result = analyze(Path(path))
    except (KeyError, ValueError, IndexError, OSError):
        print(
            "Incomplete or incompatible registered input. No results.", file=sys.stderr
        )
        return 2
    print(json.dumps(result, allow_nan=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
