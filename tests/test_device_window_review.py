"""Device windows preserve missingness, provenance and time support."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from examples.device_window_review.review import URI, parse, review

from rootcause_mcp.interface.resources import get_static_resources

EXAMPLE = (
    Path(__file__).resolve().parents[1] / "examples/device_window_review/synthetic.json"
)


def inspect(**changes: Any) -> dict[str, Any]:
    data = json.loads(EXAMPLE.read_bytes())
    for name, patch in changes.items():
        if isinstance(patch, dict):
            data[name].update(patch)
        else:
            data[name] = patch
    packet = asyncio.run(review(parse(json.dumps(data).encode())))
    assert packet["reviewer_status"] == "PRELIMINARY" and packet["evidence_refs"] == [
        URI
    ]
    result = packet["dependence_review"]
    assert not any(
        result[k]
        for k in (
            "evidence_added",
            "eligible_for_calibration",
            "clinical_causality_established",
            "production_observed",
            "anuria_established",
            "arterial_saturation_imputed",
        )
    )
    return result


def test_report_clock_is_not_collection_duration() -> None:
    assert URI in {str(item.uri) for item in get_static_resources()}
    r = inspect()
    assert (
        r["bag"]["measurement_seconds"] == 35
        and r["bag"]["weight_normalization_for_review"]
    )
    assert r["bag"]["transport_review_needed"] and r["finger"]["display_available"]
    assert r["finger"]["pair_stop"] == "time_support_unverified"
    earlier = inspect(as_of_ms=35999)
    assert earlier["bag"]["stop"] == earlier["finger"]["stop"] == "not_yet_available"
    assert earlier["bag"]["measurement_seconds"] is None
    assert not earlier["bag"]["weight_normalization_for_review"]
    paired = inspect(
        finger={"support_known": True}, reference={"matches_effective_window": True}
    )
    assert paired["finger"]["pair_for_review"]
    assert inspect(reference={"roots": [1]})["finger"]["pair_stop"] == "shared_source"
    assert inspect(weight={"roots": [3]})["bag"]["weight_stop"] == "shared_source"
    assert inspect(weight=None)["bag"]["collection_available"]


@pytest.mark.parametrize(
    "key,change,reason",
    [
        ("finger", {"kind": "arterial_saturation"}, "wrong_observable"),
        ("finger", {"kind": "prediction"}, "wrong_observable"),
        ("finger", {"readable": False}, "pulse_or_calibration_unverified"),
        ("finger", {"calibrated": None}, "pulse_or_calibration_unverified"),
        ("bag", {"kind": "excretion"}, "wrong_observable"),
        ("bag", {"roots": []}, "lineage_unknown"),
        ("bag", {"collection_complete": None}, "incomplete_collection"),
        ("bag", {"uncontaminated": False}, "incomplete_collection"),
        ("bag", {"removals_complete": False}, "incomplete_collection"),
    ],
)
def test_no_surrogate(key: str, change: dict[str, Any], reason: str) -> None:
    state = inspect(**{key: change})[key]
    assert state["stop"] == reason
    assert not state[
        "display_available" if key == "finger" else "weight_normalization_for_review"
    ]


def test_forbid_unscoped_text_reversed_times_and_unrelated_setup() -> None:
    for change in (
        {"bag": {"start_ms": 35000}},
        {"finger": {"observed_ms": 36001}},
        {"reference": {"roots": [3, 3]}},
        {"scope": "clinical"},
        {"note": "not a field"},
        {"bag": None},
        {"finger": None},
        {"weight": {"observed_ms": False}},
    ):
        with pytest.raises(ValueError):
            inspect(**change)
    for raw in (b'{"x":1,"x":2}', b" " * 16385):
        with pytest.raises(ValueError):
            parse(raw)
    assert inspect(reference={"epoch": 2})["finger"]["pair_stop"] == "different_setup"
    assert (
        inspect(weight={"kind": "prediction"})["bag"]["weight_stop"]
        == "unmatched_weight"
    )
