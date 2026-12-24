"""Adversarial metadata pairs must not become independent tissue observations."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from examples.regional_review.review import URI, parse, review

from rootcause_mcp.interface.resources import get_static_resources

EXAMPLE = (
    Path(__file__).resolve().parents[1] / "examples/regional_review/synthetic.json"
)


def inspect(**patches: Any) -> dict[str, Any]:
    request = json.loads(EXAMPLE.read_bytes())
    for key, val in patches.items():
        if isinstance(val, dict):
            request[key].update(val)
        else:
            request[key] = val
    result = asyncio.run(review(parse(json.dumps(request).encode())))
    assert (
        result["evidence_refs"] == [URI] and result["reviewer_status"] == "PRELIMINARY"
    )
    r = result["dependence_review"]
    assert r["reviewer_required"] and not any(
        r[k]
        for k in (
            "evidence_added",
            "hypoxia_established",
            "eligible_for_calibration",
            "statistical_independence_established",
            "clinical_causality_established",
        )
    )
    return r


def test_only_distinct_targets_may_move_to_uptake_review() -> None:
    assert URI in {str(item.uri) for item in get_static_resources()}
    for kind in ("tcd_velocity", "regional_saturation", "brain_oxygen_delivery"):
        result = inspect(regional={"kind": kind})
        assert result["pair_for_review"] and result["proxy_only"]
        assert not result["uptake_for_review"] and result["stop"] is None
    direct = inspect(regional={"kind": "brain_oxygen_uptake"})
    assert (
        direct["pair_for_review"]
        and direct["uptake_for_review"]
        and not direct["proxy_only"]
    )


def test_missing_pressure_alone_or_invalid_inputs_never_imply_absence() -> None:
    for request, reason in [
        ({"regional": None}, "missing_regional"),
        ({"regional": {"state": "unknown"}}, "unknown"),
        ({"regional": {"start_ms": None}}, "support_unknown"),
        ({"regional": {"start_ms": 23000}}, "window_mismatch"),
        ({"regional": {"observed_ms": 35999}}, "window_mismatch"),
        ({"regional": {"available_ms": 37000}}, "not_yet_available"),
        ({"pressure": {"epoch": 2}}, "different_setup"),
        ({"pressure": {"effective_support_known": False}}, "support_unknown"),
        ({"pressure": {"roots": []}}, "lineage_unknown"),
        ({"pressure": {"kind": "instant_pressure"}}, "wrong_observable"),
        ({"pressure": {"available_ms": None}}, "time_unknown"),
        ({"fit_roots": [2]}, "fit_overlap"),
        ({"fit_roots": [1]}, "fit_overlap"),
        ({"fit_lineage_complete": False}, "fit_lineage_unknown"),
        ({"regional": {"roots": [1, 2]}}, "shared_source"),
        (
            {"regional": {"kind": "brain_oxygen_uptake", "quality_accepted": None}},
            "quality_unverified",
        ),
        ({"regional": {"kind": "prediction"}}, "wrong_observable"),
        ({"regional": {"kind": "arterial_saturation"}}, "wrong_observable"),
    ]:
        reply = inspect(**request)
        assert reply["stop"] == reason
        assert not reply["pair_for_review"] and not reply["uptake_for_review"]


def test_contract_rejects_values_and_reversed_clocks() -> None:
    for change in (
        {"scope": "real"},
        {"pressure": {"start_ms": 36000}},
        {"regional": {"available_ms": 35000}},
        {"pressure": {"value": 73}},
        {"fit_roots": [2, 2]},
        {"pressure": {"roots": [1, 1]}},
    ):
        with pytest.raises(ValueError):
            inspect(**change)
    with pytest.raises(ValueError):
        parse(b'{"key":0,"key":0}')
    with pytest.raises(ValueError):
        parse(b" " * 16385)
