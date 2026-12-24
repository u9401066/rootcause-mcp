"""Screen a synthetic pair of measurement windows. No access to source values."""

import asyncio
import json
import sys
from typing import Literal

import yaml
from examples.observation_timing_review.review import (
    LIMIT,
    Acquisition,
    Document,
    Milliseconds,
    Tag,
    unique_object,
)
from mcp.types import TextResourceContents
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from rootcause_mcp.interface.resources import read_clinical_resource

URI = "clinical://protocols/regional-review"
BOUNDARY = {
    "case_state": "PRELIMINARY",
    "evidence_added": False,
    "eligible_for_calibration": False,
    "clinical_causality_established": False,
    "reviewer_required": True,
    "hypoxia_established": False,
    "statistical_independence_established": False,
}


class Channel(Acquisition):
    start_ms: Milliseconds | None
    quality_accepted: bool | None
    effective_support_known: bool

    @model_validator(mode="after")
    def positive_window(self) -> "Channel":
        if (
            self.start_ms is not None
            and self.observed_ms is not None
            and self.observed_ms <= self.start_ms
        ):
            raise ValueError("Empty or reversed support")
        return self

    def stop(self, cutoff: int) -> str | None:
        if gap := self.gap(cutoff):
            return gap
        if self.start_ms is None or not self.effective_support_known:
            return "support_unknown"
        if not self.quality_accepted:
            return "quality_unverified"
        return None


class Pressure(Channel):
    kind: Literal["mean_pressure", "instant_pressure", "prediction"]


class Regional(Channel):
    kind: Literal[
        "tcd_velocity",
        "regional_saturation",
        "brain_oxygen_delivery",
        "brain_oxygen_uptake",
        "arterial_saturation",
        "prediction",
    ]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    scope: Literal["synthetic"]
    as_of_ms: Milliseconds
    fit_roots: list[Tag] = Field(max_length=32)
    fit_lineage_complete: bool
    pressure: Pressure
    regional: Regional | None

    @field_validator("fit_roots")
    @classmethod
    def distinct(cls, roots: list[int]) -> list[int]:
        if len(roots) != len(set(roots)):
            raise ValueError("Repeated fit root")
        return roots


def _pair_gap(p: Pressure, r: Regional) -> str | None:
    if p.kind != "mean_pressure" or r.kind in {"prediction", "arterial_saturation"}:
        return "wrong_observable"
    if (p.path, p.epoch) != (r.path, r.epoch):
        return "different_setup"
    if (p.start_ms, p.observed_ms) != (r.start_ms, r.observed_ms):
        return "window_mismatch"
    if set(p.roots).intersection(r.roots):
        return "shared_source"
    return None


def screen(q: Request) -> Document:
    p, r = q.pressure, q.regional
    p_stop = p.stop(q.as_of_ms)
    r_stop = r.stop(q.as_of_ms) if r else "missing_regional"
    gap = p_stop or r_stop
    if r and gap is None:
        gap = _pair_gap(p, r)
        if gap is None:
            if not q.fit_lineage_complete:
                gap = "fit_lineage_unknown"
            elif set(q.fit_roots).intersection(p.roots + r.roots):
                gap = "fit_overlap"
    return {
        **BOUNDARY,
        "pressure_channel_stop": p_stop,
        "regional_channel_stop": r_stop,
        "pair_for_review": gap is None,
        "stop": gap,
        "proxy_only": bool(
            r
            and r.kind
            in {"tcd_velocity", "regional_saturation", "brain_oxygen_delivery"}
        ),
        "uptake_for_review": bool(
            gap is None and r and r.kind == "brain_oxygen_uptake"
        ),
    }


def parse(raw: bytes) -> Request:
    if len(raw) > LIMIT:
        raise ValueError("Input size")
    return Request.model_validate(
        json.loads(raw.decode(), object_pairs_hook=unique_object)
    )


async def review(q: Request) -> Document:
    (item,) = (await read_clinical_resource(URI)).contents
    if (
        not isinstance(item, TextResourceContents)
        or item.mime_type != "application/yaml"
    ):
        raise ValueError("Missing protocol")
    protocol = yaml.safe_load(item.text)
    if (
        not isinstance(protocol, dict)
        or protocol.get("schema_version") != "1.0"
        or protocol.get("status") != "read_only_synthetic_design_review"
        or protocol.get("decision_boundary") != BOUNDARY
    ):
        raise ValueError("Unexpected protocol")
    return {
        "evidence_refs": [URI],
        "reviewer_status": "PRELIMINARY",
        "as_of_ms": q.as_of_ms,
        "alternatives": protocol["alternatives"],
        "dependence_review": screen(q),
    }


def main() -> int:
    try:
        result = asyncio.run(review(parse(sys.stdin.buffer.read(LIMIT + 1))))
    except (TypeError, ValueError, KeyError, OSError, RecursionError, yaml.YAMLError):
        print("Invalid synthetic regional metadata or protocol.", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
