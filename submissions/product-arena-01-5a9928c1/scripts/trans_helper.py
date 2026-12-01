#!/usr/bin/env python3
"""Zero-dependency segmentation and QA helper for literature translation."""
import argparse, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

NUM_RE = re.compile(r"(?<![A-Za-z0-9_])\d+(?:[.,]\d+)?%?(?![A-Za-z0-9_])")
CITE_RE = re.compile(r"\[\d+(?:[-–,]\s*\d+)*\]|\([A-Z][A-Za-z-]+(?:\s+et\s+al\.)?,\s*\d{4}[a-z]?\)")
REF_RE = re.compile(r"\b(?:Fig(?:ure)?\.?|Table|Eq\.?|Sec\.?)\s*\(?(\d+[A-Za-z0-9.\-]*)\)?")
FORM_RE = re.compile(r"\$[^$\n]{1,100}\$|\\\([^)\n]{1,100}\\\)")
HEAD_RE = re.compile(r"^(?:#+\s+|(?:Abstract|Introduction|Methods?|Results?|Discussion|Conclusions?)\b|(?:Fig(?:ure)?\.?|Table)\s*\d+)", re.I)
EXTS = {".pdf", ".md", ".txt", ".xml", ".html", ".htm", ".tex", ".json"}
SEG_K = ("segments", "paragraphs", "translations", "bilingual_segments", "aligned_segments", "items")
GLOSS_K = ("glossary", "terms", "terminology", "term_table")
TGT_K = ("target_text", "translation", "translated_text", "target", "zh")
SRC_K = ("source_text", "source", "original", "en", "text")
ID_K = ("seg_id", "segment_id", "id", "paragraph_id", "index")

_get = lambda d, ks: next((str(d[k]).strip() for k in ks if d.get(k) not in (None, "")), "")
_jdump = lambda o: json.dumps(o, ensure_ascii=False, indent=2)
_jload = lambda p: json.loads(p.read_text(encoding="utf-8"))
_wtxt = lambda p, s: p.write_text(s, encoding="utf-8")

def read_text(p):
  raw = p.read_bytes()
  for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
    try: t = raw.decode(enc); break
    except UnicodeDecodeError: t = raw.decode("utf-8", errors="replace")
  if p.suffix.lower() in {".xml", ".html", ".htm"}:
    t = re.sub(r"<[^>]+>", " ", re.sub(r"(?i)</(?:p|div|sec|title|caption|tr|li|h[1-6])>|<br\s*/?>", "\n\n", t))
  return t

def extract_pdf(p):
  for mod in ("fitz", "pdfplumber", "pypdf", "PyPDF2"):
    try:
      m = __import__(mod)
      if mod == "fitz":
        with m.open(str(p)) as d: pgs = [(i + 1, g.get_text("text") or "") for i, g in enumerate(d)]
      elif mod == "pdfplumber":
        with m.open(str(p)) as d: pgs = [(i + 1, g.extract_text() or "") for i, g in enumerate(d.pages)]
      else: pgs = [(i + 1, g.extract_text() or "") for i, g in enumerate(m.PdfReader(str(p)).pages)]
      return (pgs, None) if any(x.strip() for _, x in pgs) else ([], f"{p.name}: no text ({mod})")
    except Exception: pass
  if shutil.which("pdftotext"):
    r = subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip(): return [(i + 1, g) for i, g in enumerate(r.stdout.split("\f")) if g.strip()], None
  return [], f"{p.name}: PDF unavailable"

def extract_json(p):
  d, blks, lnk = json.loads(read_text(p)), [], []
  def walk(o, pfx, dep=0):
    if dep > 5 or not isinstance(o, dict): return
    for k, v in o.items():
      if k in {"materials", "files", "input_files", "documents", "source_file"}:
        for it in (v if isinstance(v, list) else [v]):
          ps = it.get("path") or it.get("file") if isinstance(it, dict) else it
          if isinstance(ps, str) and (c := Path(ps) if Path(ps).is_absolute() else p.parent / ps).is_file(): lnk.append(c)
          elif isinstance(it, dict): walk(it, f"{pfx}.{k}", dep + 1)
      elif k in {"source_text", "document", "article", "paper", "content", "text"} and isinstance(v, str) and v.strip(): blks.append((f"{pfx}#{k}", v))
      elif k in {"paragraphs", "sections", "segments", "blocks"} and isinstance(v, list):
        blks.extend((f"{pfx}#{k}[{i}]", t) for i, e in enumerate(v, 1) if (t := e if isinstance(e, str) else (_get(e, SRC_K) if isinstance(e, dict) else "")).strip())
      elif isinstance(v, dict) and k not in {"output_contract", "schema", "rubric", "metadata"}: walk(v, f"{pfx}.{k}", dep + 1)
  walk(d, p.name)
  return blks, lnk

def split_paras(txt):
  out = []
  for blk in re.split(r"\n\s*\n+", re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", txt.replace("\r\n", "\n"))):
    buf = []
    for ln in (x.strip() for x in blk.splitlines() if x.strip()):
      if HEAD_RE.match(ln) and buf: out.append(" ".join(buf)); buf = [ln]
      elif HEAD_RE.match(ln) and len(ln) < 120 and not ln.endswith("."): out.append(ln)
      else: buf.append(ln)
    if buf: out.append(" ".join(buf))
  return [re.sub(r"\s+", " ", x).strip() for x in out if x.strip()]

def cmd_segment(inp, out):
  warns, files, blks = [], ([inp] if inp.is_file() else []), []
  if inp.is_dir():
    files = sorted(p for p in inp.rglob("*") if p.is_file() and p.suffix.lower() in EXTS
                   and p.name.lower() not in {"case.json", "task.md"} and not any(x.startswith(".") for x in p.parts))
    if (inp / "case.json").is_file():
      try:
        b, lnk = extract_json(inp / "case.json"); files += [p for p in lnk if p not in files]
        if not files: blks += b
      except Exception as e: warns.append(f"case.json: {e}")
    if not files and not blks and (inp / "task.md").is_file(): files = [inp / "task.md"]
  elif not inp.is_file(): warns.append(f"Not found: {inp}")
  for fp in files:
    rel = fp.name if inp.is_file() else str(fp.relative_to(inp)).replace("\\", "/")
    if fp.suffix.lower() == ".pdf":
      pgs, w = extract_pdf(fp); warns += [w] if w else []; blks += [(f"{rel}#p{pn}", pt) for pn, pt in pgs]
    elif fp.suffix.lower() == ".json": blks += extract_json(fp)[0]
    else: blks.append((rel, read_text(fp)))
  u = lambda xs: list(dict.fromkeys(xs))
  segs = [{"seg_id": f"S{n:03d}", "source_locator": f"{loc}-para{i}", "text": p,
           "anchors": {"numbers": u(NUM_RE.findall(p)), "citations": u(CITE_RE.findall(p)),
                       "refs": u([m.group(0) for m in REF_RE.finditer(p)]), "formulas": u(FORM_RE.findall(p))}}
          for n, (loc, i, p) in enumerate(((loc, i, p) for loc, b in blks for i, p in enumerate(split_paras(b), 1)), 1)]
  out.parent.mkdir(parents=True, exist_ok=True)
  _wtxt(out, _jdump({"input": str(inp), "total_segments": len(segs), "warnings": warns, "segments": segs}))
  print(_jdump({"status": "OK", "total_segments": len(segs), "warnings": warns})); return 0

def _find_segs(o):
  ok = lambda v: isinstance(v, list) and bool(v) and all(isinstance(x, dict) for x in v) and any(k in x for x in v for k in TGT_K)
  if ok(o): return o
  if isinstance(o, dict):
    for k in SEG_K:
      if ok(o.get(k)): return o[k]
    for k, v in o.items():
      if k not in GLOSS_K and (f := _find_segs(v)): return f
  return []

def _find_key(o, ks):
  if isinstance(o, dict):
    for k in ks:
      if o.get(k): return o[k]
    for v in o.values():
      if isinstance(v, dict) and (f := _find_key(v, ks)) is not None: return f
  return None

def cmd_audit(seg_p, res_p):
  try:
    segs, res = _jload(seg_p).get("segments", []), _jload(res_p)
    if not isinstance(res, (dict, list)): raise ValueError("Bad JSON")
  except Exception as e: print(_jdump({"status": "ERROR", "reason": str(e)})); return 1
  rmap, dups, emp, parts = {}, [], [], []
  for i, it in enumerate(_find_segs(res), 1):
    sid, tgt = _get(it, ID_K) or f"S{i:03d}", _get(it, TGT_K)
    if sid in rmap: dups.append(sid)
    rmap[sid] = tgt; (parts if tgt else emp).append(tgt or sid)
  if not parts and isinstance(res, dict) and isinstance(f := _find_key(res, ("full_translation",) + TGT_K), str) and f.strip(): parts.append(f.strip())
  full = "\n".join(parts)
  if not full.strip(): print(_jdump({"status": "ERROR", "reason": "Empty translation"})); return 1
  exp = [s["seg_id"] for s in segs if isinstance(s, dict) and "seg_id" in s]
  miss_id = [i for i in exp if i not in rmap] if rmap else []
  anc_i = []
  for s in segs:
    if not (tgt := rmap.get(s["seg_id"], "") if rmap else full): continue
    a = s.get("anchors", {})
    ms = [f"num:{n}" for n in a.get("numbers", []) if n not in tgt and n.rstrip("%") not in tgt]
    for c in a.get("citations", []):
      if (c.startswith("[") and c not in tgt) or (c.startswith("(") and (
          ((y := re.search(r"\d{4}", c)) and y.group(0) not in tgt) or ((u := re.match(r"\(([A-Z][A-Za-z-]+)", c)) and u.group(1) not in tgt))):
        ms.append(f"cite:{c}")
    ms += [f"ref:{r}" for r in a.get("refs", []) if (m := REF_RE.search(r)) and m.group(1) not in tgt]
    if ms: anc_i.append({"seg_id": s["seg_id"], "missing": ms[:10]})
  rg = _find_key(res, GLOSS_K)
  gl = ([(str(k).strip(), str(v).strip()) for k, v in rg.items() if k and v] if isinstance(rg, dict) else
        [(s, t) for it in (rg if isinstance(rg, list) else []) if isinstance(it, dict)
         and (s := _get(it, ("source_term", "source", "term", "en"))) and (t := _get(it, ("target_term", "target", "translation", "zh")))])
  gm = {}
  for st, tt in gl: gm.setdefault(st.lower(), set()).add(tt)
  gc = [{"term": k, "targets": sorted(v)} for k, v in gm.items() if len(v) > 1]
  gd = [{"term": st, "expected": tt, "missing_in": bad[:10]} for st, tt in gl
        if (pat := re.compile(rf"\b{re.escape(st)}\b", re.I) if re.search(r"[A-Za-z0-9]", st) else re.compile(re.escape(st)))
        and (bad := [s["seg_id"] for s in segs if pat.search(s.get("text", "")) and rmap.get(s["seg_id"]) and tt not in rmap[s["seg_id"]]])]
  adv = bool(miss_id or emp or dups or anc_i or gc or gd)
  print(_jdump({"status": "ADVISORY" if adv else "OK", "coverage": {"expected": len(exp), "matched": len(rmap), "missing": miss_id, "empty": emp, "dup": dups}, "anchor_issues": anc_i[:20], "glossary": {"entries": len(gl), "conflicts": gc, "drift": gd[:20]}})); return 0

def run_self_test():
  with tempfile.TemporaryDirectory() as td:
    t = Path(td); src, seg = t / "p.md", t / "s.json"
    _wtxt(src, "Ion fails at 120.5 °C (Smith, 2020).\n\nFig. 1 ion 98% [1] ($R^2=0.9$).\n")
    assert cmd_segment(src, seg) == 0 and _jload(seg)["total_segments"] == 2
    for fn, obj, rc in [("g.json", {"glossary": {"ion": "离子"}, "segments": [{"seg_id": "S001", "target_text": "120.5°C离子(Smith,2020)"}, {"seg_id": "S002", "target_text": "图1离子98%[1]($R^2=0.9$)"}]}, 0),
                        ("a.json", {"glossary": {"ion": "离子"}, "segments": [{"seg_id": "S001", "target_text": "颗粒失效"}]}, 0), ("e.json", {}, 1)]:
      _wtxt(t / fn, _jdump(obj)); assert cmd_audit(seg, t / fn) == rc
    _wtxt(t / "b.json", "{bad"); assert cmd_audit(seg, t / "b.json") == 1
  print("SELF_TEST_PASS"); return 0

def main():
  ap = argparse.ArgumentParser(description="Translation helper.")
  ap.add_argument("--self-test", action="store_true")
  sub = ap.add_subparsers(dest="cmd")
  for n, a1, a2 in (("segment", "--input", "--out"), ("audit", "--segments", "--result")):
    p = sub.add_parser(n); p.add_argument(a1, required=True, type=Path); p.add_argument(a2, required=True, type=Path)
  a = ap.parse_args()
  return run_self_test() if a.self_test else (cmd_segment(a.input, a.out) if a.cmd == "segment" else (cmd_audit(a.segments, a.result) if a.cmd == "audit" else (ap.print_help() or 0)))

if __name__ == "__main__": sys.exit(main())
