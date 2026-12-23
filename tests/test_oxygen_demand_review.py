"""Synthetic lineage tests. No numerical measurement or patient data."""

import asyncio
import json
from pathlib import Path
from runpy import run_path
from typing import Any

import pytest

from rootcause_mcp.interface.resources import get_static_resources

SAMPLE = (
    Path(__file__).resolve().parents[1] / "examples/oxygen_demand_review/synthetic.json"
)


module = run_path(str(SAMPLE.with_name("review.py")))
URI, parse, review, screen = (module[x] for x in ("URI", "parse", "review", "screen"))


def inspect(d: dict[str, Any]) -> dict[str, Any]:
    return screen(parse(json.dumps(d).encode()))


def test_live_resource_and_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ROOTCAUSE_CONFIG_DIR", str(SAMPLE.parents[2] / "config"))
    assert URI in {str(r.uri) for r in get_static_resources()}
    packet = asyncio.run(review(parse(SAMPLE.read_bytes())))
    assert (
        packet["evidence_refs"] == [URI] and packet["reviewer_status"] == "PRELIMINARY"
    )
    r = packet["dependence_review"]
    assert r["mass_energy_water_design"] and r["before"]["shared_gas_source"]
    assert not any(
        r[k]
        for k in (
            "evidence_added",
            "eligible_for_calibration",
            "clinical_causality_established",
            "unmet_oxygen_is_measured",
            "organ_rates_identified",
        )
    )


@pytest.mark.parametrize(
    ("field", "change", "expected"),
    [
        ("vo2", {"basis": "simulation"}, (False, False, False)),
        ("vo2", {"basis": "weight_regression"}, (False, False, False)),
        ("vco2", {"end_ms": 1300000}, (False, False, False)),
        ("supply", {"basis": "supply_limited"}, (True, False, False)),
        ("supply", {"roots": [1]}, (True, False, False)),
        ("supply", {"available_ms": 1500001}, (True, False, False)),
        ("water", {"basis": "recorded_intake"}, (True, True, False)),
        ("water", {"roots": [3]}, (True, True, False)),
        ("water", {"roots": [1]}, (True, True, False)),
        ("weight", {"end_ms": 1300000}, (True, True, False)),
    ],
)
def test_metadata_boundaries(
    field: str, change: dict[str, Any], expected: tuple[bool, bool, bool]
) -> None:
    d = json.loads(SAMPLE.read_bytes())
    channel = (d if field in {"water", "weight"} else d["after"])[field]
    channel.update(change)
    r = inspect(d)
    assert (
        r["paired_energy_comparison"],
        r["conditional_demand_comparison"],
        r["mass_energy_water_design"],
    ) == expected


def test_future_supply_does_not_leak_and_overlaps_are_not_a_delta() -> None:
    d = json.loads(SAMPLE.read_bytes())
    d["after"]["supply"]["available_ms"] = 1500001
    hidden = inspect(d)
    del d["after"]["supply"]
    assert inspect(d) == hidden
    d["after"] = d["before"]
    assert not inspect(d)["ordered_windows"]


def test_unknown_and_malformed_fields_are_rejected() -> None:
    d = json.loads(SAMPLE.read_bytes())
    with pytest.raises(ValueError):
        inspect({**d, "patient": "test"})
    with pytest.raises(ValueError):
        parse(b'{"scope":"synthetic","scope":"synthetic"}')
    d["after"]["vo2"]["available_ms"] = 100
    with pytest.raises(ValueError):
        inspect(d)


def test_supply_cannot_reuse_any_visible_gas_lineage() -> None:
    d = json.loads(SAMPLE.read_bytes())
    d["after"]["supply"]["roots"] = [5]
    d["before"]["vo2"]["roots"] = [5]
    assert not inspect(d)["conditional_demand_comparison"]
