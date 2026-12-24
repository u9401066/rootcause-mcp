"""Focused scorer tests. No source signals, private paths or patient data."""

import hashlib
import json
import struct
from pathlib import Path

import pytest
from examples.regional_review import study


def test_wfdb_calibration_channel_order_and_missing_window() -> None:
    # The trailing half-window must not become a sixth averaged observation.
    total = study.WINDOW * 5 + study.WINDOW // 2
    header = (
        f"anon 3 1000 {total}\n"
        "anon.dat 16 2(500)/cm/s 16 0 0 0 0 mcar\n"
        "anon.dat 16 4(-200)/mmHg 16 0 0 0 0 abp\n"
        "anon.dat 16 1(0)/cm/s 16 0 0 0 0 mcal\n"
    ).encode()
    block = struct.pack("<hhhhhh", 600, 100, 65, 620, 140, 75) * (study.WINDOW // 2)
    raw = bytearray(block * 5 + block[: len(block) // 2])
    windows = study._windows(header, raw, with_proxy=True)
    assert windows == [study.Window(80.0, 70.0, 55.0)] * 5
    assert list(study._origins(windows)) == [(2, (80.0,) * 5)]
    struct.pack_into("<h", raw, 2 * len(block) + 2, -32768)
    broken = study._windows(header, raw, with_proxy=True)
    assert broken[2].pressure is None
    assert not list(study._origins(broken))
    with pytest.raises(ValueError):
        study._windows(header, raw[:-1], with_proxy=True)


def test_history_only_equal_record_weights_and_two_separate_targets() -> None:
    assert study._score([(60, 90, 75, 78, 80)]) == {
        "last": [3, 5],
        "median3": [3, 5],
        "mean3": [3, 5],
    }
    assert study._score([(60, 90, 90, 80, 85)]) == {
        "last": [10, 5],
        "median3": [10, 5],
        "mean3": [0, 5],
    }
    a = study.Window(82, 100, 50)
    b = study.Window(83, 110, 55)
    c = study.Window(84, 90, 45)
    assert study._pairs([a, a, a, b, b])["near"]["discordant_pairs"] == 1
    assert study._pairs([a, a, a, b, c])["other"]["discordant_pairs"] == 1
    assert study._contrast(a, study.Window(82, 110, 45)) is False
    assert study._contrast(a, study.Window(82, None, 45)) is None


def test_aggregate_is_record_weighted_and_missing_window_breaks_runs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def channel(p: float | None) -> study.Window:
        return study.Window(p, 120.0, 120.0)

    series = [
        [channel(v) for v in profile]
        for profile in [[80] * 10, [80, 80, 80, 90, 90], [80, 80, 80, None, 80, 80, 80]]
    ]
    monkeypatch.setattr(study, "_records", lambda *_args, **_kw: iter(series))
    result = study.analyze(tmp_path)
    assert result["pressure"]["origins"] == 7
    assert result["pressure"]["scored_records"] == 2
    assert result["pressure"]["mae_mmHg"]["last"] == [5, 5]


def test_manifest_fail_closed_and_public_report_accounting(tmp_path: Path) -> None:
    (tmp_path / "SHA256SUMS.txt").write_text("unverified")
    with pytest.raises(ValueError, match="mismatch"):
        study.analyze(tmp_path)
    folder = Path(study.__file__).parent
    summary = json.loads((folder / "aggregate.json").read_bytes())
    assert (
        hashlib.sha256((folder / "plan.json").read_bytes()).hexdigest()
        == summary["plan_sha256"]
        == study.PLAN_SHA
    )
    assert summary["manifest_sha256"] == study.MANIFEST_SHA
    assert not summary["brain_oxygen_measured"] and not summary["clinical_validation"]
    p = summary["pressure"]
    assert p["valid_windows"] <= p["windows"] <= summary["records"] * 60
    assert (
        p["origins"] <= p["possible_origins"] == p["windows"] - summary["records"] * 4
    )
    assert p["origins"] == sum(
        b["pressure_pairs"] for b in summary["velocity"].values()
    )
    for b in summary["velocity"].values():
        assert (
            b["records_with_discordance"]
            <= b["discordant_pairs"]
            <= b["bilateral_pairs"]
            <= b["pressure_pairs"]
        )
