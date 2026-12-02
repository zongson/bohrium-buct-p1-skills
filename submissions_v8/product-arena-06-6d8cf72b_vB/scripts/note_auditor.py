#!/usr/bin/env python3
"""Advisory evidence, anchor, and completeness auditor for deep structured literature notes."""
from __future__ import annotations

import argparse
import json
import re
import tempfile
from pathlib import Path

SEC_CITE_RE = re.compile(r"\b(S\d{2})\b")
PG_CITE_RE = re.compile(r"\bp\.(\d+)\b")
ANC_RE = re.compile(r"\[S\d{2}[^\]]*\]|\b(?:p\.?\s*\d+|¶\s*\d+|para\.?\s*\d+|S\d{2}|Fig(?:ure)?\.?\s*\d+|Table\s*\d+|Eq\.?\s*\d+)\b|第\s*\d+\s*[章节页段]|[图表式]\s*\d+", re.I)
ELEMS = {
    "question": re.compile(r"question|objective|problem|research_question|研究问题|目的", re.I),
    "data": re.compile(r"data|material|sample|dataset|数据|材料|样本", re.I),
    "method_condition": re.compile(r"method|condition|baseline|assumption|precondition|方法|条件|前提|基线", re.I),
    "findings": re.compile(r"finding|result|metric|quantitative|发现|结果|指标", re.I),
    "limitations": re.compile(r"conclusion|limitation|caveat|boundary|结论|局限|不足|边界", re.I),
}
VERIF_RE = re.compile(r"machine[_\s-]?verif|human[_\s-]?review|人工|机审|核验", re.I)
UNC_RE = re.compile(r"not[_\s-]?reported|uncertain|unknown|missing|未报告|无法判断|不确定", re.I)


def audit_notes(result_path: Path, index_path: Path | None) -> tuple[dict, int]:
    if not result_path.is_file():
        return {"status": "FAIL", "reason": "result_missing"}, 1
    try:
        obj = json.loads(result_path.read_text("utf-8-sig"))
    except Exception as exc:
        return {"status": "FAIL", "reason": f"bad_json:{exc}"}, 1
    blob = json.dumps(obj, ensure_ascii=False)
    if not isinstance(obj, dict) or len(re.sub(r'[\s{}\[\]",:]', "", blob)) < 10:
        return {"status": "FAIL", "reason": "empty_or_non_object"}, 1

    adv: list[str] = []
    checks: dict[str, object] = {}
    bl = blob.lower()
    bns = re.sub(r"\s+", "", bl)

    if index_path and index_path.is_file():
        try:
            idx = json.loads(index_path.read_text("utf-8"))
            secs = [s for s in idx.get("sections", []) if not re.match(r"^(?:references|bibliography|参考文献)\b", s.get("title", ""), re.I)]
            valid_sids = {s["sec_id"] for s in idx.get("sections", [])}
            cited_sids = set(SEC_CITE_RE.findall(blob))
            bad_sids = sorted(cited_sids - valid_sids)
            if bad_sids:
                adv.append(f"ADVISORY: Unknown section IDs cited: {bad_sids}")

            covered = [s for s in secs if s["sec_id"].lower() in bl or any(w in bl for w in re.findall(r"[a-z\u4e00-\u9fff]{3,}", s["title"].lower())[:3])]
            checks["section_coverage"] = f"{len(covered)}/{len(secs)}"
            if secs and len(covered) / len(secs) < 0.65:
                adv.append("ADVISORY: Section coverage below 65%; check omitted sections.")

            pc = int(idx.get("page_count") or 0)
            if pc > 0:
                bad_p = sorted({int(m) for m in PG_CITE_RE.findall(blob) if int(m) < 1 or int(m) > pc})
                if bad_p:
                    adv.append(f"ADVISORY: Out-of-range page refs {bad_p} (valid 1..{pc}).")

            all_nums = list(dict.fromkeys(n for s in secs for n in s.get("key_numbers", [])))[:30]
            hit_nums = [n for n in all_nums if re.sub(r"\s+", "", n.lower()) in bns]
            checks["quantitative_recall"] = f"{len(hit_nums)}/{len(all_nums)}"
            if all_nums and not hit_nums:
                adv.append("ADVISORY: No quantitative numbers from paper_index.json matched.")

            glos = idx.get("glossary_candidates") or []
            if glos:
                unexpanded = [g["abbr"] for g in glos if re.search(rf"\b{re.escape(g['abbr'])}\b", blob) and g["full_term"].lower() not in bl]
                if unexpanded:
                    adv.append(f"ADVISORY: Consider expanding first-mention abbreviations: {unexpanded[:5]}")
        except Exception as exc:
            adv.append(f"ADVISORY: index cross-check skipped ({exc})")

    checks["anchor_hits"] = len(ANC_RE.findall(blob))
    if checks["anchor_hits"] < 4:
        adv.append("ADVISORY: Few source anchors; attach [Sxx p.N ¶M] to key claims.")

    miss = [k for k, rx in ELEMS.items() if not rx.search(blob)]
    checks["core_elements"] = f"{len(ELEMS)-len(miss)}/{len(ELEMS)}"
    if miss:
        adv.append(f"ADVISORY: Missing core paper-card dimensions: {','.join(miss)}")

    checks["verification_boundary"] = bool(VERIF_RE.search(blob))
    if not checks["verification_boundary"]:
        adv.append("ADVISORY: Distinguish machine_verifiable vs human_review_required fields.")

    checks["uncertainty_disclosed"] = bool(UNC_RE.search(blob))
    if not checks["uncertainty_disclosed"]:
        adv.append("ADVISORY: Explicitly disclose not_reported/uncertain items or conflicts.")

    return {"status": "ADVISORY" if adv else "PASS", "checks": checks, "advisories": adv}, 0


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "idx.json").write_text(json.dumps({"page_count": 4, "sections": [{"sec_id": "S01", "title": "Intro", "key_numbers": ["92.4%"]}], "glossary_candidates": [{"abbr": "GNN", "full_term": "Graph Neural Network"}]}), "utf-8")
        (t / "ok.json").write_text(json.dumps({"case_id": "c1", "question": "q", "data": "d", "method": "Graph Neural Network (GNN) baseline", "findings": "92.4% [S01 p.1 ¶1] [S01 p.2 ¶2] [S01 p.3 ¶3] [S01 p.4 ¶4]", "limitations": "not_reported", "verification": "machine_verifiable vs human_review_required"}), "utf-8")
        (t / "bad.json").write_text("{}", "utf-8")
        r1, c1 = audit_notes(t / "ok.json", t / "idx.json")
        r2, c2 = audit_notes(t / "bad.json", t / "idx.json")
        assert c1 == 0 and r1["status"] == "PASS" and c2 == 1
        print("note_auditor.py SELF_TEST_OK")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Advisory auditor for deep structured literature notes.")
    ap.add_argument("--result", default="")
    ap.add_argument("--index", default="")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return run_self_test()
    if not a.result:
        ap.error("--result is required unless --self-test is passed")
    rep, code = audit_notes(Path(a.result), Path(a.index) if a.index else None)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
