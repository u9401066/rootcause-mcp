"""Read-only metadata checks for a passive breath, with separate observation gates."""

import asyncio
import json
import sys
from typing import Annotated, Any, Literal

import yaml
from mcp.types import TextResourceContents
from pydantic import BaseModel, ConfigDict, Field, model_validator

from rootcause_mcp.interface.resources import read_clinical_resource

URI = "clinical://protocols/passive-pressure-review"
LIMIT = 16384
type Tag = Annotated[int, Field(ge=1, le=4096)]
type Time = Annotated[int, Field(ge=0, le=86400000)]
type Slot = Literal["peep", "plateau", "volume", "peak", "flow", "pes"]
type Payload = dict[str, Any]
EXPECTED: dict[Slot, tuple[str, str]] = {
    "peep": ("total_end_expiratory_hold", "cmH2O"),
    "plateau": ("end_inspiratory_hold", "cmH2O"),
    "volume": ("patient_tidal_volume", "mL"),
    "peak": ("end_flow_peak", "cmH2O"),
    "flow": ("inspiratory_flow", "L/s"),
    "pes": ("esophageal_swing", "cmH2O"),
}
BOUNDARY = {
    "case_state": "PRELIMINARY",
    "evidence_added": False,
    "eligible_for_calibration": False,
    "clinical_causality_established": False,
    "reviewer_required": True,
}


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Reading(Metadata):
    quantity: Literal[
        "total_end_expiratory_hold",
        "end_inspiratory_hold",
        "patient_tidal_volume",
        "end_flow_peak",
        "inspiratory_flow",
        "esophageal_swing",
        "machine_setting",
        "calculated",
        "simulated",
        "saturation",
        "end_tidal",
        "unknown",
    ]
    unit: Literal["cmH2O", "mL", "L/s", "L", "mmHg", "percent", "unknown"]
    port: Tag
    roots: list[Tag] = Field(max_length=16)
    lineage_complete: bool
    epoch: Tag
    breath: Tag
    start_ms: Time | None
    end_ms: Time | None
    available_ms: Time | None
    absolute_error: Annotated[float, Field(ge=0)] | None

    @model_validator(mode="after")
    def validate_bounds(self) -> "Reading":
        if len(set(self.roots)) != len(self.roots):
            raise ValueError("duplicate acquisition")
        ordered = [
            x for x in (self.start_ms, self.end_ms, self.available_ms) if x is not None
        ]
        if ordered != sorted(ordered):
            raise ValueError("invalid time order")
        return self

    def reason(self, slot: Slot, request: "Request") -> str | None:
        if self.available_ms is None or self.start_ms is None or self.end_ms is None:
            return "missing_clock"
        if self.available_ms > request.as_of_ms:
            return "not_yet_available"
        if self.epoch != request.epoch or self.breath != request.breath:
            return "different_context"
        if not self.lineage_complete or not self.roots:
            return "unverified_source"
        if (self.quantity, self.unit) != EXPECTED[slot]:
            return "quantity_or_unit"
        return "unknown_error" if self.absolute_error is None else None


class Conditions(Metadata):
    passive: bool | None
    leak_free: bool | None
    equilibrated_holds: bool | None
    stable_linear_mechanics: bool | None
    constant_flow: bool | None
    calibrated_pes: bool | None
    representative_pes: bool | None


class Request(Metadata):
    scope: Literal["synthetic"]
    as_of_ms: Time
    epoch: Tag
    breath: Tag
    conditions: Conditions
    channels: dict[Slot, Reading | None]


def screen(request: Request) -> Payload:
    available: dict[Slot, Reading] = {}
    issues: dict[Slot, str] = {}
    for slot in EXPECTED:
        row = request.channels.get(slot)
        reason = row.reason(slot, request) if row is not None else "missing"
        if reason is not None:
            issues[slot] = reason
        elif row is not None:
            available[slot] = row
    c = request.conditions.model_dump()

    def checks(*names: str) -> list[str]:
        return [
            name + ("_unknown" if c[name] is None else "_failed")
            for name in names
            if c[name] is not True
        ]

    def gaps(*slots: Slot) -> list[str]:
        return [f"{slot}.{issues[slot]}" for slot in slots if slot in issues]

    base = gaps("peep", "plateau", "volume") + checks(
        "passive", "leak_free", "equilibrated_holds", "stable_linear_mechanics"
    )
    resistive = gaps("peak", "flow") + checks("constant_flow")
    split = gaps("pes") + checks("calibrated_pes", "representative_pes")
    if not base:
        low, high, vol = available["peep"], available["plateau"], available["volume"]
        if len({low.port, high.port, vol.port}) != 1:
            base.append("mismatched_patient_port")
        if (
            low.start_ms is None
            or low.end_ms is None
            or vol.start_ms is None
            or vol.end_ms is None
            or high.start_ms is None
            or high.end_ms is None
            or not (
                low.start_ms
                < low.end_ms
                <= vol.start_ms
                < vol.end_ms
                <= high.start_ms
                < high.end_ms
            )
        ):
            base.append("unpaired_holds")
        if not resistive:
            peak, flow = available["peak"], available["flow"]
            if peak.port != low.port or flow.port != low.port:
                resistive.append("different_pressure_flow_port")
            if (
                (flow.start_ms, flow.end_ms) != (vol.start_ms, vol.end_ms)
                or peak.end_ms != vol.end_ms
                or peak.start_ms != peak.end_ms
            ):
                resistive.append("flow_or_peak_misaligned")
        if not split:
            pes = available["pes"]
            if (pes.start_ms, pes.end_ms) != (low.end_ms, high.end_ms):
                split.append("different_endpoints")
            if pes.port == low.port or any(
                set(pes.roots) & set(x.roots) for x in (low, high, vol)
            ):
                split.append("shared_acquisition")

    def shared(a: Slot, b: Slot) -> bool:
        return (
            a in available
            and b in available
            and not set(available[a].roots).isdisjoint(available[b].roots)
        )

    return {
        "total_mechanics": not base,
        "constant_flow_resistance": not (base or resistive),
        "lung_wall_partition": not (base or split),
        "common_pressure_roots": shared("peep", "plateau")
        or shared("plateau", "peak")
        or shared("peep", "peak"),
        "gaps": {"base": base, "resistance": resistive, "partition": split},
        "gas_transfer_identified": False,
        "boundary": BOUNDARY,
    }


async def read_protocol() -> Payload:
    (item,) = (await read_clinical_resource(URI)).contents
    if (
        not isinstance(item, TextResourceContents)
        or item.mime_type != "application/yaml"
    ):
        raise ValueError("protocol type")
    protocol = yaml.safe_load(item.text)
    if (
        not isinstance(protocol, dict)
        or protocol["schema_version"] != "1.0"
        or protocol["status"] != "read_only_synthetic_design_review"
        or protocol["decision_boundary"] != BOUNDARY
    ):
        raise ValueError("unexpected protocol")
    return protocol


async def review(request: Request) -> Payload:
    protocol = await read_protocol()
    return {
        "evidence_refs": [URI],
        "time_window": {
            "scope": request.scope,
            "as_of_ms": request.as_of_ms,
            "epoch": request.epoch,
            "breath": request.breath,
        },
        "alternatives": protocol["alternatives"],
        "dependence_review": screen(request),
        "reviewer_status": "PRELIMINARY",
    }


def unique(pairs: list[tuple[str, Any]]) -> Payload:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate field")
    return data


def parse(raw: bytes) -> Request:
    if len(raw) > LIMIT:
        raise ValueError("input size")
    return Request.model_validate(json.loads(raw.decode(), object_pairs_hook=unique))


def main() -> int:
    try:
        packet = asyncio.run(review(parse(sys.stdin.buffer.read(LIMIT + 1))))
    except (ValueError, TypeError, KeyError, OSError, RecursionError, yaml.YAMLError):
        print("Invalid synthetic pressure metadata or protocol.", file=sys.stderr)
        return 2
    print(json.dumps(packet, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
