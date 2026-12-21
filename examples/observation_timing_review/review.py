"""Review a synthetic reference channel before making a prediction. No case writes."""

import asyncio
import json
import sys
from typing import Annotated, Any, Literal

import yaml
from mcp.types import TextResourceContents
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from rootcause_mcp.interface.resources import read_clinical_resource

URI = "clinical://protocols/observation-timing-review"
type Tag = Annotated[int, Field(ge=1, le=4096)]
type Milliseconds = Annotated[int, Field(ge=0, le=86_400_000)]
type Document = dict[str, Any]
LIMIT = 16_384


class Acquisition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: Tag
    epoch: Tag
    state: Literal["recorded", "unknown", "unassessable", "missing"]
    roots: list[Tag] = Field(max_length=16)
    lineage_complete: bool
    observed_ms: Milliseconds | None
    available_ms: Milliseconds | None

    @field_validator("roots")
    @classmethod
    def distinct(cls, roots: list[int]) -> list[int]:
        if len(set(roots)) != len(roots):
            raise ValueError("repeated root")
        return roots

    @model_validator(mode="after")
    def ordered(self) -> "Acquisition":
        if (
            self.observed_ms is not None
            and self.available_ms is not None
            and self.observed_ms > self.available_ms
        ):
            raise ValueError("reversed times")
        return self

    def gap(self, cutoff: int) -> str | None:
        if self.observed_ms is None or self.available_ms is None:
            return "time_unknown"
        if self.available_ms > cutoff:
            return "not_yet_available"
        if self.state != "recorded":
            return self.state
        if not self.roots or not self.lineage_complete:
            return "lineage_unknown"
        return None


class Channel(Acquisition):
    slot: Tag
    kind: Literal[
        "timing_reference",
        "score",
        "derived",
        "model_output",
        "theorem",
        "behavior",
        "recall",
    ]
    error_ms: Milliseconds | None

    def screen(self, index: Acquisition, cutoff: int) -> str | None:
        if gap := self.gap(cutoff):
            return gap
        if self.kind != "timing_reference":
            return "wrong_observable"
        if self.path != index.path or self.epoch != index.epoch:
            return "different_setup"
        if set(self.roots).intersection(index.roots):
            return "shared_acquisition"
        if self.error_ms is None:
            return "precision_unknown"
        return None


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    scope: Literal["synthetic"]
    as_of_ms: Milliseconds
    index: Acquisition
    channels: list[Channel] = Field(max_length=16)

    @field_validator("channels")
    @classmethod
    def unique_slots(cls, channels: list[Channel]) -> list[Channel]:
        if len({channel.slot for channel in channels}) != len(channels):
            raise ValueError("ambiguous slot")
        return channels


async def review(request: Request) -> Document:
    (resource,) = (await read_clinical_resource(URI)).contents
    if (
        not isinstance(resource, TextResourceContents)
        or resource.mime_type != "application/yaml"
    ):
        raise ValueError("protocol type")
    protocol = yaml.safe_load(resource.text)
    boundary = protocol["decision_boundary"]
    if (
        protocol["schema_version"] != "1.0"
        or protocol["status"] != "read_only_synthetic_design_review"
        or boundary
        != {
            "case_state": "PRELIMINARY",
            "evidence_added": False,
            "eligible_for_calibration": False,
            "clinical_causality_established": False,
            "reviewer_required": True,
        }
    ):
        raise ValueError("unexpected protocol")
    issue = request.index.gap(request.as_of_ms)
    eligible = []
    gaps = []
    if issue is None:
        for channel in sorted(request.channels, key=lambda item: item.slot):
            if reason := channel.screen(request.index, request.as_of_ms):
                gaps.append({"slot": channel.slot, "reason": reason})
            else:
                eligible.append({"slot": channel.slot, "error_ms": channel.error_ms})
    if issue:
        action = "recover_index"
    elif not eligible:
        action = "no_reference"
    elif len(eligible) == 1:
        action = "review_reference"
    else:
        action = "review_multiple"
    return {
        "evidence_refs": [URI],
        "time_window": {"scope": request.scope, "as_of_ms": request.as_of_ms},
        "alternatives": protocol["alternatives"],
        "dependence_review": {
            "action": action,
            "index_gap": issue,
            "eligible": eligible,
            "gaps": gaps,
            "boundary": boundary,
        },
        "reviewer_status": boundary["case_state"],
    }


def unique_object(pairs: list[tuple[str, Any]]) -> Document:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def parse(raw: bytes) -> Request:
    if len(raw) > LIMIT:
        raise ValueError("input size")
    return Request.model_validate(
        json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    )


def main() -> int:
    try:
        payload = asyncio.run(review(parse(sys.stdin.buffer.read(LIMIT + 1))))
    except (ValueError, KeyError, TypeError, OSError, RecursionError, yaml.YAMLError):
        print("Invalid synthetic timing metadata or protocol.", file=sys.stderr)
        return 2
    print(json.dumps(payload, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
