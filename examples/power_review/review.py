"""Review synthetic input support and provenance. No patient ingestion or power calculation."""

import asyncio
import json
import sys
from itertools import pairwise
from typing import Annotated, Literal

import yaml
from examples.observation_timing_review.review import Document, Tag, unique_object
from mcp.types import TextResourceContents
from pydantic import BaseModel, ConfigDict, Field, field_validator

from rootcause_mcp.interface.resources import read_clinical_resource

URI = "clinical://protocols/power-review"
BASIS = "synchronized_same_site_piecewise_constant"
LIMIT = 512 * 1024
BOUNDARY = {
    "case_state": "PRELIMINARY",
    "evidence_added": False,
    "eligible_for_calibration": False,
    "clinical_causality_established": False,
    "clinical_validation": False,
    "reviewer_required": True,
    "statistical_independence_established": False,
}
type Clock = Annotated[float, Field(ge=0, le=86_400)]
type Roots = Annotated[list[Tag], Field(max_length=32)]
type Edges = Annotated[list[Clock | None], Field(max_length=4097)]
type Series = Annotated[list[float | None], Field(max_length=4096)]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    scope: Literal["synthetic"]
    as_of_s: Clock
    basis: (
        Literal["synchronized_same_site_piecewise_constant", "window_means", "unknown"]
        | None
    ) = None
    pressure_edges_s: Edges | None = None
    flow_edges_s: Edges | None = None
    delta_pressure_mmhg: Series | None = None
    flow_l_min: Series | None = None
    pressure_roots: Roots | None = None
    flow_roots: Roots | None = None
    pressure_available_s: Clock | None = None
    flow_available_s: Clock | None = None
    reference_edges_s: Edges | None = None
    reference_kind: (
        Literal["measured_hydraulic_power", "recomputed", "prediction", "unknown"]
        | None
    ) = None
    reference_roots: Roots | None = None
    reference_available_s: Clock | None = None
    lineage_complete: bool | None = None

    @field_validator("pressure_roots", "flow_roots", "reference_roots")
    @classmethod
    def distinct(cls, roots: Roots | None) -> Roots | None:
        if roots and len(set(roots)) != len(roots):
            raise ValueError("Repeated root")
        return roots


def support(
    name: str,
    edges: Edges | None,
    available: Clock | None,
    cutoff: Clock,
    gaps: list[str],
) -> bool:
    incompatible = False
    if available is None or available > cutoff:
        gaps.append(name + "_not_available")
    if not edges or None in edges:
        gaps.append(name + "_missing_edges")
    else:
        if len(edges) < 2 or any(
            a >= b for a, b in pairwise(edges) if a is not None and b is not None
        ):
            gaps.append(name + "_invalid_clock")
            incompatible = True
        end = edges[-1]
        if end is not None and available is not None and end > available:
            gaps.append(name + "_reported_before_end")
            incompatible = True
    return incompatible


def pairing(q: Request, gaps: list[str]) -> str:
    incompatible = q.basis == "window_means"
    if q.basis != BASIS:
        gaps.append("missing_covariance" if incompatible else "basis_unknown")
    for name, edges, values, at in (
        ("pressure", q.pressure_edges_s, q.delta_pressure_mmhg, q.pressure_available_s),
        ("flow", q.flow_edges_s, q.flow_l_min, q.flow_available_s),
    ):
        if support(name, edges, at, q.as_of_s, gaps):
            incompatible = True
        if not values or None in values:
            gaps.append(name + "_missing_values")
        elif edges and len(edges) != len(values) + 1:
            gaps.append(name + "_count_mismatch")
            incompatible = True
    if (
        q.pressure_edges_s
        and q.flow_edges_s
        and None not in q.pressure_edges_s + q.flow_edges_s
        and q.pressure_edges_s != q.flow_edges_s
    ):
        gaps.append("window_mismatch")
        incompatible = True
    return "incompatible" if incompatible else ("incomplete" if gaps else "ready")


def reference(q: Request, state: str, gaps: list[str]) -> str:
    known = set(q.pressure_roots or []) | set(q.flow_roots or [])
    if known.intersection(q.reference_roots or []):
        gaps.append("shared_source")
        return "shared_source"
    incompatible = support(
        "reference", q.reference_edges_s, q.reference_available_s, q.as_of_s, gaps
    )
    if q.reference_kind in ("recomputed", "prediction"):
        incompatible = True
        gaps.append("derived_reference")
    elif q.reference_kind != "measured_hydraulic_power":
        gaps.append("reference_kind_unknown")
    if (
        q.reference_edges_s
        and None not in q.reference_edges_s
        and state == "ready"
        and q.reference_edges_s != q.pressure_edges_s
    ):
        incompatible = True
        gaps.append("reference_window_mismatch")
    if not all((q.lineage_complete, q.pressure_roots, q.flow_roots, q.reference_roots)):
        gaps.append("lineage_incomplete")
    if incompatible:
        return "incompatible"
    return "incomplete" if gaps else "reviewable"


async def review(q: Request) -> Document:
    (resource,) = (await read_clinical_resource(URI)).contents
    if (
        not isinstance(resource, TextResourceContents)
        or resource.mime_type != "application/yaml"
    ):
        raise ValueError("Unexpected protocol type")
    protocol = yaml.safe_load(resource.text)
    if (
        protocol.get("schema_version") != "1.0"
        or protocol.get("status") != "read_only_synthetic_design_review"
        or protocol.get("decision_boundary") != BOUNDARY
    ):
        raise ValueError("Unexpected policy")
    gaps: list[str] = []
    state = pairing(q, gaps)
    ref = reference(q, state, gaps)
    return {
        **BOUNDARY,
        "evidence_refs": [URI],
        "pairing": state,
        "reference": ref,
        "gaps": gaps,
    }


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
        print("Invalid synthetic pressure-flow metadata or protocol.", file=sys.stderr)
        return 2
    print(json.dumps(result, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
