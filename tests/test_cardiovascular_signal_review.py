"""Native MCP replays stop before source adjudication or clinical attribution."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from mcp.types import CallToolRequestParams, TextResourceContents

from rootcause_mcp.interface.resources import read_clinical_resource
from rootcause_mcp.interface.tools import get_all_tools
from rootcause_mcp.server_v2 import lifespan, on_call_tool, server

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "examples/cardiovascular_signal_review"
URI = "clinical://domains/cardiovascular-signal-integrity"

# Exact line numbers in the separate synthetic source files. These are neutral
# links to the observations under review, never clinical support or refutation.
LINKS = {
    "limb_reversal": {
        "arm_swap": [2, 3, 4],
        "dextrocardia": [2, 4],
        "ischemia": [5],
    },
    "chest_position": {"high_sites": [2, 3, 4], "brugada": [5], "ischemia": [5]},
    "irregular_pulses": {
        "variable_ejection": [2, 3, 4],
        "low_flow": [3, 5],
        "line_response": [3],
        "optical_loss": [4, 5, 6],
        "hypoxemia": [6],
    },
}


async def _playbook() -> dict[str, Any]:
    response = await read_clinical_resource(URI)
    (content,) = response.contents
    assert isinstance(content, TextResourceContents)
    assert content.mime_type == "application/yaml"
    return yaml.safe_load(content.text)


@pytest.mark.asyncio
async def test_signal_review_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ROOTCAUSE_CONFIG_DIR", str(ROOT / "config"))
    book = await _playbook()
    assert book["review_contract"]["eligible_for_calibration"] is False
    assert book["review_contract"]["missing_evidence"] == "INSUFFICIENT_DATA"
    assert book["management_boundary"]["omitted"] is True
    assert set(book["reviews"]) == set(LINKS)
    references = book["references"]
    assert {
        ref for review in book["reviews"].values() for ref in review["references"]
    } == set(references)
    assert len({row["pmid"] for row in references.values()}) == len(references)
    for row in references.values():
        assert row["url"] == f"https://pubmed.ncbi.nlm.nih.gov/{row['pmid']}/"
        assert row["doi"] is None or row["doi"].startswith("10.")
        assert row["reviewed"] in {
            "abstract",
            "truncated_abstract",
            "full_text_sections",
        }
        assert all(row[key] for key in ("design", "finding", "limits"))
    assert references["equal_rate"]["pmid"] == "9316536"
    assert references["masked_st"]["pmid"] == "29212870"
    assert references["occult_hypoxemia"]["pmid"] == "38109495"


async def _call(name: str, **args: Any) -> dict[str, Any]:
    assert name in {tool.name for tool in get_all_tools("all")}
    context: Any = None
    result = await on_call_tool(
        context, CallToolRequestParams(name=name, arguments=args)
    )
    assert not result.is_error, (name, result.content)
    assert isinstance(result.structured_content, dict)
    return result.structured_content


async def _register_source(path: Path, key: str) -> tuple[str, dict[int, str]]:
    raw = path.read_bytes()
    lines = raw.decode().splitlines()
    assert lines[0].startswith("Synthetic retrospective vignette.")
    source = {
        "document_id": "SRC-SYNTHETIC",
        "source_uri": path.as_uri(),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "media_type": "text/plain",
        "source_kind": "clinical_note",
        "parser_name": "synthetic-lines",
        "parser_version": "1.0",
        "status": "registered",
    }
    session = await _call(
        "rc_start_session",
        case_type="near_miss",
        case_title=f"Synthetic signal review {key}",
        initial_description=lines[0],
        source_manifest={
            "schema_version": "1.0",
            "patient_key": "synthetic",
            "encounter_key": key,
            "documents": [source],
        },
    )
    session_id = session["session_id"]
    observations = {}
    for number, line in enumerate(lines[1:], start=2):
        record = await _call(
            "rc_add_evidence",
            session_id=session_id,
            evidence_type="OBSERVATION",
            source_document=source["document_id"],
            source_location=f"Line {number}",
            raw_snippet=line,
            content=line,
            content_hash=hashlib.sha256(line.encode()).hexdigest(),
            extraction_method="verbatim_quote",
            temporal={"kind": "unknown", "raw_value": None},
            auto_verify=True,
        )
        assert record["matched_lines"] == [number]
        assert record["verification_method"] == "EXACT_SNIPPET_MATCH"
        observations[number] = record["evidence_id"]
    return session_id, observations


@pytest.mark.asyncio
@pytest.mark.parametrize("case", LINKS)
async def test_synthetic_review_stays_open(
    case: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = shutil.copytree(ROOT / "config", tmp_path / "config")
    monkeypatch.setenv("ROOTCAUSE_CONFIG_DIR", str(config))
    monkeypatch.setenv("ROOTCAUSE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ROOTCAUSE_SOURCE_ROOTS", str(tmp_path))
    monkeypatch.setenv("ROOTCAUSE_TOOL_PROFILE", "all")
    monkeypatch.setenv("ROOTCAUSE_AUTHORIZED_REVIEWERS", "")
    source = shutil.copyfile(CASES / f"{case}.txt", tmp_path / "synthetic.txt")
    async with lifespan(server):
        book = await _playbook()
        review = book["reviews"][case]
        assert set(review["candidates"]) == set(LINKS[case])
        session_id, observations = await _register_source(source, case)
        assert set(observations) == {n for lines in LINKS[case].values() for n in lines}
        for key, fields in review["candidates"].items():
            hypothesis = await _call(
                "rc_propose_hypothesis",
                session_id=session_id,
                **book["hypothesis_context"],
                **fields,
            )
            for number in LINKS[case][key]:
                link = await _call(
                    "rc_link_evidence_to_hypothesis",
                    session_id=session_id,
                    evidence_id=observations[number],
                    hypothesis_id=hypothesis["hypothesis_id"],
                    likelihood_ratio=1.0,
                    calibration_status="QUANTITATIVELY_UNKNOWN",
                    rationale=review["dependence"],
                )
                assert link["applied_likelihood_ratio"] == 1.0
                assert link["supports"] is None
        await _call(
            "rc_reflect",
            session_id=session_id,
            reflection_content=review["dependence"],
            identified_biases=[review["bias"]],
            identified_gaps=[
                gap
                for fields in review["candidates"].values()
                for gap in fields["uncertainty_factors"]
            ],
            alternative_approaches=[
                check["name"]
                for fields in review["candidates"].values()
                for check in fields["planned_tests"]
            ],
        )
        await _call("rc_detect_conflicts", session_id=session_id)
        audit = await _call("rc_audit_reasoning_state", session_id=session_id)
        preview = await _call(
            "rc_generate_contract_report",
            session_id=session_id,
            format="json",
            finalize=False,
        )
    report = json.loads(preview["content"])
    assert audit["checklist"]["bias_reviewed"] is True
    assert not audit["is_ready_for_report"]
    assert not report["is_finalized"] and not report.get("approved_by")
    assert not report["root_causes"] and not report["causation_verifications"]
    (inventory,) = report["source_inventory"]
    assert inventory["sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert inventory["coverage_status"] != "reviewed"
    assert inventory["verified_count"] == len(observations)
    assert {item["evidence_type"] for item in report["evidence"]} == {"OBSERVATION"}
    assert all(item["temporal"]["kind"] == "unknown" for item in report["evidence"])
    assert len(report["hypotheses"]) == len(review["candidates"])
    assert any(h["must_not_miss"] for h in report["hypotheses"])
    for h in report["hypotheses"]:
        assert h["certainty"] == "POSSIBLE"
        assert h["clinical_probability_established"] is False
        assert h["probability_semantics"] == "UNCALIBRATED_COMPATIBILITY_ONLY"
        assert not h["supporting_evidence_ids"] and not h["contradicting_evidence_ids"]
        (check,) = h["planned_tests"]
        assert check["status"] == "PLANNED" and check["target_hypothesis_id"] == h["id"]
        assert check["expected_supporting_result"] != check["expected_refuting_result"]
    print(
        f"\n{case} | {inventory['verified_count']} exact excerpts | {len(report['hypotheses'])} candidates | finalized={report['is_finalized']}"
    )
    print("  " + review["question"])
    for hypothesis in report["hypotheses"]:
        flag = " [must review]" if hypothesis["must_not_miss"] else ""
        print("   - " + hypothesis["diagnosis"]["display"] + flag)
