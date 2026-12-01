#!/usr/bin/env python3
"""Layout-aware PDF extractor and advisory auditor (stdlib core)."""
import argparse, json, re, shutil, subprocess, sys, tempfile
from collections import Counter
from pathlib import Path

HF_NUM = re.compile(r"^(?:page\s*)?\d+(?:\s*/\s*\d+)?$|^[ivxlcdm]+$", re.I)
CID_RE, ANC_RE = re.compile(r"\(cid:\d+\)"), re.compile(r"\[p\.(\d+)\b")
PG_RE = re.compile(r'"page(?:_num|_number)?"\s*:\s*(-?\d+)')
r4 = lambda b: [round(v, 1) for v in b[:4]]
enc_e = lambda e: "encrypt" in str(e).lower() or "password" in str(e).lower()
nhf = lambda s: re.sub(r"\d+", "#", re.sub(r"\s+", " ", s.strip())).lower()
tblks = lambda t: [{"bbox": None, "text": p.strip()} for p in re.split(r"\n\s*\n", t) if p.strip()]
jout = lambda o, **k: print(json.dumps(o, ensure_ascii=False), **k)
doc_d = lambda p, bk, st, pgs=None, err="": {"source_pdf": str(p), "backend": bk, "status": st, "page_count": len(pgs or []), "pages": pgs or [], **({"error": err} if err else {})}


def resolve_pdfs(p):
  if p.is_dir(): return sorted(p.rglob("*.pdf"))
  if p.is_file() and p.suffix.lower() == ".pdf": return [p]
  if p.is_file() and p.suffix.lower() == ".json":
    h = [q for m in re.findall(r'[^"\s]+\.pdf', p.read_text("utf-8", "ignore"), re.I) if (q := (Path(m) if Path(m).is_absolute() else p.parent / m)).is_file()]
    return list(dict.fromkeys(h)) or sorted(p.parent.rglob("*.pdf"))
  return []


def tag_hf(pgs):
  cnt, mul = Counter(), len(pgs) > 1
  for pg in pgs:
    h = pg["height"]
    if h: cnt.update({nhf(b["text"]) for b in pg["blocks"] if b["bbox"] and len(b["text"]) < 141 and (b["bbox"][3] <= .11 * h or b["bbox"][1] >= .89 * h)})
  for pg in pgs:
    h = pg["height"]
    if not h: continue
    body, hf = [], []
    for b in pg["blocks"]:
      bb, t = b["bbox"], b["text"].strip()
      if not bb: body.append(b); continue
      top, bot = bb[3] <= .11 * h, bb[1] >= .89 * h
      num = (bb[3] <= .09 * h or bb[1] >= .91 * h) and HF_NUM.match(t)
      (hf.append({**b, "role": "header" if top else "footer"}) if (mul and (top or bot) and len(t) < 141 and cnt[nhf(t)] > 1) or num else body.append(b))
    pg["blocks"], pg["headers_footers"] = body, hf


def sort_order(blks, w):
  if not blks or not w or any(not b["bbox"] for b in blks):
    return blks, ("text_only" if blks and not blks[0]["bbox"] else "single_column")
  sp, lf, rt = [], [], []
  for b in blks:
    x0, _, x1, _ = b["bbox"]
    (sp if x1 - x0 >= .58 * w or (x0 < .44 * w and x1 > .56 * w) else (lf if x0 + x1 < w else rt)).append(b)
  key = lambda b: (round(b["bbox"][1], 1), round(b["bbox"][0], 1))
  if not (len(lf) > 1 and len(rt) > 1 and any(min(l["bbox"][3], r["bbox"][3]) > max(l["bbox"][1], r["bbox"][1]) for l in lf for r in rt)):
    return [{**b, "column": "full"} for b in sorted(blks, key=key)], "single_column"
  sp.sort(key=key)
  nar, used, out = [(b, "left") for b in lf] + [(b, "right") for b in rt], set(), []
  for lim, sb in [(s["bbox"][1], s) for s in sp] + [(1e18, None)]:
    for sd in ("left", "right"):
      g = []
      for i, (b, s) in enumerate(nar):
        if s == sd and i not in used and b["bbox"][1] + b["bbox"][3] < 2 * lim:
          used.add(i); b["column"] = sd; g.append(b)
      out.extend(sorted(g, key=key))
    if sb: sb["column"] = "span"; out.append(sb)
  return out, "two_column"


def mk_tbs(raw):
  out = []
  for i, t in enumerate(raw or []):
    rows = [r for r in ([re.sub(r"\s+", " ", ("" if c is None else str(c)).strip()) for c in row] for row in (t.extract() or [])) if any(r)]
    if rows: out.append({"table_id": f"t.{i+1}", "bbox": r4(t.bbox), "rows": rows})
  return out


def mk_pg(n, w, h, blks, tbs, pdf, pdir, rall, fpg=None):
  txt = "\n".join(b["text"] for b in blks)
  comp = re.sub(r"\s+", "", txt)
  c, flg, png = len(comp), [], None
  if c < 40: flg.append("scan_suspected")
  if len(CID_RE.findall(txt)) > 2 or (c and sum(x == "\ufffd" or 0xE000 <= ord(x) <= 0xF8FF for x in comp) / c > .05): flg.append("garbled_font")
  if rall or flg:
    pdir.mkdir(parents=True, exist_ok=True)
    out = pdir / f"page_{n:03d}.png"
    if fpg: fpg.get_pixmap(dpi=150).save(str(out)); png = str(out)
    elif shutil.which("pdftoppm") and subprocess.run(["pdftoppm", "-png", "-r", "150", "-f", str(n), "-l", str(n), "-singlefile", str(pdf), str(out.with_suffix(""))], capture_output=True).returncode == 0 and out.is_file(): png = str(out)
  return {"page": n, "width": round(w, 1), "height": round(h, 1), "status": "partial" if flg else "ok", "flags": flg, "png_path": png, "blocks": blks, "headers_footers": [], "tables": tbs}


def _raw(pdf, pdir, rall):
  # Cascade: pymupdf/fitz -> pdfplumber -> pypdf/PyPDF2 -> pdftotext
  try:
    try: import pymupdf as fitz
    except ImportError: import fitz
    doc = fitz.open(str(pdf))
    if doc.is_encrypted and not doc.authenticate(""): return doc_d(pdf, "pymupdf", "encrypted")
    pgs = []
    for i, pg in enumerate(doc):
      blks = [{"bbox": r4(b), "text": b[4].strip()} for b in pg.get_text("blocks") if len(b) > 6 and b[6] == 0 and b[4].strip()]
      try: tbs = mk_tbs(pg.find_tables().tables)
      except Exception: tbs = []
      pgs.append(mk_pg(i + 1, pg.rect.width, pg.rect.height, blks, tbs, pdf, pdir, rall, pg))
    return doc_d(pdf, "pymupdf", "ok", pgs)
  except ImportError: pass
  except Exception as e:
    if enc_e(e): return doc_d(pdf, "pymupdf", "encrypted")
  try:
    import pdfplumber
    with pdfplumber.open(str(pdf)) as doc:
      pgs = [mk_pg(i + 1, pg.width, pg.height, [{"bbox": r4([l["x0"], l["top"], l["x1"], l["bottom"]]), "text": l["text"].strip()} for l in (pg.extract_text_lines() if hasattr(pg, "extract_text_lines") else []) if l.get("text", "").strip()] or tblks(pg.extract_text() or ""), mk_tbs(pg.find_tables()), pdf, pdir, rall) for i, pg in enumerate(doc.pages)]
    return doc_d(pdf, "pdfplumber", "ok", pgs)
  except ImportError: pass
  except Exception as e:
    if enc_e(e): return doc_d(pdf, "pdfplumber", "encrypted")
  raw, bk = [], ""
  for m in ("pypdf", "PyPDF2"):
    try:
      rd = __import__(m).PdfReader(str(pdf))
      if getattr(rd, "is_encrypted", False): return doc_d(pdf, m, "encrypted")
      raw, bk = [(p.extract_text() or "") for p in rd.pages], m; break
    except ImportError: continue
    except Exception as e: return doc_d(pdf, m, "unreadable", err=str(e))
  if not bk and shutil.which("pdftotext"):
    r = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True)
    if r.returncode == 0: bk, raw = "pdftotext", [p for p in r.stdout.split("\f") if p.strip()]
  return doc_d(pdf, bk, "ok", [mk_pg(i + 1, 0, 0, tblks(t), [], pdf, pdir, rall) for i, t in enumerate(raw)]) if bk else doc_d(pdf, "none", "unreadable", err="No backend")


def tmd(rows):
  nc = max(len(r) for r in rows)
  nm = [[c.replace("|", "\\|") for c in r + [""] * (nc - len(r))] for r in rows]
  return "\n".join(["| " + " | ".join(nm[0]) + " |", "| " + " | ".join(["---"] * nc) + " |"] + ["| " + " | ".join(r) + " |" for r in nm[1:]])


def extract_pdf(pdf, out_dir, rall=False):
  out_dir.mkdir(parents=True, exist_ok=True)
  d = _raw(pdf, out_dir / "pages_png", rall)
  pgs, two, sc, gb, nt, nh = d["pages"], [], [], [], 0, 0
  tag_hf(pgs)
  for i, pg in enumerate(pgs):
    ob, pg["layout"] = sort_order(pg["blocks"], pg["width"])
    n = pg["page"]
    for bi, b in enumerate(ob, 1): b["block_id"], b["anchor"] = f"b.{bi}", f"[p.{n} b.{bi}]"
    pg["blocks"] = ob
    if i and pgs[i - 1]["tables"] and pg["tables"]:
      tp, tc, ph, ch = pgs[i - 1]["tables"][-1], pg["tables"][0], pgs[i - 1]["height"], pg["height"]
      if len(tp["rows"][0]) == len(tc["rows"][0]) and (not (ph and ch and tp["bbox"] and tc["bbox"]) or (tp["bbox"][3] >= .65 * ph and tc["bbox"][1] <= .35 * ch)):
        tc["likely_continuation"] = True
    if pg["layout"] == "two_column": two.append(n)
    if "scan_suspected" in pg["flags"]: sc.append(n)
    if "garbled_font" in pg["flags"]: gb.append(n)
    nt += len(pg["tables"]); nh += len(pg["headers_footers"])
  if d["status"] == "ok" and (sc or gb): d["status"] = "partial"
  d["diagnostics"] = {"two_column_pages": two, "scan_suspected_pages": sc, "garbled_font_pages": gb, "table_count": nt, "header_footer_count": nh}
  (out_dir / "pages.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), "utf-8")
  md = [f"# {pdf.name}", f"- backend: `{d['backend']}` | pages: {d['page_count']} | status: `{d['status']}`"]
  for pg in pgs:
    n = pg["page"]
    md.append(f"\n## Page {n} (`{pg['layout']}` | `{pg['status']}`)")
    if pg["flags"]: md.append(f"> [DIAGNOSTIC] flags={pg['flags']} png={pg['png_path'] or 'none'}")
    md += [f"<!-- [{h['role'].upper()} p.{n}] {h['text']} -->" for h in pg["headers_footers"]]
    md += [f"\n{b['anchor']} {b['text']}" for b in pg["blocks"]]
    md += [f"\n[p.{n} {t['table_id']}]{' (cont)' if t.get('likely_continuation') else ''}\n" + tmd(t["rows"]) for t in pg["tables"]]
  (out_dir / "reading_order.md").write_text("\n".join(md) + "\n", "utf-8")
  return d


def cmd_audit(rp, pp):
  try: res = json.loads(rp.read_text("utf-8"))
  except Exception as e: jout({"ok": False, "fatal": str(e)}); return 1
  if not isinstance(res, dict) or not res: jout({"ok": False, "fatal": "Empty JSON"}); return 1
  adv = [f"ADVISORY: missing '{k}'" for k in ("case_id", "status", "uncertainty") if k not in res]
  blob = json.dumps(res, ensure_ascii=False)
  if pp and pp.is_file():
    try:
      prs = json.loads(pp.read_text("utf-8"))
      mp = int(prs.get("page_count") or 0)
      ct = {int(m) for m in ANC_RE.findall(blob)} | {int(m) for m in PG_RE.findall(blob)}
      for a in re.findall(r'"pages"\s*:\s*\[([^\]]*)\]', blob): ct.update(int(x) for x in re.findall(r"-?\d+", a))
      bad = sorted(p for p in ct if mp > 0 and (p < 1 or p > mp))
      if bad: adv.append(f"ADVISORY: out-of-range pages {bad} (1..{mp})")
      elif mp and not ct: adv.append("ADVISORY: no page refs")
      dg = prs.get("diagnostics") or {}
      if (dg.get("scan_suspected_pages") or dg.get("garbled_font_pages")) and not re.search(r"partial|unverifiable|scan|garbled", blob, re.I):
        adv.append("ADVISORY: note scan/garbled pages")
    except Exception as e: adv.append(f"ADVISORY: parsed skip ({e})")
  jout({"ok": True, "advisories": adv}); return 0


def cmd_self_test():
  pts = [(50,40,550,80,"T"),(320,120,550,200,"R1"),(50,120,280,200,"L1"),(50,220,280,300,"L2"),(320,220,550,300,"R2"),(50,330,550,390,"M"),(320,420,550,480,"R3"),(50,420,280,480,"L3")]
  ob, ly = sort_order([{"bbox": list(x[:4]), "text": x[4]} for x in pts], 600)
  assert ly == "two_column" and [b["text"] for b in ob] == ["T", "L1", "L2", "R1", "R2", "M", "L3", "R3"]
  p2 = [{"page": i, "height": 800, "blocks": [{"bbox": [50,10,550,30], "text": f"H {i}"}, {"bbox": [50,200,500,250], "text": f"B{i}"}]} for i in (1, 2)]
  tag_hf(p2); assert len(p2[0]["headers_footers"]) == 1
  with tempfile.TemporaryDirectory() as td:
    t, pdf = Path(td), Path(td) / "s.pdf"
    try:
      import pymupdf
      d = pymupdf.open(); d.new_page().insert_text((72, 72), "Synthetic PDF Sample " * 3); d.save(str(pdf))
    except ImportError:
      pdf.write_bytes(b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")
    out = extract_pdf(pdf, t / "o")
    assert (t / "o/pages.json").is_file() and (t / "o/reading_order.md").is_file()
    (t / "ok.json").write_text('{"case_id":"t","status":"ok","uncertainty":[],"n":"[p.1 b.1]"}', "utf-8")
    (t / "bad.json").write_text("{}", "utf-8")
    assert cmd_audit(t / "ok.json", t / "o/pages.json") == 0 and cmd_audit(t / "bad.json", t / "o/pages.json") == 1
    print(f"SELF_TEST_OK backend={out['backend']} pages={out['page_count']}")
  return 0


def main():
  ap = argparse.ArgumentParser(description="PDF helper.")
  ap.add_argument("--self-test", action="store_true")
  sub = ap.add_subparsers(dest="cmd")
  pe = sub.add_parser("extract"); pe.add_argument("--input", required=True); pe.add_argument("--out-dir", default="/app/work/pdf_parsed"); pe.add_argument("--render-pages", action="store_true")
  pa = sub.add_parser("audit"); pa.add_argument("--result", required=True); pa.add_argument("--parsed", default="")
  a = ap.parse_args()
  if a.self_test: return cmd_self_test()
  if a.cmd == "extract":
    pdfs = resolve_pdfs(Path(a.input))
    if not pdfs: jout({"ok": False, "error": f"No PDF: {a.input}"}, file=sys.stderr); return 1
    r, sums = Path(a.out_dir), []
    for i, p in enumerate(pdfs):
      sd = r if len(pdfs) == 1 else r / f"{i+1}_{p.stem}"
      d = extract_pdf(p, sd, a.render_pages)
      sums.append({"pdf": p.name, "backend": d["backend"], "status": d["status"], "pages": d["page_count"], "diagnostics": d["diagnostics"], "out_dir": str(sd)})
    jout({"ok": True, "files": sums}); return 0
  if a.cmd == "audit": return cmd_audit(Path(a.result), Path(a.parsed) if a.parsed else None)
  ap.print_help(); return 0


if __name__ == "__main__":
  raise SystemExit(main())
