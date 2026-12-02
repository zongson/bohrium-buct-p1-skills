#!/usr/bin/env python3
"""Zero-dependency fact extractor & auditor for Methods/Experiments."""
import argparse, json, math, re, sys, tempfile
from collections import defaultdict
from pathlib import Path

EXTS = set(".py .yaml .yml .json .toml .ini .log .txt .md .sh".split())
SKIP = {"case.json", "task.md"}
ALIAS = dict(learning_rate="lr", epoch="epochs", seeds="seed", random_state="seed", temperature="temp", replicates="repeats", n_runs="repeats")
PK = r"lr|learning[-_]rate|batch[-_]size|epochs?|seeds?|random[-_]state|dropout|weight[-_]decay|optimizer|scheduler|warmup|temp|repeats|replicates|n[-_]runs|folds|patience|alpha|beta|eps|tol|dt|ph|conc|split"
R_KV = re.compile(rf'(?:^|[\s,{{\(])(?:--)?["\']?({PK})["\']?(?:\s*[:=]\s*|\s+(?=[-\d\[]))(\[[^\]\n]{{1,20}}\]|["\']?[\w.+\-/%]+["\']?)', re.I)
R_ENV = re.compile(r"\b(?:python\s*\d[\d.]*|pytorch|torch|cuda|tensorflow|jax|numpy|scipy|sklearn|rdkit|gromacs|vasp|a100|v100|h100|rtx\s*\d{3,4}|gpu|cpu)\b", re.I)
R_DAT = re.compile(r"\b(?:dataset|benchmark|split|train[/_\s-]*(?:val|test)|preprocess|samples?|\d+/\d+/\d+)\b|数据集|划分|预处理|训练集|测试集", re.I)
R_MET = re.compile(r"\b(?:acc|accuracy|f1|auc|rmse|mae|r2|loss|bleu|rouge|map|p[-_]?val|std|mean|runs?|repeats?)\b|±", re.I)
R_NUM = re.compile(r"(?<![A-Za-z_])[-+]?(?:\d+\.\d+|\d+[eE][-+]?\d+|\d{2,})%?")
R_LOC = re.compile(r"[\w./\\-]+\.(?:py|ya?ml|json|toml|ini|log|txt|md|sh):\d+(?:-\d+)?", re.I)
R_FLG = re.compile(r"待作者确认|待确认|冲突|缺失|\b(?:TBD|conflict|missing)\b", re.I)
SIX = {k: re.compile(v, re.I) for k, v in dict(
  steps=r"步骤|流程|\b(?:steps?|procedure|pipeline)\b",
  setup=r"设置|训练|验证|测试|硬件|软件|版本|种子|\b(?:setup|hardware|seed|gpu|python)\b",
  params=r"参数|超参|来源|配置|\b(?:hyperparameters?|parameters?|config|source)\b",
  dataset=r"数据集|划分|样本|预处理|\b(?:dataset|split|preprocess\w*|samples?)\b",
  baselines=r"基线|对照|消融|预算|指标|统计|\b(?:baselines?|comparison|ablation|budget|metrics?)\b",
  repro=r"复现|清单|命令|局限|限制|失效|\b(?:reproduc\w*|checklist|command|limitations?|failure)\b",
).items()}
rd = lambda p: p.read_text("utf-8", errors="replace")
wr = lambda p, s: p.write_text(s, "utf-8")
jd = lambda o, i=None: json.dumps(o, ensure_ascii=False, indent=i)


def fnum(s):
  try: v = float(s.strip("\"'% ")); return v if math.isfinite(v) else None
  except ValueError: return None


def scan(r):
  if r.is_file(): return [] if r.name.lower() in SKIP else [r]
  return [p for p in sorted(r.rglob("*")) if p.is_file() and p.name.lower() not in SKIP and p.suffix.lower() in EXTS and not any(d in {".git", "__pycache__", ".venv"} or d.startswith(".") for d in p.relative_to(r).parts[:-1])]


def extract_facts(inp, out):
  if not inp.exists(): print(jd({"status": "ERROR", "error": str(inp)})); return 1
  fs, base = scan(inp), (inp if inp.is_dir() else inp.parent)
  ps, ev, dt, mt, ns, bk = [], [], [], [], set(), defaultdict(dict)
  for fp in fs:
    rel = fp.relative_to(base).as_posix()
    for i, s in enumerate((l.strip() for l in rd(fp).splitlines()), 1):
      if not s: continue
      src = f"{rel}:{i}"
      for m in R_NUM.finditer(s):
        v = fnum(m.group(0))
        if v is not None: ns.add(v); (ns.add(v / 100) if m.group(0).endswith("%") else None)
      for m in R_KV.finditer(s):
        rk, rv = m.group(1).lower().replace("-", "_"), m.group(2).strip("\"',;) ")
        if not rv: continue
        k, n = ALIAS.get(rk, rk), fnum(rv)
        ps.append({"k": k, "v": rv, "src": src})
        bk[k].setdefault(f"n:{n:.9g}" if n is not None else f"s:{rv.lower()}", {"v": rv, "src": src})
      for rx, ls, nd in ((R_ENV, ev, 0), (R_DAT, dt, 0), (R_MET, mt, 1)):
        if len(ls) < 35 and rx.search(s) and (not nd or R_NUM.search(s)): ls.append({"src": src, "t": s[:80]})
  cf = [{"key": k, "vals": list(vm.values())} for k, vm in sorted(bk.items()) if len(vm) > 1]
  out.parent.mkdir(parents=True, exist_ok=True)
  wr(out, jd(dict(files=[f.relative_to(base).as_posix() for f in fs], params=ps, conflicts=cf, env=ev, splits=dt, metrics=mt, nums=sorted(ns)), 2))
  print(jd({"status": "OK", "files": len(fs), "params": len(ps), "conflicts": len(cf)})); return 0


def texts(o):
  if isinstance(o, str): return [o] if len(o.strip()) > 7 else []
  if isinstance(o, dict): return [t for k, v in o.items() if k not in {"case_id", "status"} for t in texts(v)]
  return [t for x in o for t in texts(x)] if isinstance(o, list) else []


def hit(v, raw, kn):
  d = len(raw.rstrip("%").split(".")[1]) if "." in raw and "e" not in raw.lower() else None
  cs = [v, v / 100] if raw.endswith("%") else ([v, v * 100] if 0 < abs(v) <= 1 else [v])
  return any(abs(k - c) <= max(1e-9, 1e-6 * max(abs(k), abs(c))) or (d is not None and abs(round(k, d) - c) <= 1e-9) for k in kn for c in cs)


def audit(fp, rp, dp):
  if not fp.is_file() or not rp.is_file(): return 1, {"status": "ERROR", "error": "Missing file"}
  try: facts, res = json.loads(rd(fp)), json.loads(rd(rp))
  except (OSError, json.JSONDecodeError) as e: return 1, {"status": "ERROR", "error": str(e)}
  full = "\n".join(texts(res) + ([rd(dp)] if dp and dp.is_file() else [])).strip()
  if len(re.sub(r"\s+", "", full)) < 20: return 1, {"status": "ERROR", "error": "Empty prose"}
  cl = re.sub(r"(?m)\[\d+\]|^\s*(?:#+\s*)?\d+[\.\)]\s+", " ", R_LOC.sub(" ", full))
  kn = [float(x) for x in facts.get("nums", []) if isinstance(x, (int, float))]
  orph, seen = [], set()
  for m in R_NUM.finditer(cl):
    raw, v = m.group(0), fnum(m.group(0))
    if v is None or raw in seen or re.fullmatch(r"(?:19|20)\d{2}", raw) or hit(v, raw, kn): continue
    seen.add(raw); orph.append({"num": raw, "ctx": cl[max(0, m.start() - 8):m.end() + 8].replace("\n", " ").strip()})
    if len(orph) >= 20: break
  cov = {k: bool(rx.search(full)) for k, rx in SIX.items()}
  miss, cf, flg = [k for k, ok in cov.items() if not ok], facts.get("conflicts", []), bool(R_FLG.search(full))
  unfl = [c["key"] for c in cf if c["key"] not in full.lower() or not flg]
  adv = ([f"{len(orph)} orphan"] if orph else []) + ([f"Missing:{','.join(miss)}"] if miss else []) + ([f"Unflagged:{','.join(unfl)}"] if unfl else [])
  return 0, dict(status="ADVISORY" if adv else "OK", six=cov, orphans=orph, conflicts=len(cf), confirm=flg, advisories=adv)


def self_test():
  with tempfile.TemporaryDirectory() as td:
    r = Path(td); wr(r / "case.json", '{"lr":9}'); wr(r / "task.md", "lr=8")
    wr(r / "c.yaml", "lr:0.001\nseed:42\n"); wr(r / "r.py", "# Python 3.11\nlr=0.0005\n"); wr(r / "r.log", "split 80/10/10\nF1=0.8423 3 runs\n")
    fp, rp, dp = r / "f.json", r / "r.json", r / "m.md"
    assert extract_facts(r, fp) == 0; f = json.loads(rd(fp))
    assert not ({"case.json", "task.md"} & set(f["files"])) and any(c["key"] == "lr" for c in f["conflicts"])
    wr(dp, "步骤设置Python3.11，参数seed=42，lr冲突[待作者确认]，数据集划分80/10/10，基线F1=0.842，复现局限999.9。"); wr(rp, '{"case_id":"d","draft":"见m.md完整内容。"}')
    rc, rep = audit(fp, rp, dp); assert rc == 0 and all(rep["six"].values()) and any(o["num"] == "999.9" for o in rep["orphans"])
    wr(r / "b.json", "{"); assert audit(fp, r / "no.json", None)[0] == 1 and audit(fp, r / "b.json", None)[0] == 1
  print("SELF-TEST PASSED"); return 0


def main():
  p = argparse.ArgumentParser(description="Methods helper."); p.add_argument("--self-test", action="store_true"); s = p.add_subparsers(dest="cmd")
  e = s.add_parser("extract-facts"); e.add_argument("--input", required=True); e.add_argument("--out", required=True)
  u = s.add_parser("audit"); u.add_argument("--facts", required=True); u.add_argument("--result", required=True); u.add_argument("--draft")
  a = p.parse_args()
  if a.self_test: return self_test()
  if a.cmd == "extract-facts": return extract_facts(Path(a.input), Path(a.out))
  if a.cmd == "audit": rc, rep = audit(Path(a.facts), Path(a.result), Path(a.draft) if a.draft else None); print(jd(rep, 2)); return rc
  p.print_help(); return 0


if __name__ == "__main__": sys.exit(main())
