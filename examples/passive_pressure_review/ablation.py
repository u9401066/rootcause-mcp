"""Review a synthetic R23 projection without inferring a patient response."""

import asyncio
import json
import sys
from math import isclose
from typing import Annotated, Literal

import yaml
from examples.passive_pressure_review.review import (
    BOUNDARY,
    LIMIT,
    URI,
    Metadata,
    Payload,
    Tag,
    Time,
    read_protocol,
    unique,
)
from pydantic import Field, model_validator

type Volume = Annotated[float, Field(ge=0, le=5000)]
type Roots = Annotated[list[Tag], Field(max_length=32)]


class Store(Metadata):
    interstitialMl: Volume
    alveolarMl: Volume
    proteinG: float = Field(ge=0, le=200)


class Summary(Metadata):
    initialWaterMl: Volume
    initialProteinG: float = Field(ge=0, le=1000)
    tidalVolumeMl: Volume
    dependentTidalVolumeMl: Volume
    filtrationMl: Volume
    proteinLeakG: float = Field(ge=0, le=200)
    waterResidualMl: float
    proteinResidualG: float
    filmResidualMg: float


class Arm(Metadata):
    scenario: Literal["dependent", "uniform", "fixedCompliance"]
    precision: Literal["fp32", "float64"]
    seconds: float
    stepSeconds: float
    reflection: float
    initialStores: list[Store] = Field(min_length=2, max_length=2)
    summary: Summary

    def gaps(self) -> set[str]:
        gaps: set[str] = set()
        if (self.seconds, self.stepSeconds, self.reflection) != (30, 0.125, 0.7):
            gaps.add("unmatched_protocol")
        pairs = [(s.interstitialMl, s.alveolarMl) for s in self.initialStores]
        expected = (
            [(30, 15), (30, 15)] if self.scenario == "uniform" else [(6, 3), (54, 27)]
        )
        if pairs != expected:
            gaps.add("unexpected_distribution")
        s = self.summary
        if s.initialWaterMl != sum(i + a for i, a in pairs):
            gaps.add("inconsistent_initial_water")
        if not isclose(s.initialProteinG, 169.6, rel_tol=0, abs_tol=1e-9) or any(
            not isclose(
                r.proteinG, (10 + r.interstitialMl) * 0.02, rel_tol=0, abs_tol=1e-9
            )
            for r in self.initialStores
        ):
            gaps.add("inconsistent_initial_protein")
        if s.dependentTidalVolumeMl > s.tidalVolumeMl:
            gaps.add("inconsistent_regional_volume")
        if (
            abs(s.waterResidualMl) >= 1e-8
            or abs(s.proteinResidualG) >= 1e-9
            or abs(s.filmResidualMg) >= 1e-10
        ):
            gaps.add("inventory_not_balanced")
        return gaps


class Reference(Metadata):
    kind: Literal["measured", "prediction", "recomputed", "unknown"]
    region: Literal["dependent", "total", "unknown"]
    roots: Roots
    start_ms: Time
    end_ms: Time
    available_ms: Time
    calibrated: bool

    @model_validator(mode="after")
    def aligned(self) -> "Reference":
        if not self.start_ms < self.end_ms <= self.available_ms:
            raise ValueError("Invalid acquisition sequence")
        return self


class Request(Metadata):
    scope: Literal["synthetic"]
    baseline: Arm
    contrast: Arm
    controls_matched: bool
    as_of_ms: Time
    lineage_complete: bool
    model_roots: Roots
    fit_roots: Roots | None = None
    reference: Reference | None = None

    def design_gaps(self) -> list[str]:
        gaps = self.baseline.gaps() | self.contrast.gaps()
        if (
            self.baseline.scenario != "dependent"
            or self.contrast.scenario == "dependent"
        ):
            gaps.add("invalid_pair")
        if self.baseline.precision != self.contrast.precision:
            gaps.add("different_precision")
        if self.as_of_ms < 30000:
            gaps.add("simulation_window_incomplete")
        if not self.controls_matched:
            gaps.add("unmatched_controls")
        return sorted(gaps)

    def reference_gaps(self) -> list[str]:
        ref = self.reference
        if not ref:
            return ["not_observed"]
        gaps = []
        if ref.kind != "measured":
            gaps.append("not_measured")
        if not ref.calibrated:
            gaps.append("uncalibrated")
        if ref.region != "dependent":
            gaps.append("wrong_region")
        # The reported displacement integrates only inspiration in breath six.
        if (ref.start_ms, ref.end_ms) != (25000, 26500):
            gaps.append("wrong_window")
        if ref.available_ms > self.as_of_ms:
            gaps.append("not_available")
        if not (
            self.lineage_complete
            and self.model_roots
            and ref.roots
            and self.fit_roots is not None
        ):
            gaps.append("lineage_incomplete")
        if set(ref.roots).intersection(self.model_roots):
            gaps.append("shared_model_source")
        if set(ref.roots).intersection(self.fit_roots or []):
            gaps.append("used_for_fit")
        return gaps


async def review(request: Request) -> Payload:
    protocol = await read_protocol()
    design = request.design_gaps()
    reference = request.reference_gaps()
    delta = (
        request.contrast.summary.dependentTidalVolumeMl
        - request.baseline.summary.dependentTidalVolumeMl
    )
    return {
        **BOUNDARY,
        "evidence_refs": [URI],
        "clinical_validation": False,
        "statistical_independence_established": False,
        "simulation_contrast": "blocked" if design else "paired_sensitivity_only",
        "contrast": request.contrast.scenario,
        "design_gaps": design,
        "dependent_inspired_delta_ml": None if design else delta,
        "reference_metadata": "blocked" if reference else "ready_for_human_review",
        "reference_gaps": reference,
        "alternatives": protocol["alternatives"],
    }


def parse(raw: bytes) -> Request:
    if len(raw) > LIMIT:
        raise ValueError("Input size")
    return Request.model_validate(json.loads(raw.decode(), object_pairs_hook=unique))


def main() -> int:
    try:
        packet = asyncio.run(review(parse(sys.stdin.buffer.read(LIMIT + 1))))
    except (ValueError, TypeError, KeyError, OSError, RecursionError, yaml.YAMLError):
        print("Invalid synthetic lung pair or protocol.", file=sys.stderr)
        return 2
    print(json.dumps(packet, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
