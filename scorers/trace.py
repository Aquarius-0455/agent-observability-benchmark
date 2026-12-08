from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class TraceCheck:
    name: str
    passed: bool
    detail: str


def observation_types(observations: Iterable[dict[str, Any]]) -> Counter[str]:
    return Counter(str(item.get("type", "")).upper() for item in observations)


def find_roots(observations: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for item in observations
        if not item.get("parentObservationId")
    ]


def check_single_trace(observations: list[dict[str, Any]]) -> TraceCheck:
    trace_ids = {
        str(item.get("traceId"))
        for item in observations
        if item.get("traceId")
    }
    return TraceCheck(
        "single_trace",
        len(trace_ids) == 1,
        f"trace_ids={sorted(trace_ids)}",
    )


def check_single_root(observations: list[dict[str, Any]]) -> TraceCheck:
    roots = find_roots(observations)
    return TraceCheck(
        "single_root",
        len(roots) == 1,
        f"roots={[item.get('name') for item in roots]}",
    )


def check_parent_links(observations: list[dict[str, Any]]) -> TraceCheck:
    ids = {str(item.get("id")) for item in observations if item.get("id")}
    missing = [
        item.get("parentObservationId")
        for item in observations
        if item.get("parentObservationId")
        and str(item["parentObservationId"]) not in ids
    ]
    return TraceCheck(
        "parent_links",
        not missing,
        f"missing_parent_ids={missing}",
    )


def check_required_types(
    observations: list[dict[str, Any]],
    required_types: Iterable[str],
) -> TraceCheck:
    actual = observation_types(observations)
    missing = [
        item for item in required_types
        if actual[item.upper()] <= 0
    ]
    return TraceCheck(
        "required_types",
        not missing,
        f"missing={missing}, actual={dict(actual)}",
    )


def check_required_name(
    observations: list[dict[str, Any]],
    required_name: str,
) -> TraceCheck:
    names = [str(item.get("name", "")) for item in observations]
    return TraceCheck(
        "required_name",
        any(required_name in name for name in names),
        f"required={required_name}, names={names}",
    )


def check_level(
    root: dict[str, Any],
    expected_level: str,
) -> TraceCheck:
    return TraceCheck(
        "root_level",
        str(root.get("level", "")).upper() == expected_level.upper(),
        f"expected={expected_level}, actual={root.get('level')}",
    )


def check_forbidden_plaintext(
    observations: list[dict[str, Any]],
    forbidden_values: Iterable[str],
) -> TraceCheck:
    serialized = json.dumps(observations, ensure_ascii=False)
    found = [value for value in forbidden_values if value in serialized]
    return TraceCheck(
        "privacy",
        not found,
        f"forbidden_plaintext_found={found}",
    )


def validate_observation_trace(
    observations: list[dict[str, Any]],
    *,
    expected_root: str,
    required_types: Iterable[str] = (),
    required_name: str | None = None,
    expected_level: str | None = None,
    forbidden_plaintext: Iterable[str] = (),
) -> list[TraceCheck]:
    checks = [
        check_single_trace(observations),
        check_single_root(observations),
        check_parent_links(observations),
        check_required_types(observations, required_types),
        check_forbidden_plaintext(observations, forbidden_plaintext),
    ]
    roots = find_roots(observations)
    if roots:
        root = roots[0]
        checks.append(TraceCheck(
            "root_name",
            root.get("name") == expected_root,
            f"expected={expected_root}, actual={root.get('name')}",
        ))
        if expected_level:
            checks.append(check_level(root, expected_level))
    if required_name:
        checks.append(check_required_name(observations, required_name))
    return checks

