"""Read-only MCP protocol and a finite synthetic choice, no clinical attribution."""

import json
from pathlib import Path
from runpy import run_path
from textwrap import fill
from typing import Any

import pytest
import yaml
from mcp.types import ReadResourceRequestParams, TextResourceContents

from rootcause_mcp.server_v2 import (
    lifespan,
    on_list_resources,
    on_read_resource,
    server,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/cardiovascular_observation_review"
HOST = run_path(str(EXAMPLE / "review.py"))
URI, DOMAIN, shortlist = HOST["URI"], HOST["DOMAIN"], HOST["shortlist"]
PROTOCOL = yaml.safe_load(
    (ROOT / "config/protocols/cardiovascular_observation_review.yaml").read_text()
)
PLAYBOOK = yaml.safe_load(
    (ROOT / "config/domains/cardiovascular_signal_integrity.yaml").read_text()
)


def synthetic() -> dict[str, Any]:
    return json.loads((EXAMPLE / "synthetic.json").read_text())


async def _read(context: Any, uri: str) -> dict[str, Any]:
    result = await on_read_resource(context, ReadResourceRequestParams(uri=uri))
    (item,) = result.contents
    assert isinstance(item, TextResourceContents)
    assert item.mime_type == "application/yaml"
    return yaml.safe_load(item.text)


@pytest.mark.asyncio
async def test_read_only_shortlist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ROOTCAUSE_CONFIG_DIR", str(ROOT / "config"))
    monkeypatch.setenv("ROOTCAUSE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ROOTCAUSE_TOOL_PROFILE", "condensed")
    monkeypatch.setenv("ROOTCAUSE_AUTHORIZED_REVIEWERS", "")
    context: Any = None
    async with lifespan(server):
        listing = await on_list_resources(context, None)
        assert {URI, DOMAIN} <= {str(item.uri) for item in listing.resources}
        protocol = await _read(context, URI)
        domain = await _read(context, protocol["domain_resource"])
    assert protocol == PROTOCOL and domain == PLAYBOOK
    data = synthetic()
    result = shortlist(protocol, domain, data)
    assert result["next"] == ["pressure_repeat"]
    assert result["coverage"] == {
        "pressure_repeat": ["peripheral_pulse", "pressure_path"]
    }
    assert result["uncovered"] == ["oxygenation"]
    assert result["gaps"]["line_summary"] == ["derived_line"]
    assert result["gaps"]["reexport"] == ["shared_roots"]
    assert result["gaps"]["unmatched_probe"] == ["time_aligned"]
    assert result["gaps"]["after_change"] == ["context_matched"]
    assert "record_unavailable" in result["gaps"]["arterial_sample"]
    assert result["boundary"]["clinical_causality_established"] is False
    assert result["boundary"]["eligible_for_calibration"] is False
    assert result["boundary"]["evidence_added"] is False
    assert result["boundary"]["case_state"] == "PRELIMINARY"
    print("\nRead-only RootCause resources | synthetic acquisition metadata")
    print(URI)
    print(DOMAIN)
    print("Next record to inspect:", *result["next"])
    print("Questions:", *result["coverage"]["pressure_repeat"])
    print("Still missing:", *result["uncovered"])
    print("Other records | blocking condition or missing check")
    for label, issues in result["gaps"].items():
        print(f"  {label:<18} {', '.join(issues)}")
    check = result["plans"]["pressure_path"]["check"][0]
    print("Planned:", check["name"])
    print(
        fill("Favors a line problem: " + check["expected_supporting_result"], width=96)
    )
    print(
        fill("Weakens this explanation: " + check["expected_refuting_result"], width=96)
    )
    print(
        "Article + correction, same lineage. PMIDs:",
        *result["plans"]["pressure_path"]["pmids"],
    )
    print(
        "PRELIMINARY | No evidence added. No cause selected. Mixed mechanisms remain possible."
    )


def test_questions_match_existing_candidates_and_paired_predictions() -> None:
    question_ids = set()
    used = set()
    for question, link in PROTOCOL["questions"].items():
        review = PLAYBOOK["reviews"][link["review"]]
        candidate = review["candidates"][link["candidate"]]
        assert set(link["references"]) <= set(review["references"])
        assert link["limit"] and candidate["planned_tests"]
        for test in candidate["planned_tests"]:
            assert test["status"] == "PLANNED"
            assert (
                test["expected_supporting_result"] != test["expected_refuting_result"]
            )
        question_ids.add(question)
        used.update(PLAYBOOK["references"][k]["pmid"] for k in link["references"])
    assert used == {
        "32331527",
        "32576244",
        "10525512",
        "9874054",
        "11749687",
        "38109495",
        "19242281",
        "24142562",
        "37739313",
        "30968023",
    }
    assert question_ids == set().union(
        *(set(r) for r in PROTOCOL["comparators"].values())
    )
    for kind, methods in PROTOCOL["comparators"].items():
        record = {
            "kind": kind,
            "state": "usable",
            "roots": ["secondary"],
            "verified": [
                *PROTOCOL["common_checks"],
                *(k for req in methods.values() for k in req),
            ],
        }
        result = shortlist(
            PROTOCOL,
            PLAYBOOK,
            {
                "index": {"state": "usable", "roots": ["primary"]},
                "questions": sorted(question_ids),
                "records": {"new": record},
            },
        )
        assert result["coverage"] == {"new": sorted(methods)}


def test_ties_partial_coverage_and_missing_channels() -> None:
    data = synthetic()
    records = data["records"]
    repeat = records["pressure_repeat"]
    records["other"] = {**repeat, "roots": ["elsewhere"]}
    result = shortlist(PROTOCOL, PLAYBOOK, data)
    assert result["next"] == ["other", "pressure_repeat"]
    assert result["action"] == "retain_alternatives"
    records["other"]["verified"] = [
        x for x in repeat["verified"] if x != "pulse_pairing"
    ]
    result = shortlist(PROTOCOL, PLAYBOOK, data)
    assert result["coverage"]["other"] == ["pressure_path"]
    assert result["gaps"]["other"] == ["peripheral_pulse.pulse_pairing"]
    records["arterial_sample"].update(
        state="usable",
        roots=["arterial-lab"],
        verified=[*PROTOCOL["common_checks"], "arterial_specimen", "oxygen_context"],
    )
    result = shortlist(PROTOCOL, PLAYBOOK, data)
    assert result["next"] == ["arterial_sample", "pressure_repeat"]
    assert result["uncovered"] == []
    data["index"]["state"] = "missing"
    result = shortlist(PROTOCOL, PLAYBOOK, data)
    assert result["action"] == "recover_index" and not result["next"]


def test_unusable_sources_cannot_satisfy_the_gate() -> None:
    data = synthetic()
    unsafe = {**PROTOCOL["decision_boundary"], "evidence_added": True}
    with pytest.raises(ValueError, match="read-only"):
        shortlist({**PROTOCOL, "decision_boundary": unsafe}, PLAYBOOK, data)
    source = data["records"]["pressure_repeat"]
    for change in [
        {"state": "unknown"},
        {"roots": []},
        {"roots": ["new-label", "optics-A"]},
        {"verified": []},
        {"kind": "model_output"},
        {"kind": "derived_probe"},
        {"kind": "derived_ecg"},
    ]:
        data["records"]["pressure_repeat"] = {**source, **change}
        result = shortlist(PROTOCOL, PLAYBOOK, data)
        assert result["action"] == "recover_comparator" and result["next"] == []
        assert result["uncovered"] == sorted(data["questions"])
    for change in [
        {"questions": []},
        {"questions": ["unrecognized"]},
        {"diagnosis": "unsupported"},
        {"records": {"record": {**source, "kind": "unknown"}}},
        {"records": {"record": {**source, "verified": ["trust_me"]}}},
    ]:
        with pytest.raises(ValueError):
            shortlist(PROTOCOL, PLAYBOOK, {**data, **change})
