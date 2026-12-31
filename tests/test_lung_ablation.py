"""Simulation contrast and reference eligibility must fail independently."""

import asyncio
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from examples.passive_pressure_review.ablation import parse, review

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "examples/passive_pressure_review"


@pytest.fixture
def pair(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setenv("ROOTCAUSE_CONFIG_DIR", str(ROOT / "config"))
    return json.loads((FOLDER / "ablation.json").read_bytes())


def check(pair: dict[str, Any]) -> dict[str, Any]:
    return asyncio.run(review(parse(json.dumps(pair).encode())))


def test_matched_simulations_are_dependent(pair: dict[str, Any]) -> None:
    result = check(pair)
    assert result["simulation_contrast"] == "paired_sensitivity_only"
    assert result["dependent_inspired_delta_ml"] == 30
    assert result["reference_metadata"] == "blocked"
    assert set(result["reference_gaps"]) == {
        "not_measured",
        "uncalibrated",
        "shared_model_source",
        "used_for_fit",
    }
    assert result["case_state"] == "PRELIMINARY"
    assert result["reviewer_required"]
    assert not result["clinical_causality_established"]
    assert not result["clinical_validation"]


def test_null_arm_and_missing_reference_are_preserved(pair: dict[str, Any]) -> None:
    pair["contrast"] = deepcopy(pair["baseline"])
    pair["contrast"]["scenario"] = "fixedCompliance"
    del pair["reference"]
    result = check(pair)
    assert result["dependent_inspired_delta_ml"] == 0
    assert result["reference_gaps"] == ["not_observed"]
    assert "unmodeled_or_mixed_mechanisms" in result["alternatives"]


@pytest.mark.parametrize(
    ("keys", "value", "gap"),
    [
        (["contrast", "initialStores", 0, "alveolarMl"], 9, "unexpected_distribution"),
        (["baseline", "summary", "initialWaterMl"], 91, "inconsistent_initial_water"),
        (
            ["contrast", "initialStores", 1, "proteinG"],
            1,
            "inconsistent_initial_protein",
        ),
        (["contrast", "summary", "filmResidualMg"], -1e-8, "inventory_not_balanced"),
        (["baseline", "summary", "waterResidualMl"], 1e-8, "inventory_not_balanced"),
        (["contrast", "precision"], "fp32", "different_precision"),
        (["contrast", "reflection"], 1, "unmatched_protocol"),
        (["contrast", "scenario"], "dependent", "invalid_pair"),
        (["as_of_ms"], 29999, "simulation_window_incomplete"),
        (["controls_matched"], False, "unmatched_controls"),
    ],
)
def test_unmatched_conditions_suppress_deltas(
    pair: dict[str, Any], keys: list[str | int], value: Any, gap: str
) -> None:
    node: Any = pair
    for key in keys[:-1]:
        node = node[key]
    node[keys[-1]] = value
    result = check(pair)
    assert result["simulation_contrast"] == "blocked"
    assert result["dependent_inspired_delta_ml"] is None
    assert gap in result["design_gaps"]


@pytest.mark.parametrize(
    ("changes", "gap"),
    [
        ({"roots": [2, 4]}, "shared_model_source"),
        ({"roots": [3]}, "used_for_fit"),
        ({"available_ms": 30001}, "not_available"),
        ({"region": "total"}, "wrong_region"),
        ({"start_ms": 0}, "wrong_window"),
        ({"kind": "prediction"}, "not_measured"),
        ({"roots": []}, "lineage_incomplete"),
        ({}, None),
    ],
)
def test_reference_is_never_automatically_evidence(
    pair: dict[str, Any], changes: dict[str, Any], gap: str | None
) -> None:
    pair["reference"].update(kind="measured", calibrated=True, roots=[4])
    pair["reference"].update(changes)
    result = check(pair)
    assert result["reference_gaps"] == ([gap] if gap else [])
    assert result["reference_metadata"] == (
        "blocked" if gap else "ready_for_human_review"
    )
    assert not result["evidence_added"]
    assert not result["eligible_for_calibration"]
    assert not result["statistical_independence_established"]


def test_unknown_fit_and_untrusted_inputs(pair: dict[str, Any]) -> None:
    del pair["fit_roots"]
    assert "lineage_incomplete" in check(pair)["reference_gaps"]
    with pytest.raises(ValueError):
        parse(b'{"scope":"synthetic","scope":"synthetic"}')
    pair["baseline"]["summary"]["waterResidualMl"] = float("nan")
    with pytest.raises(ValueError):
        check(pair)
    pair["baseline"]["summary"]["waterResidualMl"] = 0
    pair["patient"] = "rejected"
    with pytest.raises(ValueError):
        check(pair)
