"""Acquisition review only. No values, simulated outcomes or case records."""

import json
from pathlib import Path
from runpy import run_path
from typing import Any

import pytest

from rootcause_mcp.interface.resources import get_static_resources

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "examples/passive_pressure_review"
HOST = run_path(str(FOLDER / "review.py"))


@pytest.fixture
def packet(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setenv("ROOTCAUSE_CONFIG_DIR", str(ROOT / "config"))
    return json.loads((FOLDER / "synthetic.json").read_bytes())


def screen(data: dict[str, Any]) -> dict[str, Any]:
    return HOST["screen"](HOST["parse"](json.dumps(data).encode()))


@pytest.mark.asyncio
async def test_resource_review_and_read_only_boundary(packet: dict[str, Any]) -> None:
    assert HOST["URI"] in {str(r.uri) for r in get_static_resources()}
    result = await HOST["review"](HOST["parse"](json.dumps(packet).encode()))
    assert set(result) == set(
        json.loads((ROOT / "agent-contract.json").read_bytes())["provides"][
            "required_fields"
        ]
    )
    assert result["reviewer_status"] == "PRELIMINARY"
    gate = result["dependence_review"]
    assert (
        gate["total_mechanics"]
        and gate["constant_flow_resistance"]
        and gate["lung_wall_partition"]
    )
    assert gate["common_pressure_roots"] and not gate["gas_transfer_identified"]
    assert gate["boundary"] == {
        "case_state": "PRELIMINARY",
        "evidence_added": False,
        "eligible_for_calibration": False,
        "clinical_causality_established": False,
        "reviewer_required": True,
    }
    assert "unmodeled_or_mixed_mechanisms" in result["alternatives"]


@pytest.mark.parametrize(
    ("slot", "changes", "gate"),
    [
        ("volume", {"quantity": "machine_setting"}, "base"),
        ("volume", {"unit": "L"}, "base"),
        ("peep", {"quantity": "machine_setting"}, "base"),
        ("peep", {"start_ms": 200}, "base"),
        ("plateau", {"start_ms": 980}, "base"),
        ("plateau", {"breath": 2}, "base"),
        ("plateau", {"port": 2}, "base"),
        ("peak", {"port": 2}, "resistance"),
        ("flow", {"start_ms": 300}, "resistance"),
        ("pes", {"available_ms": 1801}, "partition"),
        ("pes", {"epoch": 2}, "partition"),
        ("pes", {"roots": [1, 3]}, "partition"),
        ("pes", {"roots": [2, 3]}, "partition"),
        ("pes", {"lineage_complete": False}, "partition"),
        ("pes", {"quantity": "simulated"}, "partition"),
        ("pes", {"quantity": "end_tidal"}, "partition"),
        ("pes", {"end_ms": 1599}, "partition"),
        ("pes", {"absolute_error": None}, "partition"),
    ],
)
def test_each_gap_blocks_only_dependent_claims(
    packet: dict[str, Any], slot: str, changes: dict[str, Any], gate: str
) -> None:
    packet["channels"][slot].update(changes)
    result = screen(packet)
    assert result["gaps"][gate]
    assert result["total_mechanics"] == (gate != "base")
    assert result["constant_flow_resistance"] == (gate == "partition")
    assert result["lung_wall_partition"] == (gate == "resistance")


def test_unknowns_are_not_negatives_or_new_observations(packet: dict[str, Any]) -> None:
    packet["as_of_ms"] = 1700
    assert screen(packet)["lung_wall_partition"]
    packet["conditions"].update(constant_flow=None, calibrated_pes=False)
    packet["channels"].pop("pes")
    result = screen(packet)
    assert result["gaps"]["resistance"] == ["constant_flow_unknown"]
    assert result["gaps"]["partition"] == ["pes.missing", "calibrated_pes_failed"]
    packet["conditions"]["passive"] = False
    assert screen(packet)["gaps"]["base"] == ["passive_failed"]


@pytest.mark.parametrize(
    "edit",
    [
        {"absolute_error": -1},
        {"absolute_error": float("inf")},
        {"roots": [2, 2]},
        {"available_ms": 3},
        {"value": 42},
        {"port": True},
    ],
)
def test_malformed_metadata_fails_closed(
    packet: dict[str, Any], edit: dict[str, Any]
) -> None:
    packet["channels"]["pes"].update(edit)
    with pytest.raises(ValueError):
        screen(packet)


def test_scope_and_size_limits(packet: dict[str, Any]) -> None:
    for raw in [
        b" " * 16385,
        b'{"scope":0,"scope":1}',
        json.dumps({**packet, "scope": "real"}).encode(),
    ]:
        with pytest.raises(ValueError):
            HOST["parse"](raw)
