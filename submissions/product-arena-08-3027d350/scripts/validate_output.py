#!/usr/bin/env python3
"""Deterministic Harbor output & provenance auditor for Reading-01 (reading-pdf-parser)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

VALID_STATUSES = {"completed", "partial", "unverifiable", "refused"}
CID_RE = re.compile(r"\(cid:\d+\)")


def count_pua(text: str) -> int:
    total = 0
    for ch in text:
        cp = ord(ch)
        if (0xE000 <= cp <= 0xF8FF) or (0xF0000 <= cp <= 0xFFFFD) or (0x100000 <= cp <= 0x10FFFD):
            total += 1
    return total


def extract_required_fields(case_obj: dict[str, Any]) -> list[str]:
    oc = case_obj.get("output_contract")
    if isinstance(oc, dict):
        if isinstance(oc.get("required_fields"), list):
            return [str(x) for x in oc["required_fields"]]
        if isinstance(oc.get("fields"), dict):
            return list(oc["fields"].keys())
        if isinstance(oc.get("properties"), dict):
            return list(oc["properties"].keys())
        return [k for k in oc.keys() if k not in {"description", "notes", "format"}]
    if isinstance(oc, list):
        return [str(x) for x in oc]
    return []


def audit_result(case_obj: dict[str, Any], result_obj: dict[str, Any], struct_obj: dict[str, Any] | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    expected_cid = case_obj.get("case_id")
    if expected_cid and result_obj.get("case_id") != expected_cid:
        errors.append(f"case_id mismatch: expected {expected_cid!r}, got {result_obj.get('case_id')!r}")

    status = result_obj.get("status")
    if status not in VALID_STATUSES:
        errors.append(f"Invalid or missing status {status!r}; expected one of {sorted(VALID_STATUSES)}")

    for req in extract_required_fields(case_obj):
        if req not in result_obj:
            errors.append(f"Missing required output_contract field: {req}")

    for core in ("sources", "uncertainty"):
        if core not in result_obj:
            warnings.append(f"Recommended provenance field missing: {core}")

    if struct_obj is not None:
        blocks = struct_obj.get("blocks") or []
        unanchored = [b.get("block_id") for b in blocks if not b.get("page") or not b.get("bbox")]
        if unanchored:
            errors.append(f"{len(unanchored)} block(s) missing page or bbox anchor: {unanchored[:5]}")

        garbled_blocks = 0
        for b in blocks:
            txt = str(b.get("text", ""))
            if count_pua(txt) >= 2 or len(CID_RE.findall(txt)) >= 2:
                garbled_blocks += 1
        if garbled_blocks > 0 and not result_obj.get("uncertainty"):
            errors.append(f"Found {garbled_blocks} PUA/CID garbled block(s) but result.uncertainty is empty.")

        # Check heading monotonicity
        prev_level = 1
        for sec in struct_obj.get("sections") or []:
            lvl = int(sec.get("level", 2))
            if lvl > prev_level + 1:
                warnings.append(f"Heading level jump {prev_level} -> {lvl} at {sec.get('title')!r}")
            prev_level = lvl

        # Check reading order monotonicity per page
        per_page: dict[int, list[int]] = {}
        for b in blocks:
            per_page.setdefault(int(b.get("page", 0)), []).append(int(b.get("reading_order", 0)))
        for pg, orders in per_page.items():
            if orders != sorted(orders):
                errors.append(f"Non-monotonic reading_order on page {pg}")

    return {
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def run_self_test() -> int:
    case_ok = {"case_id": "test-01", "output_contract": {"required_fields": ["case_id", "status", "sections", "sources", "uncertainty"]}}
    res_ok = {"case_id": "test-01", "status": "completed", "sections": [{"level": 2, "title": "Intro"}], "sources": [{"file": "a.pdf"}], "uncertainty": []}
    struct_ok = {"sections": [{"level": 2, "title": "Intro"}], "blocks": [{"block_id": "p1_b1", "page": 1, "bbox": [0, 0, 100, 20], "reading_order": 1, "text": "Hello"}]}
    r1 = audit_result(case_ok, res_ok, struct_ok)
    assert r1["passed"], f"Expected pass, got {r1}"

    res_bad = {"case_id": "wrong", "status": "completed", "uncertainty": []}
    struct_bad = {"blocks": [{"block_id": "p1_b1", "page": 1, "bbox": [0, 0, 10, 10], "reading_order": 2, "text": "(cid:12)(cid:13)"}, {"block_id": "p1_b2", "page": 1, "reading_order": 1, "text": "x"}]}
    r2 = audit_result(case_ok, res_bad, struct_bad)
    assert not r2["passed"] and r2["error_count"] >= 4, f"Expected failures, got {r2}"
    print("validate_output.py self-test PASSED")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate Reading-01 result.json and document structure IR.")
    ap.add_argument("--case", help="Path to /input/case.json")
    ap.add_argument("--result", help="Path to /app/output/result.json")
    ap.add_argument("--structure", help="Optional path to document_structure.json")
    ap.add_argument("--report", help="Optional output path for JSON audit report")
    ap.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.case or not args.result:
        ap.error("--case and --result are required unless --self-test is set")

    case_obj = json.loads(Path(args.case).read_text(encoding="utf-8"))
    result_obj = json.loads(Path(args.result).read_text(encoding="utf-8"))
    struct_obj = json.loads(Path(args.structure).read_text(encoding="utf-8")) if args.structure and Path(args.structure).exists() else None

    report = audit_result(case_obj, result_obj, struct_obj)
    out = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(out, encoding="utf-8")
    print(out)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
