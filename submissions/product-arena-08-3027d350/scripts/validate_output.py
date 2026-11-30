#!/usr/bin/env python3
"""Deterministic Harbor output & provenance auditor for Reading-01 (reading-pdf-parser V4).

Adapts cleanly to arbitrary output_contract schemas in /input/case.json with --structure optional:
- Always validates case_id exact value/type match, required output_contract fields, status validity
  (when present or required), and unlogged PUA/CID garble inside result.json.
- When --structure (document_structure.json) is provided, additionally audits page/bbox anchors,
  heading monotonicity, per-page reading_order monotonicity, and low_coverage_pages honesty.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

VALID_STATUSES = {"completed", "partial", "unverifiable", "refused"}
CID_RE = re.compile(r"\(cid:\d+\)")
META_KEYS = {"type", "description", "notes", "format", "required", "required_fields", "fields", "properties", "result_json", "schema", "title", "$schema"}


def count_pua(text: str) -> int:
    total = 0
    for ch in text:
        cp = ord(ch)
        if (0xE000 <= cp <= 0xF8FF) or (0xF0000 <= cp <= 0xFFFFD) or (0x100000 <= cp <= 0x10FFFD):
            total += 1
    return total


def _collect_strings(obj: Any) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in {"garbled_provenance", "uncertainty"}:
                continue
            out.extend(_collect_strings(v))
    elif isinstance(obj, list):
        for item in obj:
            out.extend(_collect_strings(item))
    return out


def extract_required_fields(case_obj: dict[str, Any]) -> list[str]:
    oc = case_obj.get("output_contract")
    if isinstance(oc, dict):
        root = oc.get("result_json") if isinstance(oc.get("result_json"), dict) else (
            oc.get("schema") if isinstance(oc.get("schema"), dict) else oc
        )
        names: list[str] = []
        for box in (oc, root):
            if not isinstance(box, dict):
                continue
            for key in ("required", "required_fields", "result_json_fields"):
                val = box.get(key)
                if isinstance(val, list):
                    for item in val:
                        if isinstance(item, str):
                            names.append(item)
                        elif isinstance(item, dict) and item.get("name") and item.get("required", True):
                            names.append(str(item["name"]))
            if isinstance(box.get("fields"), dict):
                names.extend(str(k) for k in box["fields"].keys())
        if names:
            return list(dict.fromkeys(names))
        if isinstance(root.get("properties"), dict) and not root.get("required"):
            return list(root["properties"].keys())
        return [k for k in oc.keys() if k not in META_KEYS]
    if isinstance(oc, list):
        return [str(x) for x in oc if isinstance(x, str) and x.isidentifier()]
    return []


def audit_result(case_obj: dict[str, Any], result_obj: dict[str, Any], struct_obj: dict[str, Any] | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(result_obj, dict):
        return {"passed": False, "error_count": 1, "warning_count": 0, "errors": ["result.json root must be a JSON object"], "warnings": []}

    expected_cid = case_obj.get("case_id")
    if expected_cid is not None:
        got_cid = result_obj.get("case_id")
        if got_cid != expected_cid or type(got_cid) is not type(expected_cid):
            errors.append(f"case_id mismatch: expected {expected_cid!r} ({type(expected_cid).__name__}), got {got_cid!r} ({type(got_cid).__name__})")

    req_fields = extract_required_fields(case_obj)
    for req in req_fields:
        if req not in result_obj:
            errors.append(f"Missing required output_contract field: {req}")

    if "status" in result_obj:
        status = result_obj.get("status")
        if status not in VALID_STATUSES:
            errors.append(f"Invalid status {status!r}; expected one of {sorted(VALID_STATUSES)}")
    elif "status" not in req_fields:
        warnings.append("Optional recommended field 'status' not present in result.json.")

    for core in ("sources", "uncertainty"):
        if core not in result_obj:
            warnings.append(f"Recommended provenance field missing: {core}")

    # Direct result.json garble check (works even when --structure is omitted)
    result_garbled = sum(
        1 for s in _collect_strings(result_obj)
        if count_pua(s) >= 2 or len(CID_RE.findall(s)) >= 2
    )
    if result_garbled > 0 and not result_obj.get("uncertainty"):
        errors.append(f"Found {result_garbled} PUA/CID garbled string(s) in result.json but uncertainty is empty.")

    # Optional IR structure audit when --structure is supplied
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
            errors.append(f"Found {garbled_blocks} PUA/CID garbled block(s) in structure IR but result.uncertainty is empty.")

        low_cov = struct_obj.get("low_coverage_pages") or []
        if low_cov and not result_obj.get("uncertainty"):
            warnings.append(
                f"Structure IR flagged {len(low_cov)} low_coverage_pages ({[p.get('page') for p in low_cov]}); "
                f"review recovered_fallback blocks and record any unresolved gaps in result.uncertainty."
            )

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
            if str(struct_obj.get("schema_version", "")).startswith("reading-pdf-parser/v5-red") and orders != list(range(1, len(orders) + 1)):
                errors.append(f"Non-contiguous reading_order on page {pg}: {orders}")

        if str(struct_obj.get("schema_version", "")).startswith("reading-pdf-parser/v5-red"):
            coverage = struct_obj.get("page_coverage")
            if not isinstance(coverage, list):
                errors.append("Red candidate IR requires a page_coverage list (including no-text pages).")
            else:
                covered_pages = [row.get("page") for row in coverage if isinstance(row, dict)]
                expected_pages = list(range(1, int(struct_obj.get("page_count", 0)) + 1))
                if sorted(covered_pages) != expected_pages or len(covered_pages) != len(set(covered_pages)):
                    errors.append(f"page_coverage must reconcile every page exactly once: expected {expected_pages}, got {covered_pages}")
                for row in coverage:
                    if not isinstance(row, dict) or "coverage_ratio" not in row or "final_coverage_ratio" not in row:
                        errors.append("Each page_coverage row needs initial and final coverage_ratio (null allowed for no-text pages).")
                        break
            anomalies = struct_obj.get("quality_anomalies") or {}
            for key in ("formula", "font", "geometry"):
                if not isinstance(anomalies.get(key), list):
                    errors.append(f"Red candidate IR requires quality_anomalies.{key} list")
            for group in struct_obj.get("table_groups") or []:
                if group.get("cross_page") and (len(group.get("pages") or []) < 2 or group.get("row_count_with_provenance") != len(group.get("rows_with_provenance") or [])):
                    errors.append(f"Invalid cross-page table provenance group: {group.get('table_group_id')}")
            ocr_attempted = (struct_obj.get("quality_summary") or {}).get("ocr_pages_attempted") or []
            ocr_applied = (struct_obj.get("quality_summary") or {}).get("ocr_pages_applied") or []
            if set(ocr_attempted) - set(ocr_applied) and not result_obj.get("uncertainty"):
                errors.append("Unsuccessful OCR attempt requires explicit result.uncertainty")

    return {
        "passed": len(errors) == 0,
        "structure_checked": struct_obj is not None,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def run_self_test() -> int:
    # 1. Full check WITH --structure
    case_ok = {"case_id": "test-01", "output_contract": {"required_fields": ["case_id", "status", "sections", "sources", "uncertainty"]}}
    res_ok = {"case_id": "test-01", "status": "completed", "sections": [{"level": 2, "title": "Intro"}], "sources": [{"file": "a.pdf"}], "uncertainty": []}
    struct_ok = {"sections": [{"level": 2, "title": "Intro"}], "blocks": [{"block_id": "p1_b1", "page": 1, "bbox": [0, 0, 100, 20], "reading_order": 1, "text": "Hello"}], "low_coverage_pages": []}
    r1 = audit_result(case_ok, res_ok, struct_ok)
    assert r1["passed"] and r1["structure_checked"] is True, f"Expected pass with structure, got {r1}"

    # 2. Result-only check WITHOUT --structure (custom case output_contract without status)
    case_custom = {
        "case_id": "test-custom-02",
        "output_contract": {
            "type": "object",
            "required": ["case_id", "title", "tables"],
            "properties": {"title": {"type": "string"}, "tables": {"type": "array"}},
        },
    }
    res_custom = {"case_id": "test-custom-02", "title": "Catalytic Kinetics", "tables": [{"table_id": "t1"}]}
    r_custom = audit_result(case_custom, res_custom, struct_obj=None)
    assert r_custom["passed"] and r_custom["structure_checked"] is False, f"Expected pass without --structure, got {r_custom}"

    # 3. Direct garble detection in result.json WITHOUT --structure
    res_garb = {"case_id": "test-custom-02", "title": "(cid:12)(cid:13) Broken Font", "tables": []}
    r_garb = audit_result(case_custom, res_garb, struct_obj=None)
    assert not r_garb["passed"] and any("garbled" in e for e in r_garb["errors"]), f"Expected garble error without structure, got {r_garb}"

    # 4. Failures WITH --structure (wrong case_id, missing fields, unanchored block, non-monotonic order, garble)
    res_bad = {"case_id": "wrong", "status": "completed", "uncertainty": []}
    struct_bad = {"blocks": [{"block_id": "p1_b1", "page": 1, "bbox": [0, 0, 10, 10], "reading_order": 2, "text": "(cid:12)(cid:13)"}, {"block_id": "p1_b2", "page": 1, "reading_order": 1, "text": "x"}]}
    r2 = audit_result(case_ok, res_bad, struct_bad)
    assert not r2["passed"] and r2["error_count"] >= 4, f"Expected >=4 failures, got {r2}"

    # 5. Red candidate must account for every real page, including a no-text scan.
    red_ok = {"schema_version": "reading-pdf-parser/v5-red", "page_count": 1, "page_coverage": [{"page": 1, "coverage_ratio": None, "final_coverage_ratio": None}], "quality_anomalies": {"formula": [], "font": [], "geometry": []}, "quality_summary": {"ocr_pages_attempted": [], "ocr_pages_applied": []}, "blocks": [], "table_groups": []}
    red_result = {"case_id": "test-custom-02", "status": "partial", "title": "scan", "tables": [], "uncertainty": ["OCR unavailable"]}
    red_missing = dict(red_ok)
    red_missing["page_coverage"] = []
    assert audit_result(case_custom, red_result, red_ok)["passed"]
    red_bad = audit_result(case_custom, red_result, red_missing)
    assert not red_bad["passed"] and any("every page" in x for x in red_bad["errors"])

    print("validate_output.py red-candidate self-test PASSED (contract + every-page coverage + OCR/anomaly/table checks)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate Reading-01 result.json against case.json (optional document_structure.json IR).")
    ap.add_argument("--case", help="Path to /input/case.json")
    ap.add_argument("--result", help="Path to /app/output/result.json")
    ap.add_argument("--structure", default=None, help="Optional path to document_structure.json (omit if case does not require IR)")
    ap.add_argument("--report", help="Optional output path for JSON audit report")
    ap.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.case or not args.result:
        ap.error("--case and --result are required unless --self-test is set")

    case_obj = json.loads(Path(args.case).read_text(encoding="utf-8-sig"))
    result_obj = json.loads(Path(args.result).read_text(encoding="utf-8-sig"))
    struct_obj = json.loads(Path(args.structure).read_text(encoding="utf-8-sig")) if args.structure and Path(args.structure).exists() else None

    report = audit_result(case_obj, result_obj, struct_obj)
    out = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(out, encoding="utf-8")
    print(out)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
