"""Synthetic 212 fixtures. No access to external patients."""

import json
from collections import Counter
from pathlib import Path

import pytest
from examples.external_pressure import study


def test_first_and_second_in_pair_signed_and_stride():
    # The first pair is +0x1ff and -0x021. The last pair is missing and +2047.
    frame = bytes.fromhex("ff f1 df 00 00 00 00 00 00 00 78 ff")
    data = bytes(12) + frame + frame
    for index, value in [(0, 511), (1, -33), (6, -2048), (7, 2047)]:
        assert study._samples(data, index, 1, 3) == [value, value]


def test_adc_calibration_missing_pulse_and_artifacts():
    channel = study.Channel(1, 10.0, -800)
    values = [0, 100] * (study.WINDOW // 2)
    assert study._mean(values, channel) == ("accepted", 85.0)
    for first, reason in [
        (-2048, "missing_adc"),
        (-601, "outside_range"),
        (1801, "outside_range"),
    ]:
        assert study._mean([first, *values[1:]], channel) == (reason, None)
    assert study._mean([4] * study.WINDOW, channel) == ("low_variation", None)
    with pytest.raises(ValueError):
        study._mean(values[:-1], channel)


def test_channel_identity_and_unspecified_count():
    base = "x.dat 212 10(-800)/mmHg 12 0 0 0 0"
    lines = [(base + " CVP").split()] * 7
    assert study._channel(lines) is None
    art = (base + " ART").split()
    assert study._channel([*lines, art]) == study.Channel(7, 10, -800)
    assert study._channel([art, art]) is None
    assert study._channel([(base.replace("mmHg", "mV") + " ART").split()]) is None
    header = "x 8 360/0.476 0\n" + (base + " PAP\n") * 7 + base + " ABP\n"
    data = (bytes(12) + bytes(11) + bytes([100])) * (study.WINDOW // 2)
    assert study._series("x", header.encode(), data, Counter()) == [85.0]
    for changed in [data[:-1], data + bytes(1)]:
        with pytest.raises(ValueError):
            study._series("x", header.encode(), changed, Counter())


def test_origin_order_and_missingness():
    profile = [float(n) for n in range(5)]
    assert study._origins([*profile, None, *profile]) == [tuple(profile)] * 2
    assert study._origins([None] * 10) == []


def test_locked_selection_and_coverage(tmp_path: Path):
    folder = Path(study.__file__).parent
    plan = json.loads(study._read(folder / "plan.json", study.PLAN_SHA))
    report = json.loads((folder / "aggregate.json").read_bytes())
    assert report["plan_sha256"] == study.PLAN_SHA
    assert report["manifest_sha256"] == plan["manifest_sha256"]
    assert report["records_sha256"] == plan["records_sha256"]
    assert report["scored_records"] == 26 and report["origins"] == 814
    assert sum(report["window_quality"].values()) == report["windows"] == 1980
    assert report["with_arterial_channel"] + report["without_unambiguous_channel"] == 40
    records = [f"mgh{i:03d}" for i in range(1, 251)]
    assert len(set(study.selection(records))) == 40
    assert study.selection(records) == study.selection(records[::-1])
    with pytest.raises(ValueError):
        study.selection([records[1], *records[1:]])
    (tmp_path / "SHA256SUMS.txt").write_text("incomplete")
    with pytest.raises(ValueError):
        study.pressure_rows(tmp_path)
