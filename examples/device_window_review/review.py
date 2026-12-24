"""Check synthetic report support at cutoff. Never infer a patient measurement."""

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
    unique_object,
)
from mcp.types import TextResourceContents
from pydantic import BaseModel, ConfigDict, model_validator

from rootcause_mcp.interface.resources import read_clinical_resource

URI = "clinical://protocols/device-window-review"
BOUNDARY = {
    "case_state": "PRELIMINARY",
    "evidence_added": False,
    "eligible_for_calibration": False,
    "clinical_causality_established": False,
    "reviewer_required": True,
}


class Finger(Acquisition):
    kind: Literal["pulse_display", "arterial_saturation", "copy", "prediction"]
    readable: bool | None
    calibrated: bool | None
    support_known: bool


class Reference(Acquisition):
    kind: Literal["arterial_reference", "copy", "prediction"]
    matches_effective_window: bool | None


class Bag(Acquisition):
    kind: Literal["bag_collection", "excretion", "prediction"]
    start_ms: Milliseconds | None
    removals_complete: bool | None
    collection_complete: bool | None
    uncontaminated: bool | None
    line_history_known: bool
    patency_confirmed: bool | None


class Weight(Acquisition):
    kind: Literal["documented_weight", "inferred", "prediction"]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    scope: Literal["synthetic"]
    as_of_ms: Milliseconds
    finger: Finger | None = None
    reference: Reference | None = None
    bag: Bag | None = None
    weight: Weight | None = None

    @model_validator(mode="after")
    def check_pairing(self) -> "Request":
        if self.bag is None and self.finger is None:
            raise ValueError("Missing apparatus")
        if (self.reference and not self.finger) or (self.weight and not self.bag):
            raise ValueError("Missing index channel")
        if (
            self.bag
            and self.bag.start_ms is not None
            and self.bag.observed_ms is not None
            and self.bag.start_ms >= self.bag.observed_ms
        ):
            raise ValueError("A collection needs a positive measurement window")
        return self


def linked(first: Acquisition, second: Acquisition | None, cutoff: int) -> str | None:
    if not second:
        return "missing"
    if gap := second.gap(cutoff):
        return gap
    if (first.path, first.epoch) != (second.path, second.epoch):
        return "different_setup"
    if set(first.roots).intersection(second.roots):
        return "shared_source"
    return None


def screen(q: Request) -> Document:
    f, r, b, w = q.finger, q.reference, q.bag, q.weight
    cutoff = q.as_of_ms
    out = {
        **BOUNDARY,
        "arterial_saturation_imputed": False,
        "production_observed": False,
        "anuria_established": False,
    }
    if f:
        stop = f.gap(cutoff)
        if stop is None:
            if f.kind != "pulse_display":
                stop = "wrong_observable"
            elif not f.readable or not f.calibrated:
                stop = "pulse_or_calibration_unverified"
        compare = stop or linked(f, r, cutoff)
        if compare is None and r:
            if r.kind != "arterial_reference":
                compare = "wrong_reference"
            elif (
                not f.support_known
                or not r.matches_effective_window
                or r.observed_ms > f.observed_ms
            ):
                compare = "time_support_unverified"
        out["finger"] = {
            "display_available": stop is None,
            "stop": stop,
            "pair_for_review": compare is None,
            "pair_stop": compare,
        }
    if b:
        gap = b.gap(cutoff)
        if gap is None:
            if b.kind != "bag_collection":
                gap = "wrong_observable"
            elif b.start_ms is None or not all(
                [b.collection_complete, b.removals_complete, b.uncontaminated]
            ):
                gap = "incomplete_collection"
        weight_gap = gap or linked(b, w, cutoff)
        if (
            weight_gap is None
            and w
            and (w.kind != "documented_weight" or w.observed_ms > b.observed_ms)
        ):
            weight_gap = "unmatched_weight"
        out["bag"] = {
            "collection_available": gap is None,
            "stop": gap,
            "measurement_seconds": (b.observed_ms - b.start_ms) / 1000
            if gap is None
            else None,
            "weight_normalization_for_review": weight_gap is None,
            "weight_stop": weight_gap,
            "transport_review_needed": bool(
                gap or not b.line_history_known or not b.patency_confirmed
            ),
        }
    return out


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
        or protocol["schema_version"] != "1.0"
        or protocol["status"] != "read_only_synthetic_design_review"
        or protocol["decision_boundary"] != BOUNDARY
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
        print("Invalid synthetic device metadata or protocol.", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
