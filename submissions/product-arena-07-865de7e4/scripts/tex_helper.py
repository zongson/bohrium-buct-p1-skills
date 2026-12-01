#!/usr/bin/env python3
"""LaTeX inspector & multi-pass builder (stdlib only)."""
import argparse, importlib.util, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

SKIP = {".git", "__pycache__", "node_modules", ".venv", "venv"}
VERB = {"verbatim", "verbatim*", "lstlisting", "minted", "comment"}
CJK = re.compile(r"[\u4e00-\u9fff]|\\(?:usepackage|documentclass)(?:\[[^\]]*\])?\{[^}]*(?:xeCJK|ctex|fontspec)[^}]*\}")
ENV = re.compile(r"\\(begin|end)\{([^}]+)\}")
REF = re.compile(r"\\(?:eq|auto|c|C|page)?ref\*?\{([^}]+)\}")
CITE = re.compile(r"\\(?:[a-zA-Z]*cite[a-zA-Z]*|nocite)\*?(?:\[[^\]]*\])*\{([^}]+)\}")
BIB = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,|\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}")
FL = re.compile(r"^(.+?\.(?:tex|cls|sty|bbl|aux|def|fd)):(\d+):\s*(.+)$")
RERUN = re.compile(r"rerun|label\(s\) may have changed|table widths|undefined (?:references|citations)", re.I)
CMT = re.compile(r"(?<!\\)((?:\\\\)*)%.*")

rtxt = lambda p: p.read_text(encoding="utf-8", errors="replace")
jdump = lambda o: json.dumps(o, ensure_ascii=False, indent=2)
rcmd = lambda c, w=None, e=None, t=180: subprocess.run(c, cwd=str(w) if w else None, env=e, capture_output=True, text=True, errors="replace", timeout=t)


def probe(cmd):
  exe = shutil.which(cmd)
  if not exe: return None
  for fl in ("--version", "-version"):
    try:
      p = rcmd([exe, fl], t=5)
      if out := (p.stdout or p.stderr or "").strip(): return out.splitlines()[0].strip()[:75]
    except Exception: pass
  return exe


def check_envs(rp, clns):
  out, stk, inv = [], [], None
  for i, ln in enumerate(clns, 1):
    if inv: inv = None if f"\\end{{{inv}}}" in ln else inv; continue
    for m in ENV.finditer(ln):
      k, e = m.group(1), m.group(2).strip()
      if k == "begin":
        if e in VERB: inv = e; break
        stk.append((e, i))
      elif stk and stk[-1][0] == e: stk.pop()
      else:
        te, tl = stk.pop() if stk else ("", 0)
        out.append({"file": rp, "line": i, "issue": f"\\begin{{{te}}}(L{tl})!=\\end{{{e}}}" if te else f"unexpected \\end{{{e}}}"})
  return out + [{"file": rp, "line": ln, "issue": f"unclosed \\begin{{{e}}}"} for e, ln in stk]


def inspect_project(root: Path):
  bk = {k: [] for k in ("tex", "bib", "cls", "sty")}
  for p in sorted(root.rglob("*")):
    if p.is_file() and not (SKIP & set(p.relative_to(root).parts)) and (x := p.suffix.lower().lstrip(".")) in bk:
      bk[x].append(p)
  rel = lambda p: p.relative_to(root).as_posix()
  mains, eerr, lbls, refs, bkeys, cites, bib = [], [], set(), set(), set(), set(), "none"
  xe = any(CJK.search(rtxt(p)) for p in bk["cls"] + bk["sty"])
  for p in bk["bib"]: bkeys.update((m.group(1) or m.group(2)).strip() for m in BIB.finditer(rtxt(p)))
  for p in bk["tex"]:
    rp, clns = rel(p), [CMT.sub(r"\1", x) for x in rtxt(p).splitlines()]
    full = "\n".join(clns)
    xe |= bool(CJK.search(full))
    if re.search(r"biblatex|\\addbibresource\{", full): bib = "biber"
    elif bib == "none" and re.search(r"\\bibliography(?:style)?\{", full): bib = "bibtex"
    if re.search(r"\\documentclass(?:\[[^\]]*\])?\{", full):
      mains.append(((len(Path(rp).parts) > 1) + 2 * ("\\begin{document}" not in full), rp))
    eerr.extend(check_envs(rp, clns))
    lbls.update(re.findall(r"\\label\{([^}]+)\}", full))
    bkeys.update((m.group(1) or m.group(2)).strip() for m in BIB.finditer(full))
    refs.update(x.strip() for m in REF.finditer(full) for x in m.group(1).split(",") if x.strip())
    cites.update(x.strip() for m in CITE.finditer(full) for x in m.group(1).split(",") if x.strip() and x.strip() != "*")
  mains.sort()
  tc = {c: probe(c) for c in ("xelatex", "pdflatex", "bibtex", "biber", "pdftoppm")}
  tc["pymupdf"] = "available" if importlib.util.find_spec("fitz") else None
  return {"status": "ok", "dir": str(root), "files": {k: [rel(p) for p in v] for k, v in bk.items()},
          "main_candidates": [p for _, p in mains], "recommended_engine": "xelatex" if xe else "pdflatex",
          "recommended_bib": bib if bib != "none" else ("bibtex" if bk["bib"] and cites else "none"),
          "env_issues": eerr[:40], "undefined_refs": sorted(refs - lbls)[:40],
          "missing_citations": sorted(cites - bkeys)[:40], "toolchain": tc}


def parse_log(txt: str):
  ls, errs, deps, undef, over = txt.splitlines(), [], [], [], []
  add = lambda d, s: d.append(s.strip()) if s.strip() and s.strip() not in d else None
  for i, ln in enumerate(ls):
    if m := FL.match(ln.strip()): add(errs, f"{m.group(1)}:{m.group(2)}: {m.group(3).strip()}")
    elif ln.startswith("! "):
      det = ln[2:].strip()
      for nxt in ls[i + 1 : i + 4]:
        if re.match(r"^l\.\d+\b", nxt.strip()): det += f" ({nxt.strip()[:40]})"; break
      add(errs, det)
    if re.search(r"File `[^']+' not found|Font .+ not found|fontspec error", ln, re.I): add(deps, ln)
    if re.search(r"(?:Reference|Citation) `[^']+' .*undefined|There were undefined", ln): add(undef, ln)
    if ln.startswith("Overfull \\hbox"): over.append(ln.strip())
  return {"errors": errs[:50], "missing_deps": deps[:30], "undefined_refs_cites": undef[:40],
          "overfull_hbox_count": len(over), "overfull_samples": over[:5]}


def render_previews(pdf: Path, out: Path, stem: str):
  if shutil.which("pdftoppm"):
    p = rcmd(["pdftoppm", "-png", "-r", "150", "-f", "1", "-l", "3", str(pdf), str(out / f"{stem}_page")], t=60)
    pngs = sorted(str(x) for x in out.glob(f"{stem}_page*.png"))
    return (pngs, None) if p.returncode == 0 and pngs else ([], f"ADVISORY: pdftoppm rc={p.returncode}")
  try:
    import fitz  # type: ignore
    doc = fitz.open(str(pdf))
    pngs = [str(op) for i in range(min(3, len(doc))) if not doc[i].get_pixmap(dpi=150).save(str(op := out / f"{stem}_page-{i + 1}.png"))]
    doc.close(); return pngs, None
  except Exception: return [], "ADVISORY: PNG preview skipped"


def build_project(tex: Path, out: Path, eng_arg: str):
  if not tex.is_file(): return {"status": "error", "error": f"Not found: {tex}"}, 1
  out.mkdir(parents=True, exist_ok=True)
  src, stem, adv, cmds = tex.parent.resolve(), tex.stem, [], []
  eng = inspect_project(src)["recommended_engine"] if eng_arg == "auto" else eng_arg
  if not shutil.which(eng):
    alt = "pdflatex" if eng == "xelatex" else "xelatex"
    if not shutil.which(alt): return {"status": "error", "error": f"No TeX ({eng}/{alt})"}, 1
    adv.append(f"ADVISORY: fallback {alt}"); eng = alt
  env = {**os.environ, **{k: f"{src}{os.pathsep}{os.environ.get(k, '')}" for k in ("TEXINPUTS", "BIBINPUTS", "BSTINPUTS")}}
  with tempfile.TemporaryDirectory() as tmp:
    bd = Path(tmp)
    for d in src.rglob("*"):
      if d.is_dir() and not (SKIP & set(d.relative_to(src).parts)): (bd / d.relative_to(src)).mkdir(parents=True, exist_ok=True)
    def step(c, w):
      r = rcmd(c, w=w, e=env).returncode; cmds.append({"cmd": " ".join(c), "rc": r}); return r
    tcmd = [eng, "-interaction=nonstopmode", "-file-line-error", f"-output-directory={bd}", tex.name]
    rc, bib, lf = step(tcmd, src), False, bd / f"{stem}.log"
    rl = lambda: rtxt(lf) if lf.is_file() else ""
    bcf, aux = bd / f"{stem}.bcf", bd / f"{stem}.aux"
    bcmd = (["biber", "--input-directory", str(src), "--output-directory", str(bd), stem] if bcf.is_file()
            else (["bibtex", stem] if aux.is_file() and "\\bibdata{" in rtxt(aux) else None))
    if bcmd:
      if shutil.which(bcmd[0]):
        bib = True
        if (brc := step(bcmd, bd)) != 0: adv.append(f"ADVISORY: {bcmd[0]} rc={brc}")
      else: adv.append(f"ADVISORY: {bcmd[0]} missing")
    ltxt = rl()
    for i in range(2 if (bib or RERUN.search(ltxt)) else 0):
      rc, ltxt = step(tcmd, src), rl()
      if not bib and not RERUN.search(ltxt): break
      if bib and i == 1 and RERUN.search(ltxt): rc, ltxt = step(tcmd, src), rl()
    parsed, psrc, pout = parse_log(ltxt), bd / f"{stem}.pdf", out / f"{stem}.pdf"
    ok_pdf = psrc.is_file() and psrc.stat().st_size > 0
    if ok_pdf: shutil.copy2(psrc, pout)
  previews, padv = render_previews(pout, out, stem) if ok_pdf else ([], None)
  adv += [m for m in (padv, f"ADVISORY: {len(parsed['undefined_refs_cites'])} undef" if parsed["undefined_refs_cites"] else None,
                      f"ADVISORY: {parsed['overfull_hbox_count']} Overfull" if parsed["overfull_hbox_count"] else None) if m]
  failed = (not ok_pdf) or (rc != 0) or bool(parsed["errors"])
  rep = {"status": "error" if failed else ("ok_with_advisories" if adv else "ok"), "engine": eng, "engine_version": probe(eng),
         "tex_file": str(tex), "pdf_path": str(pout) if ok_pdf else None, "passes": len(cmds), "commands": cmds,
         "previews": previews, "advisories": adv, **parsed}
  (out / "build_report.json").write_text(jdump(rep), encoding="utf-8")
  return rep, (1 if failed else 0)


def run_self_test():
  with tempfile.TemporaryDirectory() as td:
    r = Path(td)
    (r / "r.bib").write_text("@article{k1,title={D},author={A},year={2024}}\n", encoding="utf-8")
    (r / "d.tex").write_text("\\documentclass{article}\n\\usepackage{xeCJK}\n\\begin{document}\n中\\ref{e}\\cite{k1,g}\n\\begin{align}\na=b\n\\end{document}\n", encoding="utf-8")
    i = inspect_project(r)
    assert i["main_candidates"] == ["d.tex"] and i["recommended_engine"] == "xelatex" and i["undefined_refs"] == ["e"] and i["missing_citations"] == ["g"] and i["env_issues"]
    p = parse_log("./d.tex:12: E1\n./d.tex:19: E2\n! LaTeX Error: File `x.sty' not found.\nLaTeX Warning: Reference `e' undefined.\nOverfull \\hbox (12pt)\n")
    assert len(p["errors"]) == 3 and p["missing_deps"] and p["overfull_hbox_count"] == 1 and build_project(r / "no.tex", r / "o", "auto")[1] == 1
    if shutil.which("pdflatex"):
      od = r / "ok"; od.mkdir(); ot = od / "m.tex"
      ot.write_text("\\documentclass{article}\n\\begin{document}\nHi\\label{a}\\ref{a}.\n\\end{document}\n", encoding="utf-8")
      rep, rc = build_project(ot, r / "out", "pdflatex")
      assert rc == 0 and rep["pdf_path"] and Path(rep["pdf_path"]).is_file(), rep
  print("tex_helper.py self-test PASSED"); return 0


def main():
  ap = argparse.ArgumentParser(description="LaTeX inspector & multi-pass builder.")
  ap.add_argument("--self-test", action="store_true")
  sub = ap.add_subparsers(dest="cmd")
  sub.add_parser("inspect").add_argument("--dir", required=True)
  pb = sub.add_parser("build")
  pb.add_argument("--tex", required=True); pb.add_argument("--out-dir", required=True)
  pb.add_argument("--engine", default="auto", choices=("auto", "xelatex", "pdflatex", "lualatex"))
  a = ap.parse_args()
  if a.self_test: return run_self_test()
  if a.cmd == "inspect":
    d = Path(a.dir)
    if not d.is_dir(): print(jdump({"status": "error", "error": f"No dir: {d}"})); return 1
    print(jdump(inspect_project(d))); return 0
  if a.cmd == "build":
    rep, rc = build_project(Path(a.tex), Path(a.out_dir), a.engine); print(jdump(rep)); return rc
  ap.print_help(); return 0


if __name__ == "__main__": sys.exit(main())
