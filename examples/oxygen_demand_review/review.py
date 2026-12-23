"""Read-only provenance screen for paired gas exchange. No physiological values."""

import asyncio
import json
import sys
from typing import Annotated, Any, Literal

import yaml
from mcp.types import TextResourceContents
from pydantic import BaseModel, ConfigDict, Field, model_validator

from rootcause_mcp.interface.resources import read_clinical_resource

URI = "clinical://protocols/oxygen-demand-review"
LIMIT = 16384
type Time = Annotated[int, Field(ge=0, le=86400000)]
type Root = Annotated[int, Field(ge=1, le=4096)]
type Payload = dict[str, Any]
type Basis = Literal[
    "mean_vo2_stpd",
    "mean_vco2_stpd",
    "independent_not_limited",
    "supply_limited",
    "scale_change_kg",
    "independent_extra_water_change_kg",
    "recorded_intake",
    "weight_regression",
    "simulation",
    "instantaneous_uptake",
    "display_copy",
]
BOUNDARY = {
    "case_state": "PRELIMINARY",
    "evidence_added": False,
    "eligible_for_calibration": False,
    "clinical_causality_established": False,
    "reviewer_required": True,
}


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Channel(Metadata):
    basis: Basis
    start_ms: Time
    end_ms: Time
    available_ms: Time
    roots: Annotated[list[Root], Field(min_length=1, max_length=8)]

    @model_validator(mode="after")
    def ordered(self) -> "Channel":
        if not self.start_ms < self.end_ms <= self.available_ms or len(
            self.roots
        ) != len(set(self.roots)):
            raise ValueError("Invalid interval or repeated source")
        return self

    @property
    def interval(self) -> tuple[int, int]:
        return self.start_ms, self.end_ms


class Epoch(Metadata):
    stable: bool
    gas_stores_steady: bool
    leak_excluded: bool
    vo2: Channel | None = None
    vco2: Channel | None = None
    supply: Channel | None = None


class Request(Metadata):
    scope: Literal["synthetic"]
    as_of_ms: Time
    comparable_rest: bool
    before: Epoch
    after: Epoch
    weight: Channel | None = None
    water: Channel | None = None


def screen(request: Request) -> Payload:
    cutoff = request.as_of_ms

    def visible(x: Channel | None) -> Channel | None:
        return x if x and x.available_ms <= cutoff else None

    gas_sources = {
        root
        for epoch in (request.before, request.after)
        for channel in (visible(epoch.vo2), visible(epoch.vco2))
        if channel
        for root in channel.roots
    }

    def inspect(epoch: Epoch) -> tuple[Payload, tuple[int, int] | None, set[int]]:
        o2, co2, supply = visible(epoch.vo2), visible(epoch.vco2), visible(epoch.supply)
        roots = set(o2.roots if o2 else []) | set(co2.roots if co2 else [])
        shared = bool(o2 and co2 and set(o2.roots) & set(co2.roots))
        aligned = bool(
            o2
            and co2
            and o2.basis == "mean_vo2_stpd"
            and co2.basis == "mean_vco2_stpd"
            and o2.interval == co2.interval
        )
        ready = (
            aligned and epoch.stable and epoch.gas_stores_steady and epoch.leak_excluded
        )
        enough = bool(
            ready
            and supply
            and o2
            and supply.interval == o2.interval
            and supply.basis == "independent_not_limited"
            and gas_sources.isdisjoint(supply.roots)
        )
        return (
            {
                "steady_pair": ready,
                "shared_gas_source": shared,
                "supply_independently_clear": enough,
            },
            o2.interval if o2 and aligned else None,
            roots | set(supply.roots if supply else []),
        )

    before, a, roots_a = inspect(request.before)
    after, b, roots_b = inspect(request.after)
    ordered = bool(a and b and a[1] <= b[0])
    comparable = ordered and request.comparable_rest
    gas_delta = bool(comparable and before["steady_pair"] and after["steady_pair"])
    demand = bool(
        gas_delta
        and before["supply_independently_clear"]
        and after["supply_independently_clear"]
    )
    weight, water = visible(request.weight), visible(request.water)
    roots = roots_a | roots_b
    weight_ok = bool(
        a
        and b
        and ordered
        and weight
        and weight.interval == (a[0], b[1])
        and weight.basis == "scale_change_kg"
        and roots.isdisjoint(weight.roots)
    )
    water_ok = bool(
        weight_ok
        and weight
        and water
        and water.interval == weight.interval
        and water.basis == "independent_extra_water_change_kg"
        and (roots | set(weight.roots)).isdisjoint(water.roots)
    )
    return {
        "before": before,
        "after": after,
        "ordered_windows": ordered,
        "paired_energy_comparison": gas_delta,
        "conditional_demand_comparison": demand,
        "independent_scale": weight_ok,
        "independent_water": water_ok,
        "mass_energy_water_design": demand and water_ok,
        "organ_rates_identified": False,
        "unmet_oxygen_is_measured": False,
        **BOUNDARY,
    }


async def review(request: Request) -> Payload:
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
        "as_of_ms": request.as_of_ms,
        "alternatives": protocol["alternatives"],
        "dependence_review": screen(request),
    }


def unique(pairs: list[tuple[str, Any]]) -> Payload:
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("Repeated field")
    return d


def parse(raw: bytes) -> Request:
    if len(raw) > LIMIT:
        raise ValueError("Input size")
    return Request.model_validate(json.loads(raw.decode(), object_pairs_hook=unique))


def main() -> int:
    try:
        result = asyncio.run(review(parse(sys.stdin.buffer.read(LIMIT + 1))))
    except (ValueError, TypeError, KeyError, OSError, RecursionError, yaml.YAMLError):
        print("Invalid synthetic gas-exchange metadata or protocol.", file=sys.stderr)
        return 2
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
