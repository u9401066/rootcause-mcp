"""A paired synthetic response can check a feedback edge, never patient causality."""

import asyncio
import json
from copy import deepcopy
from pathlib import Path

import pytest
from examples.oxygen_review.feedback import BOUNDARY, LIMIT, URI, parse, review

EXAMPLE = json.loads(
    (
        Path(__file__).resolve().parents[1] / "examples/oxygen_review/feedback.json"
    ).read_bytes()
)


def run(payload):
    answer = asyncio.run(review(parse(json.dumps(payload).encode())))
    assert all(answer[k] == v for k, v in BOUNDARY.items())
    assert answer["evidence_refs"] == [URI]
    assert answer["reference_gaps"] == ["not_observed"]
    assert answer["source_groups"] == 1
    return answer


@pytest.mark.parametrize(
    ("arm", "flag", "driver"),
    [
        ("noMetabolic", "metabolic", "debtMl"),
        ("noBrainSignal", "brainSignal", "brainDeficitMlMin"),
        ("noClearance", "clearance", "wholeUgMl"),
    ],
)
def test_one_change_per_pair(arm, flag, driver):
    payload = deepcopy(EXAMPLE)
    payload["contrast"]["scenario"] = arm
    payload["contrast"]["flags"] = {**payload["baseline"]["flags"], flag: False}
    result = run(payload)
    assert result["simulation_contrast"] == "paired_sensitivity_only"
    assert result["driver"] == driver
    assert result["driver_seen"] is True
    assert result["design_gaps"] == []
    assert result["output_delta_l_min"] == -0.125
    assert result["samples"][0]["map_delta_mm_hg"] == -2


def test_absent_signal_at_horizon_does_not_erase_prior_signal():
    a = run(EXAMPLE)
    assert a["samples"][0]["baseline_driver"] > 0
    assert a["samples"][-1]["baseline_driver"] == 0
    assert a["driver_seen"]
    truncated = deepcopy(EXAMPLE)
    for arm in ("baseline", "contrast"):
        truncated[arm]["samples"] = truncated[arm]["samples"][1:]
    b = run(truncated)
    assert b["driver_seen"] is False
    assert b["simulation_contrast"] == "paired_sensitivity_only"
    assert not b["clinical_causality_established"]


@pytest.mark.parametrize(
    ("field", "value", "gap"),
    [
        ("scenario", "stress", "wrong_arms"),
        ("scenario", "noClearance", "unmatched_switches"),
        (
            "flags",
            {"metabolic": False, "brainSignal": False, "clearance": True},
            "unmatched_switches",
        ),
        (
            "flags",
            {"metabolic": True, "brainSignal": True, "clearance": True},
            "unmatched_switches",
        ),
        ("precision", "fp32", "mixed_precision"),
        ("initialSha256", "1" * 64, "different_initial_state"),
        ("protocolSha256", "1" * 64, "different_external_inputs"),
        ("samples", EXAMPLE["contrast"]["samples"][1:], "unaligned_times"),
    ],
)
def test_reject_unmatched_pairs(field, value, gap):
    payload = deepcopy(EXAMPLE)
    payload["contrast"][field] = value
    result = run(payload)
    assert result["simulation_contrast"] == "blocked"
    assert gap in result["design_gaps"]
    assert not result["samples"]
    assert result["driver_seen"] is None
    assert result["output_delta_l_min"] is None


@pytest.mark.parametrize(
    "times", [[90, 140, 299], [140, 140, 300], [90.1, 140, 300], [140, 90, 300]]
)
def test_bad_shared_clock(times):
    payload = deepcopy(EXAMPLE)
    for arm in ("baseline", "contrast"):
        for sample, t in zip(payload[arm]["samples"], times, strict=True):
            sample["seconds"] = t
    assert run(payload)["simulation_contrast"] == "blocked"


@pytest.mark.parametrize("bad", [True, float("inf"), -1, "0", None])
def test_values_are_strict(bad):
    payload = deepcopy(EXAMPLE)
    payload["contrast"]["samples"][0]["outputLMin"] = bad
    with pytest.raises(ValueError):
        parse(json.dumps(payload).encode())


def test_no_identifiers_or_observation_promotion():
    for update in [{"scope": "clinical"}, {"reference": "measured"}, {"patient": "x"}]:
        with pytest.raises(ValueError):
            parse(json.dumps({**EXAMPLE, **update}).encode())
    invalid = json.dumps(EXAMPLE).replace('"stress"', '"stress", "scenario": "stress"')
    for raw in (invalid.encode(), b" " * (LIMIT + 1)):
        with pytest.raises(ValueError):
            parse(raw)
