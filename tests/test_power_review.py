"""Synthetic data only. Testing a gate cannot establish an observation."""

import asyncio
import json
from pathlib import Path

import pytest
from examples.power_review.review import URI, parse, review

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/power_review/synthetic.json"


def screen(**updates):
    request = {**json.loads(EXAMPLE.read_bytes()), "reference_roots": [3], **updates}
    answer = asyncio.run(review(parse(json.dumps(request).encode())))
    assert answer["case_state"] == "PRELIMINARY" and answer["reviewer_required"]
    assert answer["evidence_refs"] == [URI]
    for key in (
        "eligible_for_calibration",
        "statistical_independence_established",
        "clinical_validation",
        "clinical_causality_established",
        "evidence_added",
    ):
        assert not answer[key]
    return answer


def test_same_clock_and_different_roots_only_allow_review():
    result = screen()
    assert (result["pairing"], result["reference"], result["gaps"]) == (
        "ready",
        "reviewable",
        [],
    )
    for root in (1, 2):
        shared = screen(reference_roots=[3, root])
        assert (shared["pairing"], shared["reference"]) == ("ready", "shared_source")
    assert screen(reference_kind="recomputed")["reference"] == "incompatible"
    assert screen(reference_edges_s=[0, 5, 12])["reference"] == "incompatible"
    for patch in (
        {"lineage_complete": False},
        {"reference_available_s": 13},
        {"reference_roots": None},
        {"reference_edges_s": None},
    ):
        r = screen(**patch)
        assert r["reference"] == "incomplete" and r["pairing"] == "ready"


def test_missing_clock_or_aggregate_never_qualifies():
    for patch in (
        {"delta_pressure_mmhg": [90, None]},
        {"flow_available_s": 15},
        {"flow_edges_s": [0, None, 12]},
        {"flow_l_min": None},
    ):
        assert screen(**patch)["pairing"] == "incomplete"
    for patch in (
        {"pressure_edges_s": [0, 6, 6]},
        {"flow_edges_s": [0, 4, 12]},
        {"flow_l_min": [3]},
        {"pressure_available_s": 11},
        {"basis": "window_means"},
    ):
        result = screen(**patch)
        assert (
            result["pairing"] == "incompatible" and result["reference"] != "reviewable"
        )


def test_reject_malformed_and_unknown_fields():
    for patch in (
        {"scope": "patient"},
        {"name": "test"},
        {"as_of_s": True},
        {"pressure_roots": [1, 1]},
        {"flow_l_min": [True, 4]},
        {"flow_l_min": [float("inf")]},
    ):
        with pytest.raises(ValueError):
            screen(**patch)
    with pytest.raises(ValueError):
        parse(b'{"scope":"synthetic","as_of_s":1,"as_of_s":2}')
