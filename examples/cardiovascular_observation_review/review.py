"""Read-only host example for RootCause. No server changes or case writes."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

URI = "clinical://protocols/cardiovascular-observation-review"
DOMAIN = "clinical://domains/cardiovascular-signal-integrity"
Label = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$")]
Document = dict[str, Any]


class Acquisition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    state: Literal["usable", "missing", "unknown"] = "unknown"
    roots: list[Label] = Field(default_factory=list)


class Record(Acquisition):
    kind: Label
    verified: list[Label] = Field(default_factory=list)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    questions: list[Label] = Field(min_length=1)
    index: Acquisition
    records: dict[Label, Record]


def _coverage(
    protocol: Document, request: Request, record: Record
) -> tuple[set[str], list[str]]:
    """A different filename, record ID or explicit flag cannot override shared roots."""
    if record.kind in protocol["excluded"]:
        return set(), [record.kind]
    methods = protocol["comparators"][record.kind]
    checks = set(record.verified)
    common = set(protocol["common_checks"])
    known = common.union(*(set(required) for required in methods.values()))
    if extra := checks - known:
        raise ValueError(f"Unknown checks for {record.kind}: {sorted(extra)}")
    issues = sorted(common - checks)
    if record.state != "usable":
        return set(), ["record_unavailable"]
    if not record.roots:
        issues.append("lineage_unknown")
    elif set(record.roots).intersection(request.index.roots):
        issues.append("shared_roots")
    if issues:
        return set(), issues
    covered = set()
    for question in request.questions:
        if question not in methods:
            continue
        if missing := set(methods[question]) - checks:
            issues.extend(f"{question}.{check}" for check in sorted(missing))
        else:
            covered.add(question)
    return covered, issues or ([] if covered else ["different_question"])


def _check_boundary(protocol: Document, domain: Document) -> None:
    status = "non_normative_retrospective_differential_aid"
    boundary = protocol["decision_boundary"]
    if (
        protocol.get("status") != status
        or domain.get("status") != status
        or boundary.get("case_state") != "PRELIMINARY"
        or boundary.get("clinical_causality_established") is not False
        or boundary.get("eligible_for_calibration") is not False
        or boundary.get("evidence_added") is not False
        or domain["review_contract"].get("eligible_for_calibration") is not False
    ):
        raise ValueError("Require read-only retrospective resources")


def shortlist(protocol: Document, domain: Document, data: Document) -> Document:
    """Return reviewable record IDs and planned comparisons, never patient evidence."""
    if (
        protocol.get("domain_resource") != DOMAIN
        or protocol.get("schema_version") != "1.0"
    ):
        raise ValueError("Unsupported review protocol")
    _check_boundary(protocol, domain)
    request = Request.model_validate(data)
    if len(set(request.questions)) != len(request.questions):
        raise ValueError("Duplicate review question")
    plans = {}
    for key in request.questions:
        if key not in protocol["questions"]:
            raise ValueError(f"Unknown question: {key}")
        question = protocol["questions"][key]
        review = domain["reviews"][question["review"]]
        candidate = review["candidates"][question["candidate"]]
        plans[key] = {
            "check": candidate["planned_tests"],
            "limit": question["limit"],
            "pmids": [
                domain["references"][ref]["pmid"] for ref in question["references"]
            ],
        }
    for record in request.records.values():
        if (
            record.kind not in protocol["comparators"]
            and record.kind not in protocol["excluded"]
        ):
            raise ValueError(f"Unknown record kind: {record.kind}")
    result: Document = {
        "boundary": protocol["decision_boundary"],
        "plans": plans,
        "next": [],
        "uncovered": sorted(plans),
        "gaps": {},
        "coverage": {},
    }
    if request.index.state != "usable" or not request.index.roots:
        return {**result, "action": "recover_index"}
    covered = {}
    for name, record in request.records.items():
        eligible, gaps = _coverage(protocol, request, record)
        if gaps:
            result["gaps"][name] = gaps
        if eligible:
            covered[name] = eligible
            result["coverage"][name] = sorted(eligible)
    # Set inclusion only. Equally useful or incomparable records remain tied.
    # All records are alternatives for one review, never additive evidence.
    choices = sorted(
        name
        for name, questions in covered.items()
        if not any(questions < other for other in covered.values())
    )
    result["next"] = choices
    result["uncovered"] = sorted(set(plans).difference(*covered.values()))
    result["action"] = (
        "recover_comparator"
        if not choices
        else "inspect_record"
        if len(choices) == 1
        else "retain_alternatives"
    )
    return result
