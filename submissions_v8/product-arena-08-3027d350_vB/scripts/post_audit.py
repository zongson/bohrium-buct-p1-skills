#!/usr/bin/env python3
"""Advisory structural & anchor auditor for PDF reconstruction results."""
from __future__ import annotations

import argparse
import json
import re
import tempfile
from pathlib import Path

ANC_RE = re.compile(r"\[p\.(\d+)\b")
PG_RE = re.compile(r'"page(?:_num|_number)?"\s*:\s*(-?\d+)')


def audit_result(result_path: Path, index_path: Path | None) -> tuple[dict, int]:
    try:
        res = json.loads(result_path.read_text("utf-8-sig"))
    except Exception as exc:
        return {"ok": False, "fatal": f"Invalid JSON: {exc}"}, 1
    if not isinstance(res, dict) or not res:
        return {"ok": False, "fatal": "result.json must be a non-empty JSON object"}, 1

    adv: list[str] = []
    for k in ("case_id", "status", "uncertainty"):
        if k not in res:
            adv.append(f"ADVISORY: missing recommended top-level key '{k}'")

    blob = json.dumps(res, ensure_ascii=False)
    checks: dict[str, object] = {}

    if index_path and index_path.is_file():
        try:
            idx = json.loads(index_path.read_text("utf-8"))
            max_p = int(idx.get("page_count") or 0)
            cited = {int(m) for m in ANC_RE.findall(blob)} | {int(m) for m in PG_RE.findall(blob)}
            for arr in re.findall(r'"pages"\s*:\s*\[([^\]]*)\]', blob):
                cited.update(int(x) for x in re.findall(r"-?\d+", arr))
            bad = sorted(p for p in cited if max_p > 0 and (p < 1 or p > max_p))
            checks["cited_pages"] = sorted(cited)
            if bad:
                adv.append(f"ADVISORY: out-of-range page refs {bad} (valid 1..{max_p})")
            elif max_p > 0 and not cited:
                adv.append("ADVISORY: no page anchors [p.N ...] found in result.json")

            dg = idx.get("diagnostics") or {}
            checks["source_tables"] = dg.get("merged_table_count", 0)
            checks["source_equations"] = dg.get("equation_count", 0)
            if dg.get("merged_table_count", 0) > 0 and not re.search(r"table|t\.\d+|MT\.\d+|表", blob, re.I):
                adv.append("ADVISORY: source contains tables; confirm table coverage")
            if dg.get("equation_count", 0) > 0 and not re.search(r"eq\.?\d+|equation|公式|\(\d+\)", blob, re.I):
                adv.append("ADVISORY: source contains numbered equations; confirm equation coverage")
            if (dg.get("scan_suspected_pages") or dg.get("garbled_font_pages")) and not re.search(r"partial|unverifiable|scan|garbled|ocr", blob, re.I):
                adv.append("ADVISORY: disclose scan_suspected/garbled_font pages in status/uncertainty")
        except Exception as exc:
            adv.append(f"ADVISORY: index cross-check skipped ({exc})")

    return {"ok": True, "status": "ADVISORY" if adv else "PASS", "checks": checks, "advisories": adv}, 0


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "idx.json").write_text(json.dumps({"page_count": 3, "diagnostics": {"merged_table_count": 1, "equation_count": 1}}), "utf-8")
        (t / "ok.json").write_text(json.dumps({"case_id": "c1", "status": "completed", "uncertainty": [], "text": "[p.1 b.1] Table 1 eq.1"}), "utf-8")
        (t / "bad.json").write_text("{}", "utf-8")
        r1, c1 = audit_result(t / "ok.json", t / "idx.json")
        r2, c2 = audit_result(t / "bad.json", t / "idx.json")
        assert c1 == 0 and r1["status"] == "PASS" and c2 == 1
        print("post_audit.py SELF_TEST_OK")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Advisory structural auditor.")
    ap.add_argument("--result", default="")
    ap.add_argument("--index", default="")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return run_self_test()
    if not a.result:
        ap.error("--result is required unless --self-test is passed")
    rep, code = audit_result(Path(a.result), Path(a.index) if a.index else None)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
