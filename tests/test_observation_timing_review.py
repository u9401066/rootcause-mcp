"""One read-only question. No inference from a score or a duplicate channel."""

import json
from pathlib import Path
from runpy import run_path
from typing import Any

import pytest

from rootcause_mcp.interface.resources import get_static_resources

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/observation_timing_review"
HOST = run_path(str(EXAMPLE / "review.py"))
review, parse = HOST["review"], HOST["parse"]


@pytest.fixture
def data(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setenv("ROOTCAUSE_CONFIG_DIR", str(ROOT / "config"))
    return json.loads((EXAMPLE / "synthetic.json").read_text())


@pytest.mark.asyncio
async def test_clock_review(data: dict[str, Any]) -> None:
    assert HOST["URI"] in {str(entry.uri) for entry in get_static_resources()}
    result = await review(parse(json.dumps(data).encode()))
    assert set(result) == set(
        json.loads((ROOT / "agent-contract.json").read_text())["provides"][
            "required_fields"
        ]
    )
    assert result["reviewer_status"] == "PRELIMINARY"
    assert result["evidence_refs"] == [HOST["URI"]]
    decision = result["dependence_review"]
    assert decision["action"] == "review_reference"
    assert decision["eligible"] == [{"slot": 4, "error_ms": 1000}]
    assert decision["gaps"] == [
        {"slot": 1, "reason": "wrong_observable"},
        {"slot": 2, "reason": "shared_acquisition"},
        {"slot": 3, "reason": "wrong_observable"},
    ]
    assert decision["boundary"] == {
        "case_state": "PRELIMINARY",
        "evidence_added": False,
        "eligible_for_calibration": False,
        "clinical_causality_established": False,
        "reviewer_required": True,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        ({"state": "missing"}, "missing"),
        ({"state": "unassessable"}, "unassessable"),
        ({"lineage_complete": False}, "lineage_unknown"),
        ({"roots": []}, "lineage_unknown"),
        ({"path": 2}, "different_setup"),
        ({"epoch": 2}, "different_setup"),
        ({"available_ms": 101}, "not_yet_available"),
        ({"observed_ms": None}, "time_unknown"),
        ({"error_ms": None}, "precision_unknown"),
        ({"kind": "recall"}, "wrong_observable"),
        ({"kind": "theorem"}, "wrong_observable"),
    ],
)
async def test_gaps_are_not_negative_findings(
    data: dict[str, Any], edit: dict[str, Any], reason: str
) -> None:
    data["channels"][-1].update(edit)
    decision = (await review(parse(json.dumps(data).encode())))["dependence_review"]
    assert decision["action"] == "no_reference"
    assert decision["gaps"][-1] == {"slot": 4, "reason": reason}
    assert decision["eligible"] == []


@pytest.mark.asyncio
async def test_multiple_are_not_pooled_and_index_required(data: dict[str, Any]) -> None:
    data["channels"][1]["roots"] = [5, 6]
    decision = (await review(parse(json.dumps(data).encode())))["dependence_review"]
    assert decision["action"] == "review_multiple"
    assert decision["eligible"] == [
        {"slot": 2, "error_ms": 0},
        {"slot": 4, "error_ms": 1000},
    ]
    data["index"]["available_ms"] = 101
    decision = (await review(parse(json.dumps(data).encode())))["dependence_review"]
    assert decision["action"] == "recover_index"
    assert decision["index_gap"] == "not_yet_available"
    assert decision["eligible"] == []


@pytest.mark.parametrize(
    "edit",
    [
        {"slot": 1},
        {"error_ms": True},
        {"error_ms": -1},
        {"roots": [1, 1]},
        {"observed_ms": 150},
        {"free_text": "not accepted"},
        {"lineage_complete": 1},
    ],
)
def test_bad_metadata(data: dict[str, Any], edit: dict[str, Any]) -> None:
    data["channels"][-1].update(edit)
    with pytest.raises(ValueError):
        parse(json.dumps(data).encode())


def test_synthetic_only(data: dict[str, Any]) -> None:
    raw = json.dumps(data).encode()
    for invalid in (
        b" " * 16_384 + raw,
        b'{"index":null,' + raw[1:],
        raw.replace(b"synthetic", b"clinical"),
    ):
        with pytest.raises(ValueError):
            parse(invalid)
