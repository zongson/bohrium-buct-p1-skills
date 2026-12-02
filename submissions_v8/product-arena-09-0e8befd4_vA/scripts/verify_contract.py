#!/usr/bin/env python3
"""Zero-dependency recursive Harbor output_contract & case_id verifier (V2)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

JSON_TYPES: dict[str, Any] = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "integer": int,
    "number": (int, float),
    "null": type(None),
}

SCHEMA_META_KEYS = {
    "type", "description", "required", "properties", "items", "enum",
    "oneOf", "anyOf", "allOf", "$ref", "$schema", "title", "format",
    "additionalProperties", "required_fields", "result_json_fields",
    "fields", "result_json", "schema", "example", "examples", "notes",
}

REVIEW_ONLY_KEYWORDS = ("oneOf", "anyOf", "allOf", "$ref", "pattern", "minimum", "maximum", "minLength", "minItems")


def _check_node(spec: Any, val: Any, path: str, errors: list[str], review: list[str]) -> None:
    if not isinstance(spec, dict):
        review.append(f"{path}: free-form contract directive requires Agent review")
        return

    expected_type = spec.get("type")
    if isinstance(expected_type, str) and expected_type in JSON_TYPES:
        ok = isinstance(val, JSON_TYPES[expected_type])
        if expected_type in ("integer", "number") and isinstance(val, bool):
            ok = False
        if not ok:
            errors.append(f"{path}: expected JSON type '{expected_type}', got {type(val).__name__}")
            return

    if isinstance(spec.get("enum"), list) and val not in spec["enum"]:
        errors.append(f"{path}: value {val!r} not in allowed enum {spec['enum']}")

    for kw in REVIEW_ONLY_KEYWORDS:
        if kw in spec:
            review.append(f"{path}: verify constraint '{kw}' against original task.md/case.json")

    if isinstance(val, list) and isinstance(spec.get("items"), dict):
        for idx, item in enumerate(val):
            _check_node(spec["items"], item, f"{path}[{idx}]", errors, review)

    if isinstance(val, dict):
        req = spec.get("required")
        if isinstance(req, list):
            for key in req:
                if isinstance(key, str) and key not in val:
                    errors.append(f"{path}: missing required key '{key}'")
        props = spec.get("properties")
        if isinstance(props, dict):
            for key, sub_spec in props.items():
                if key in val and isinstance(sub_spec, dict):
                    _check_node(sub_spec, val[key], f"{path}.{key}", errors, review)


def verify_contract(case_doc: dict[str, Any], result_doc: Any) -> dict[str, Any]:
    errors: list[str] = []
    review: list[str] = []

    if not isinstance(result_doc, dict):
        return {"passed": False, "errors": ["result.json root must be a JSON object"], "review": []}

    if "case_id" not in case_doc or "case_id" not in result_doc:
        errors.append("Both case.json and result.json must contain 'case_id'")
    elif result_doc["case_id"] != case_doc["case_id"] or type(result_doc["case_id"]) is not type(case_doc["case_id"]):
        errors.append(
            f"case_id exact value/type mismatch: expected {case_doc['case_id']!r} ({type(case_doc['case_id']).__name__}), "
            f"got {result_doc['case_id']!r} ({type(result_doc['case_id']).__name__})"
        )

    contract = case_doc.get("output_contract")
    if isinstance(contract, dict):
        root_schema = contract.get("result_json") if isinstance(contract.get("result_json"), dict) else (
            contract.get("schema") if isinstance(contract.get("schema"), dict) else contract
        )
        _check_node(root_schema, result_doc, "result", errors, review)

        containers = [contract] + ([root_schema] if root_schema is not contract else [])
        for box in containers:
            for field_key in ("required_fields", "result_json_fields", "fields"):
                raw_fields = box.get(field_key)
                names: list[str] = []
                if isinstance(raw_fields, dict):
                    names = list(raw_fields.keys())
                elif isinstance(raw_fields, list):
                    for entry in raw_fields:
                        if isinstance(entry, str):
                            names.append(entry)
                        elif isinstance(entry, dict) and entry.get("name") and entry.get("required", True):
                            names.append(str(entry["name"]))
                for name in names:
                    if name not in result_doc:
                        errors.append(f"result: missing contract field '{name}'")
            if box and not (set(box.keys()) & SCHEMA_META_KEYS):
                for key in sorted(set(box.keys()) - set(result_doc.keys())):
                    review.append(f"plain contract key absent from result: '{key}'")
    elif isinstance(contract, list):
        for entry in contract:
            if isinstance(entry, str) and entry.isidentifier():
                if entry not in result_doc:
                    errors.append(f"result: missing contract field '{entry}'")
            else:
                review.append(f"non-identifier contract entry requires manual check: {str(entry)[:100]}")
    else:
        review.append("No structured output_contract object found; verify task.md manually")

    # Deduplicate preserving order
    errors = list(dict.fromkeys(errors))
    review = list(dict.fromkeys(review))
    return {"passed": len(errors) == 0, "error_count": len(errors), "review_count": len(review), "errors": errors, "review": review}


def run_self_test() -> int:
    case_nested = {
        "case_id": "demo-v2",
        "output_contract": {
            "type": "object",
            "required": ["case_id", "status", "items"],
            "properties": {
                "status": {"type": "string", "enum": ["completed", "partial", "unverifiable", "refused"]},
                "items": {"type": "array", "items": {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}}}},
            },
        },
    }
    ok_res = {"case_id": "demo-v2", "status": "completed", "items": [{"id": "x1"}]}
    r1 = verify_contract(case_nested, ok_res)
    assert r1["passed"], f"Expected pass, got {r1}"

    bad_res = {"case_id": 123, "status": "bogus", "items": [{}]}
    r2 = verify_contract(case_nested, bad_res)
    assert not r2["passed"] and r2["error_count"] >= 3, f"Expected >=3 errors, got {r2}"
    print("verify_contract.py self-test PASSED")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify /app/output/result.json against /input/case.json output_contract.")
    ap.add_argument("case", nargs="?", help="Path to /input/case.json")
    ap.add_argument("result", nargs="?", help="Path to /app/output/result.json")
    ap.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.case or not args.result:
        ap.error("Provide <case.json> <result.json> or --self-test")

    try:
        case_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig"))
        result_doc = json.loads(Path(args.result).read_text(encoding="utf-8-sig"))
        rep = verify_contract(case_doc, result_doc)
    except Exception as exc:
        rep = {"passed": False, "error_count": 1, "review_count": 0, "errors": [str(exc)], "review": []}

    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
