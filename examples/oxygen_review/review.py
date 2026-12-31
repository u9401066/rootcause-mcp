"""Audit predeclared synthetic oxygen patterns without case writes, diagnosis or likelihood ratios."""

import asyncio
import json
import sys
from collections import Counter
from decimal import Decimal
from itertools import combinations
from typing import Annotated, Literal

import yaml
from examples.observation_timing_review.review import Document, unique_object
from mcp.types import TextResourceContents
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from rootcause_mcp.interface.resources import read_clinical_resource

URI = "clinical://protocols/oxygen-review"
LIMIT = 32768
BOUNDARY = {
    "case_state": "PRELIMINARY",
    "evidence_added": False,
    "eligible_for_calibration": False,
    "clinical_causality_established": False,
    "clinical_validation": False,
    "reviewer_required": True,
    "statistical_independence_established": False,
}
type Clock = Annotated[float, Field(ge=0, le=86400)]
type Root = (
    Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")]
    | Annotated[int, Field(ge=1, le=4096)]
)
type Roots = Annotated[list[Root], Field(max_length=32)]
# Synthetic data contract. The upper limits are input guards, never diagnostic cutoffs.
LIMITS = {
    "arterial_ml_dl": 50,
    "sao2_pct": 100,
    "fio2_fraction": 1,
    "flow_l_min": 50,
    "ventilation_l_min": 200,
    "paco2_mmhg": 1000,
    "venous_ml_dl": 50,
    "capillary_ml_dl": 50,
    "lung_water_ml": 20000,
    "spo2_pct": 100,
    "pi_pct": 100,
}
# 0 means within caller-supplied resolution. These patterns intentionally overlap.
PATTERNS = {
    "low_flow": {"flow_l_min": -1, "arterial_ml_dl": 0},
    "hypoventilation": {
        "ventilation_l_min": -1,
        "paco2_mmhg": 1,
        "fio2_fraction": 0,
        "sao2_pct": -1,
    },
    "shunt": {
        "lung_water_ml": 1,
        "arterial_ml_dl": -1,
        "venous_ml_dl": 0,
        "capillary_ml_dl": 0,
        "fio2_fraction": 0,
    },
    "sensor": {"spo2_pct": -1, "pi_pct": -1, "sao2_pct": 0},
}


class Observation(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)
    value: float | None = Field(default=None, ge=0)
    baseline_value: float | None = Field(default=None, ge=0)
    resolution: float | None = Field(default=None, gt=0)
    at_s: Clock | None = None
    baseline_at_s: Clock | None = None
    available_s: Clock | None = None
    roots: Roots | None = None
    kind: Literal["prediction", "recomputed", "measured", "unknown"] = "unknown"

    @model_validator(mode="after")
    def validate_pair(self) -> "Observation":
        if self.at_s is not None:
            if self.baseline_at_s is not None and self.baseline_at_s >= self.at_s:
                raise ValueError("Expected an earlier baseline")
            if self.available_s is not None and self.available_s < self.at_s:
                raise ValueError("Cannot report the pair before the sample")
        if self.roots and len(set(map(str, self.roots))) != len(self.roots):
            raise ValueError("Repeated acquisition")
        return self

    def change(self) -> int:
        if self.value is None or self.baseline_value is None or self.resolution is None:
            raise ValueError("Incomplete change")
        delta = Decimal(str(self.value)) - Decimal(str(self.baseline_value))
        if abs(delta) <= Decimal(str(self.resolution)):
            return 0
        return 1 if delta > 0 else -1


class Request(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)
    scope: Literal["synthetic"]
    as_of_s: Clock
    observations: dict[str, Observation]
    lineage_complete: bool | None = None
    fit_roots: Roots | None = None

    @field_validator("observations")
    @classmethod
    def valid_units(
        cls, observations: dict[str, Observation]
    ) -> dict[str, Observation]:
        for k, v in observations.items():
            if k not in LIMITS or any(
                n is not None and n > LIMITS[k]
                for n in (v.value, v.baseline_value, v.resolution)
            ):
                raise ValueError("Unknown channel or out of range")
        return observations

    def blockers(self, k: str) -> list[str]:
        v = self.observations.get(k)
        if not v:
            return ["not_observed"]
        reasons = []
        if v.kind in ("prediction", "recomputed"):
            reasons.append("derived_reference")
        elif v.kind != "measured":
            reasons.append("origin_unknown")
        if v.available_s is None or v.available_s > self.as_of_s:
            reasons.append("not_available")
        if None in (v.baseline_at_s, v.at_s, v.baseline_value, v.value, v.resolution):
            reasons.append("pair_incomplete")
        if not (self.lineage_complete and v.roots and self.fit_roots is not None):
            reasons.append("lineage_incomplete")
        if set(map(str, v.roots or [])).intersection(map(str, self.fit_roots or [])):
            reasons.append("used_for_fit")
        return reasons


def check_support(
    name: str, known: dict[str, Observation], missing: dict[str, list[str]]
) -> None:
    clocks = {(v.baseline_at_s, v.at_s) for v in known.values()}
    if len(clocks) > 1:
        for k in known:
            missing[k] = ["unaligned_pair"]
    for left, right in combinations(known, 2):
        # The same pulse sensor normally supplies PI and SpO2 as one observation stream.
        if {left, right} == {"spo2_pct", "pi_pct"}:
            continue
        if set(map(str, known[left].roots or [])).intersection(
            map(str, known[right].roots or [])
        ):
            for k in (left, right):
                if "shared_source" not in missing.setdefault(k, []):
                    missing[k].append("shared_source")
    if not missing and name == "shunt":
        for field in ("value", "baseline_value"):
            if not (
                getattr(known["venous_ml_dl"], field)
                <= getattr(known["arterial_ml_dl"], field)
                <= getattr(known["capillary_ml_dl"], field)
            ):
                missing["arterial_ml_dl"] = ["incompatible_contents"]
                break
            gradient = Decimal(str(getattr(known["capillary_ml_dl"], field))) - Decimal(
                str(getattr(known["venous_ml_dl"], field))
            )
            resolution = Decimal(str(known["capillary_ml_dl"].resolution)) + Decimal(
                str(known["venous_ml_dl"].resolution)
            )
            if gradient <= resolution:
                missing["capillary_ml_dl"] = ["unresolved_gradient"]
                missing["venous_ml_dl"] = ["unresolved_gradient"]
                break


def screen(q: Request) -> Document:
    problems = {k: reasons for k in LIMITS if (reasons := q.blockers(k))}
    hypotheses = {}
    need = Counter()
    for name, pattern in PATTERNS.items():
        missing = {k: problems[k] for k in pattern if k in problems}
        known = {k: q.observations[k] for k in pattern if k not in missing}
        check_support(name, known, missing)
        if missing:
            need.update(missing.keys())
            status = "unresolved"
        else:
            status = (
                "pattern_present"
                if all(known[k].change() == sign for k, sign in pattern.items())
                else "pattern_absent"
            )
        hypotheses[name] = {"status": status, "missing": missing}
    gaps = sorted(
        {
            reason
            for h in hypotheses.values()
            for reasons in h["missing"].values()
            for reason in reasons
        }
    )
    largest = max(need.values(), default=0)
    priority = [k for k in LIMITS if largest and need[k] == largest]
    return {
        **BOUNDARY,
        "evidence_refs": [URI],
        "hypotheses": hypotheses,
        "gaps": gaps,
        "next_observation": priority[0] if priority else None,
        "tied_observations": priority,
        "unresolved_patterns_per_channel": dict(need),
    }


async def review(q: Request) -> Document:
    (resource,) = (await read_clinical_resource(URI)).contents
    if (
        not isinstance(resource, TextResourceContents)
        or resource.mime_type != "application/yaml"
    ):
        raise ValueError("Unexpected protocol type")
    protocol = yaml.safe_load(resource.text)
    if (
        not isinstance(protocol, dict)
        or protocol.get("schema_version") != "1.0"
        or protocol.get("status") != "read_only_synthetic_design_review"
        or protocol.get("decision_boundary") != BOUNDARY
    ):
        raise ValueError("Unexpected policy")
    return screen(q)


def parse(raw: bytes) -> Request:
    if len(raw) > LIMIT:
        raise ValueError("Input size")
    return Request.model_validate(
        json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    )


def main() -> int:
    try:
        result = asyncio.run(review(parse(sys.stdin.buffer.read(LIMIT + 1))))
    except (ValueError, KeyError, TypeError, OSError, RecursionError, yaml.YAMLError):
        print("Invalid synthetic oxygen review or protocol.", file=sys.stderr)
        return 2
    print(json.dumps(result, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
