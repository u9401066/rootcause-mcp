"""Paired synthetic changes remain provisional even with distinct acquisition labels."""

import asyncio
import json
from pathlib import Path

import pytest
from examples.oxygen_review.review import URI, parse, review

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/oxygen_review/synthetic.json"


def run(**updates):
    request = json.loads(EXAMPLE.read_bytes()) | updates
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


def channels():
    pairs = {
        "flow_l_min": (5, 3),
        "arterial_ml_dl": (19, 17),
        "venous_ml_dl": (12, 12),
        "capillary_ml_dl": (20, 20),
        "sao2_pct": (98, 94),
        "fio2_fraction": (0.4, 0.4),
        "ventilation_l_min": (6, 4),
        "paco2_mmhg": (40, 45),
        "lung_water_ml": (100, 180),
        "spo2_pct": (98, 92),
        "pi_pct": (2, 1),
    }
    return {
        k: {
            "kind": "measured",
            "baseline_value": x,
            "value": y,
            "baseline_at_s": 0,
            "at_s": 290,
            "available_s": 300,
            "resolution": 0.01,
            "roots": ["pulse" if k in ("spo2_pct", "pi_pct") else k],
        }
        for k, (x, y) in pairs.items()
    }


def test_several_compatible_patterns_and_sensor_disagreement():
    rows = channels()
    answer = run(observations=rows)
    assert answer["next_observation"] is None and not answer["gaps"]
    assert {
        k for k, v in answer["hypotheses"].items() if v["status"] == "pattern_present"
    } == {"hypoventilation", "shunt"}
    rows["sao2_pct"]["value"] = 98.01
    rows["arterial_ml_dl"]["value"] = 19
    result = run(observations=rows)
    assert {
        k for k, v in result["hypotheses"].items() if v["status"] == "pattern_present"
    } == {"low_flow", "sensor"}


def test_predictions_do_not_become_independent_or_erase_ties():
    result = run()
    assert result["hypotheses"]["low_flow"]["status"] == "pattern_present"
    assert result["next_observation"] == "sao2_pct"
    assert result["tied_observations"] == ["sao2_pct", "fio2_fraction"]
    assert {"used_for_fit", "derived_reference"} <= set(result["gaps"])
    rows = {k: v | {"kind": "prediction"} for k, v in channels().items()}
    for sample in (rows, {}):
        a = run(observations=sample)
        assert all(v["status"] == "unresolved" for v in a["hypotheses"].values())
        assert a["tied_observations"] == ["arterial_ml_dl", "sao2_pct", "fio2_fraction"]


@pytest.mark.parametrize(
    "patch,reject",
    [
        ({"roots": ["sim"]}, "used_for_fit"),
        ({"roots": ["arterial_ml_dl"]}, "shared_source"),
        ({"at_s": 289}, "unaligned_pair"),
        ({"available_s": 301}, "not_available"),
        ({"baseline_at_s": None}, "pair_incomplete"),
        ({"resolution": None}, "pair_incomplete"),
        ({"kind": "recomputed"}, "derived_reference"),
        ({"roots": []}, "lineage_incomplete"),
    ],
)
def test_flow_pair_failures_do_not_invalidate_other_patterns(patch, reject):
    rows = channels()
    rows["flow_l_min"].update(patch)
    h = run(observations=rows)["hypotheses"]
    assert (
        h["low_flow"]["status"] == "unresolved"
        and reject in h["low_flow"]["missing"]["flow_l_min"]
    )
    assert h["shunt"]["status"] == "pattern_present"


def test_gradient_and_ordering_guards():
    rows = channels()
    rows["arterial_ml_dl"]["value"] = 21
    r = run(observations=rows)
    assert (
        "incompatible_contents" in r["gaps"]
        and r["hypotheses"]["shunt"]["status"] == "unresolved"
    )
    rows["arterial_ml_dl"]["value"] = 19.98
    rows["venous_ml_dl"]["value"] = 19.98
    r = run(observations=rows)
    assert (
        "unresolved_gradient" in r["gaps"]
        and r["hypotheses"]["shunt"]["status"] == "unresolved"
    )


def test_invalid_metadata_and_missing_ancestry():
    for patch in ({"fit_roots": None}, {"lineage_complete": False}):
        r = run(observations=channels(), **patch)
        assert all(v["status"] == "unresolved" for v in r["hypotheses"].values())
    for patch in (
        {"scope": "patient"},
        {"name": "test"},
        {"as_of_s": True},
        {"observations": {"unknown": {}}},
        *(
            {"observations": {"sao2_pct": p}}
            for p in (
                {"value": True},
                {"value": float("inf")},
                {"value": 101},
                {"roots": [1, "1"]},
                {"resolution": 0},
                {"baseline_at_s": 2, "at_s": 1},
                {"at_s": 2, "available_s": 1},
            )
        ),
    ):
        with pytest.raises(ValueError):
            run(**patch)
    with pytest.raises(ValueError):
        parse(b'{"scope":"synthetic","as_of_s":1,"as_of_s":2,"observations":{}}')


def test_regional_replay_cannot_count_a_relabelled_sample_or_recomputation():
    r = run(**json.loads(EXAMPLE.with_name("regional.json").read_bytes()))
    assert r["hypotheses"]["regional"]["status"] == "unresolved"
    assert {"shared_source", "derived_reference", "used_for_fit"} <= set(r["gaps"])
    assert r["shared_source_groups"] == [
        ["arterial_ml_dl", "venous_ml_dl"],
        ["bypass_fraction", "va_q_ratio"],
    ]
    assert r["unresolved_alternatives"] == ["low_vq", "bypass"]
    rows = channels()
    rows["flow_l_min"].update(sample_id="14", baseline_sample_id=14)
    assert "repeated_sample" in run(observations=rows)["gaps"]
    rows["flow_l_min"].update(sample_id=None)
    assert "sample_id_incomplete" in run(observations=rows)["gaps"]


def test_shared_channels_form_one_connected_group_without_exposing_acquisition_ids():
    obs = {
        "bypass_fraction": {"roots": ["raw"]},
        "va_q_ratio": {"roots": ["other"]},
        "fio2_fraction": {"roots": ["raw", "other"]},
    }
    out = run(observations=obs)
    assert out["shared_source_groups"] == [
        ["bypass_fraction", "fio2_fraction", "va_q_ratio"]
    ]
    assert all(token not in json.dumps(out) for token in ('"raw"', '"other"'))


@pytest.mark.parametrize(
    "va,bypass,patterns",
    [(0.5, 0.1, ["low_vq"]), (0.8, 0.2, ["bypass"]), (0.5, 0.2, ["low_vq", "bypass"])],
)
def test_distinct_matched_patterns_cannot_establish_a_cause(va, bypass, patterns):
    rows = channels()
    rows["va_q_ratio"] = rows["flow_l_min"] | {
        "roots": ["zone"],
        "value": va,
        "baseline_value": 0.8,
    }
    rows["bypass_fraction"] = rows["flow_l_min"] | {
        "roots": ["bypass"],
        "value": bypass,
        "baseline_value": 0.1,
    }
    out = run(observations=rows)
    region = out["hypotheses"]["regional"]
    assert region["status"] == "paired_changes" and region["patterns"] == patterns
    assert out["unresolved_alternatives"] == ["low_vq", "bypass"]
    rows["fio2_fraction"]["value"] = 0.9
    assert (
        run(observations=rows)["hypotheses"]["regional"]["status"]
        == "contrast_not_matched"
    )
    rows["bypass_fraction"]["value"] = 20
    with pytest.raises(ValueError):
        run(observations=rows)
