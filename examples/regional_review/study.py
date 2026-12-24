"""Recalculate one locked external challenge locally. The CLI emits aggregates only.

Read the source and license in README before use. The reader intentionally
supports only this pinned PhysioNet release and never downloads data.
"""

import hashlib
import json
import re
import statistics
import sys
from array import array
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NamedTuple

PLAN_SHA = "f909ecb76b6084bff440897c9abb1cec227de6a7300911f47abc3ce897e9bc85"
MANIFEST_SHA = "eefe0a32e829bd45cc80359f41e94da17135af37d95d63810da1ab2684b0c0d9"
PREFIX = "Data/Labview/Converted/Sit-to-stand/"
WINDOW = 12_000
type Row = tuple[float, float, float, float, float]


class Window(NamedTuple):
    pressure: float | None
    left: float | None
    right: float | None


class Channel(NamedTuple):
    index: int
    gain: float
    zero: int


def _verified(path: Path, expected: str) -> bytes:
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing source file")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Digest mismatch")
    return data


def _manifest(folder: Path) -> dict[str, str]:
    _verified(Path(__file__).with_name("plan.json"), PLAN_SHA)
    manifest = _verified(folder / "SHA256SUMS.txt", MANIFEST_SHA)
    sources = {}
    for line in manifest.decode().splitlines():
        digest, name = line.split(maxsplit=1)
        if name.startswith(PREFIX):
            sources[name] = digest
    if len(sources) != 62 or sum(n.endswith(".hea") for n in sources) != 31:
        raise ValueError("Unexpected file set")
    return sources


def _channel(lines: list[str], name: str, unit: str) -> Channel:
    ((index, parts),) = [
        (i, line.split()) for i, line in enumerate(lines) if line.split()[-1] == name
    ]
    found = re.fullmatch(r"([.0-9]+)\((-?\d+)\)/" + unit, parts[2])
    if not found or float(found[1]) <= 0:
        raise ValueError("Unexpected scale")
    return Channel(index, float(found[1]), int(found[2]))


def _mean(values: array, chan: Channel, *, pressure: bool) -> float | None:
    # Integer comparisons are exact in sample space. Convert summary statistics
    # with the WFDB per-channel gain and ADC baseline, including the offset.
    if len(values) != WINDOW:
        raise ValueError("Incomplete block")
    ordered = sorted(values)
    if ordered[0] == -32768:
        return None
    lo, hi = ordered[WINDOW * 5 // 100], ordered[WINDOW * 95 // 100]
    avg = (sum(values) / WINDOW - chan.zero) / chan.gain
    if pressure:
        if (
            (ordered[0] - chan.zero) / chan.gain < 20
            or (ordered[-1] - chan.zero) / chan.gain > 260
            or (hi - lo) / chan.gain < 5
        ):
            return None
    elif avg <= 0 or lo <= chan.zero or (hi - lo) / chan.gain < 0.01 * avg:
        return None
    return avg


def _windows(header: bytes, data: bytes, *, with_proxy: bool) -> list[Window]:
    first, *signals = header.decode("ascii").splitlines()
    _, count, freq, length = first.split()
    width, frames = int(count), int(length)
    if (
        freq != "1000"
        or len(signals) != width
        or len(data) != 2 * width * frames
        or array("h").itemsize != 2
        or any(s.split()[1] != "16" for s in signals)
    ):
        raise ValueError("Unexpected WFDB layout")
    pressure = _channel(signals, "abp", "mmHg")
    sides = [_channel(signals, name, "cm/s") for name in ("mcal", "mcar")]
    out = []
    for i in range(min(60, frames // WINDOW)):
        n = 2 * width * WINDOW
        samples = array("h")
        samples.frombytes(data[n * i : n * (i + 1)])
        if sys.byteorder != "little":
            samples.byteswap()
        p = _mean(samples[pressure.index :: width], pressure, pressure=True)
        left, right = (
            _mean(samples[c.index :: width], c, pressure=False) if with_proxy else None
            for c in sides
        )
        out.append(Window(p, left, right))
    return out


def _records(folder: Path, *, with_proxy: bool) -> Iterator[list[Window]]:
    sources = _manifest(folder)
    for name in sorted(sources):
        if name.endswith(".hea"):
            payload = name[:-4] + ".dat"
            yield _windows(
                _verified(folder / name, sources[name]),
                _verified(folder / payload, sources[payload]),
                with_proxy=with_proxy,
            )


def _origins(series: list[Window]) -> Iterator[tuple[int, Row]]:
    for t in range(2, len(series) - 2):
        a, b, c, d, e = (w.pressure for w in series[t - 2 : t + 3])
        if (
            a is not None
            and b is not None
            and c is not None
            and d is not None
            and e is not None
        ):
            yield t, (a, b, c, d, e)


def pressure_rows(folder: Path) -> list[list[Row]]:
    """Trusted local scorers only. Keep rows in memory, do not log or export."""
    return [
        [row for _, row in _origins(record)]
        for record in _records(folder, with_proxy=False)
    ]


def _score(rows: list[Row]) -> dict[str, list[float]]:
    predictions = {"last": [], "mean3": [], "median3": []}
    for a, b, c, _, _ in rows:
        predictions["last"].append(c)
        predictions["mean3"].append((a + b + c) / 3)
        predictions["median3"].append(statistics.median([a, b, c]))
    return {
        strategy: [
            statistics.fmean(
                abs(v - row[target]) for v, row in zip(values, rows, strict=True)
            )
            for target in (3, 4)
        ]
        for strategy, values in predictions.items()
    }


def _contrast(first: Window, later: Window) -> bool | None:
    if (
        first.left is None
        or first.right is None
        or later.left is None
        or later.right is None
    ):
        return None
    left = later.left / first.left
    right = later.right / first.right
    return min(left, right) >= 1.1 or max(left, right) <= 0.9


def _pairs(series: list[Window]) -> dict[str, Counter[str]]:
    result: dict[str, Counter[str]] = {"near": Counter(), "other": Counter()}
    for t, (_, _, p, _, future) in _origins(series):
        counts = result["near" if abs(future - p) <= 1 else "other"]
        counts["pressure_pairs"] += 1
        event = _contrast(series[t], series[t + 2])
        if event is not None:
            counts["bilateral_pairs"] += 1
            counts["discordant_pairs"] += int(event)
    return result


def _totals(pairs: list[Counter[str]]) -> dict[str, int]:
    return {
        "pressure_pairs": sum(p["pressure_pairs"] for p in pairs),
        "bilateral_pairs": sum(p["bilateral_pairs"] for p in pairs),
        "discordant_pairs": sum(p["discordant_pairs"] for p in pairs),
        "records_with_bilateral_pair": sum(p["bilateral_pairs"] > 0 for p in pairs),
        "records_with_discordance": sum(p["discordant_pairs"] > 0 for p in pairs),
    }


def analyze(folder: Path) -> dict[str, Any]:
    scores = []
    pairs = []
    windows = valid = origins = available = 0
    for record in _records(folder, with_proxy=True):
        windows += len(record)
        valid += sum(w.pressure is not None for w in record)
        available += max(0, len(record) - 4)
        rows = [row for _, row in _origins(record)]
        origins += len(rows)
        if rows:
            scores.append(_score(rows))
        pairs.append(_pairs(record))
    if not scores:
        raise ValueError("No scoring set")
    return {
        "schema": "regional-result/v1",
        "scope": "external-aggregate-only",
        "plan_sha256": PLAN_SHA,
        "manifest_sha256": MANIFEST_SHA,
        "records": len(pairs),
        "pressure": {
            "windows": windows,
            "valid_windows": valid,
            "possible_origins": available,
            "origins": origins,
            "scored_records": len(scores),
            "target_seconds": [12, 24],
            "mae_mmHg": {
                k: [statistics.fmean(s[k][i] for s in scores) for i in (0, 1)]
                for k in scores[0]
            },
        },
        "velocity": {
            key: _totals([p[key] for p in pairs]) for key in ("near", "other")
        },
        "brain_oxygen_measured": False,
        "clinical_validation": False,
    }


def main() -> int:
    try:
        if len(sys.argv) != 2 or not (folder := Path(sys.argv[1])).is_absolute():
            raise ValueError("Expected absolute folder")
        result = analyze(folder)
    except (OSError, ValueError, KeyError, IndexError):
        print(
            "Cannot verify complete source data and protocol. No results.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result, sort_keys=True, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
