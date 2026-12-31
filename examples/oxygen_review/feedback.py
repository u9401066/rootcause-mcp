"""Review declared synthetic perturbations without treating a model as its own witness."""

import asyncio
import json
import sys
from typing import Annotated, Literal

import yaml
from examples.observation_timing_review.review import Document, unique_object
from examples.oxygen_review.review import BOUNDARY, URI, read_policy
from pydantic import BaseModel, ConfigDict, Field

LIMIT = 786432
SWITCHES = {
    "noMetabolic": "metabolic",
    "noBrainSignal": "brainSignal",
    "noClearance": "clearance",
}
DRIVERS = {
    "noMetabolic": "debtMl",
    "noBrainSignal": "brainDeficitMlMin",
    "noClearance": "wholeUgMl",
}
type Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Synthetic(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class Reading(Synthetic):
    seconds: float = Field(ge=0, le=300)
    debtMl: float = Field(ge=0, le=5000)
    brainDeficitMlMin: float = Field(ge=0, le=65)
    wholeUgMl: float = Field(ge=0, le=25)
    outputLMin: float = Field(ge=0, le=50)
    mapMmHg: float = Field(ge=0, le=300)


class Flags(Synthetic):
    metabolic: bool
    brainSignal: bool
    clearance: bool


class Arm(Synthetic):
    scenario: Literal["stress", "noMetabolic", "noBrainSignal", "noClearance"]
    precision: Literal["float64", "fp32"]
    protocolSha256: Digest
    initialSha256: Digest
    flags: Flags
    samples: list[Reading] = Field(min_length=1, max_length=1201)

    def flags_match(self) -> bool:
        off = {key for key, value in self.flags.model_dump().items() if not value}
        return off == (
            set() if self.scenario == "stress" else {SWITCHES[self.scenario]}
        )


class Request(Synthetic):
    scope: Literal["synthetic"]
    baseline: Arm
    contrast: Arm
    reference: None

    def gaps(self) -> list[str]:
        a, b = self.baseline, self.contrast
        gaps = []
        if a.scenario != "stress" or b.scenario == "stress":
            gaps.append("wrong_arms")
        if not (a.flags_match() and b.flags_match()):
            gaps.append("unmatched_switches")
        if a.precision != b.precision:
            gaps.append("mixed_precision")
        if a.initialSha256 != b.initialSha256:
            gaps.append("different_initial_state")
        if a.protocolSha256 != b.protocolSha256:
            gaps.append("different_external_inputs")
        clock = [s.seconds for s in a.samples]
        if clock != [s.seconds for s in b.samples]:
            gaps.append("unaligned_times")
        if clock != sorted(set(clock)) or any(not (s * 4).is_integer() for s in clock):
            gaps.append("invalid_clock")
        if not {140, 300}.issubset(clock):
            gaps.append("missing_landmarks")
        return gaps


def parse(raw: bytes) -> Request:
    if len(raw) > LIMIT:
        raise ValueError("Input size")
    return Request.model_validate(
        json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    )


async def review(q: Request) -> Document:
    policy = (await read_policy()).get("feedback_pairs")
    if (
        not isinstance(policy, dict)
        or policy.get("drivers") != DRIVERS
        or policy.get("baseline") != "stress"
        or policy.get("landmark_seconds") != [140, 300]
    ):
        raise ValueError("Unexpected paired design")
    gaps = q.gaps()
    packet = {
        **BOUNDARY,
        "evidence_refs": [URI],
        "simulation_contrast": "blocked" if gaps else "paired_sensitivity_only",
        "contrast": q.contrast.scenario,
        "design_gaps": gaps,
        "reference_gaps": ["not_observed"],
        "source_groups": 1,
        "driver": None,
        "driver_seen": None,
        "output_delta_l_min": None,
        "samples": [],
    }
    if gaps:
        return packet
    driver = DRIVERS[q.contrast.scenario]
    samples = [
        {
            "seconds": a.seconds,
            "baseline_driver": getattr(a, driver),
            "contrast_driver": getattr(b, driver),
            "output_delta_l_min": b.outputLMin - a.outputLMin,
            "map_delta_mm_hg": b.mapMmHg - a.mapMmHg,
        }
        for a, b in zip(q.baseline.samples, q.contrast.samples, strict=True)
    ]
    return {
        **packet,
        "driver": driver,
        "driver_seen": any(s["baseline_driver"] > 0 for s in samples),
        "output_delta_l_min": samples[-1]["output_delta_l_min"],
        "samples": samples,
    }


def main() -> int:
    try:
        packet = asyncio.run(review(parse(sys.stdin.buffer.read(LIMIT + 1))))
    except (ValueError, TypeError, KeyError, OSError, RecursionError, yaml.YAMLError):
        print("Invalid synthetic feedback pair or protocol.", file=sys.stderr)
        return 2
    print(json.dumps(packet, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
