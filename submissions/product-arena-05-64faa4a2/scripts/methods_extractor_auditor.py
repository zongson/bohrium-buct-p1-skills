#!/usr/bin/env python3
"""Zero-dependency Methods & Experiments multi-format extractor (planned vs observed + exact Fraction SI equivalence) & 6-pillar reproducibility auditor (Writing-09 V3)."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import tempfile
from fractions import Fraction
from pathlib import Path
from typing import Any

SCAN_EXTS = {".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".py", ".sh", ".bash", ".log", ".txt", ".md", ".csv"}
SKIP_DIRS = {"__pycache__", ".git", ".venv", "venv", "node_modules"}

KEY_ALIASES = {
    "lr": "learning_rate",
    "learning-rate": "learning_rate",
    "init_lr": "learning_rate",
    "base_lr": "learning_rate",
    "bs": "batch_size",
    "batch-size": "batch_size",
    "train_batch_size": "batch_size",
    "seed": "random_seed",
    "random-seed": "random_seed",
    "epoch": "epochs",
    "num_epochs": "epochs",
    "max_epochs": "epochs",
    "wd": "weight_decay",
    "weight-decay": "weight_decay",
    "max_len": "max_length",
    "seq_len": "max_length",
    "temp": "temperature",
}

# Exact Fraction SI unit normalization table: unit -> (dimension, canonical_unit, Fraction multiplier)
UNIT_TABLE: dict[str, tuple[str, str, Fraction]] = {
    # Time -> s
    "ns": ("time", "s", Fraction(1, 10**9)),
    "us": ("time", "s", Fraction(1, 10**6)),
    "μs": ("time", "s", Fraction(1, 10**6)),
    "µs": ("time", "s", Fraction(1, 10**6)),
    "ms": ("time", "s", Fraction(1, 10**3)),
    "s": ("time", "s", Fraction(1)),
    "sec": ("time", "s", Fraction(1)),
    "secs": ("time", "s", Fraction(1)),
    "second": ("time", "s", Fraction(1)),
    "seconds": ("time", "s", Fraction(1)),
    "min": ("time", "s", Fraction(60)),
    "mins": ("time", "s", Fraction(60)),
    "minute": ("time", "s", Fraction(60)),
    "minutes": ("time", "s", Fraction(60)),
    "h": ("time", "s", Fraction(3600)),
    "hr": ("time", "s", Fraction(3600)),
    "hrs": ("time", "s", Fraction(3600)),
    "hour": ("time", "s", Fraction(3600)),
    "hours": ("time", "s", Fraction(3600)),
    # Mass -> g
    "ng": ("mass", "g", Fraction(1, 10**9)),
    "ug": ("mass", "g", Fraction(1, 10**6)),
    "μg": ("mass", "g", Fraction(1, 10**6)),
    "µg": ("mass", "g", Fraction(1, 10**6)),
    "mg": ("mass", "g", Fraction(1, 10**3)),
    "g": ("mass", "g", Fraction(1)),
    "kg": ("mass", "g", Fraction(1000)),
    # Volume -> L
    "nL": ("volume", "L", Fraction(1, 10**9)),
    "nl": ("volume", "L", Fraction(1, 10**9)),
    "uL": ("volume", "L", Fraction(1, 10**6)),
    "ul": ("volume", "L", Fraction(1, 10**6)),
    "μL": ("volume", "L", Fraction(1, 10**6)),
    "µL": ("volume", "L", Fraction(1, 10**6)),
    "μl": ("volume", "L", Fraction(1, 10**6)),
    "µl": ("volume", "L", Fraction(1, 10**6)),
    "mL": ("volume", "L", Fraction(1, 10**3)),
    "ml": ("volume", "L", Fraction(1, 10**3)),
    "L": ("volume", "L", Fraction(1)),
    # Length -> m
    "nm": ("length", "m", Fraction(1, 10**9)),
    "um": ("length", "m", Fraction(1, 10**6)),
    "μm": ("length", "m", Fraction(1, 10**6)),
    "µm": ("length", "m", Fraction(1, 10**6)),
    "mm": ("length", "m", Fraction(1, 10**3)),
    "cm": ("length", "m", Fraction(1, 100)),
    "m": ("length", "m", Fraction(1)),
    "km": ("length", "m", Fraction(1000)),
    # Voltage -> V
    "uV": ("voltage", "V", Fraction(1, 10**6)),
    "μV": ("voltage", "V", Fraction(1, 10**6)),
    "µV": ("voltage", "V", Fraction(1, 10**6)),
    "mV": ("voltage", "V", Fraction(1, 10**3)),
    "V": ("voltage", "V", Fraction(1)),
    "kV": ("voltage", "V", Fraction(1000)),
    # Power -> W
    "uW": ("power", "W", Fraction(1, 10**6)),
    "μW": ("power", "W", Fraction(1, 10**6)),
    "µW": ("power", "W", Fraction(1, 10**6)),
    "mW": ("power", "W", Fraction(1, 10**3)),
    "W": ("power", "W", Fraction(1)),
    "kW": ("power", "W", Fraction(1000)),
    # Pressure -> Pa
    "Pa": ("pressure", "Pa", Fraction(1)),
    "kPa": ("pressure", "Pa", Fraction(1000)),
    "MPa": ("pressure", "Pa", Fraction(10**6)),
    "GPa": ("pressure", "Pa", Fraction(10**9)),
    # Frequency -> Hz
    "Hz": ("frequency", "Hz", Fraction(1)),
    "kHz": ("frequency", "Hz", Fraction(1000)),
    "MHz": ("frequency", "Hz", Fraction(10**6)),
    "GHz": ("frequency", "Hz", Fraction(10**9)),
    # Memory -> B (SI decimal + IEC binary)
    "B": ("memory", "B", Fraction(1)),
    "KB": ("memory", "B", Fraction(1000)),
    "MB": ("memory", "B", Fraction(10**6)),
    "GB": ("memory", "B", Fraction(10**9)),
    "TB": ("memory", "B", Fraction(10**12)),
    "KiB": ("memory", "B", Fraction(1024)),
    "MiB": ("memory", "B", Fraction(1024**2)),
    "GiB": ("memory", "B", Fraction(1024**3)),
    "TiB": ("memory", "B", Fraction(1024**4)),
    # Molar concentration -> M
    "nM": ("molarity", "M", Fraction(1, 10**9)),
    "uM": ("molarity", "M", Fraction(1, 10**6)),
    "μM": ("molarity", "M", Fraction(1, 10**6)),
    "µM": ("molarity", "M", Fraction(1, 10**6)),
    "mM": ("molarity", "M", Fraction(1, 10**3)),
    "M": ("molarity", "M", Fraction(1)),
    # Mass concentration -> g/L
    "ug/L": ("mass_conc", "g/L", Fraction(1, 10**6)),
    "μg/L": ("mass_conc", "g/L", Fraction(1, 10**6)),
    "µg/L": ("mass_conc", "g/L", Fraction(1, 10**6)),
    "ug/mL": ("mass_conc", "g/L", Fraction(1, 1000)),
    "μg/mL": ("mass_conc", "g/L", Fraction(1, 1000)),
    "µg/mL": ("mass_conc", "g/L", Fraction(1, 1000)),
    "mg/L": ("mass_conc", "g/L", Fraction(1, 1000)),
    "mg/mL": ("mass_conc", "g/L", Fraction(1)),
    "g/L": ("mass_conc", "g/L", Fraction(1)),
    # Percent
    "%": ("percent", "%", Fraction(1)),
}

UNIT_ALTERNATION = "|".join(sorted((re.escape(u) for u in UNIT_TABLE), key=len, reverse=True))
QTY_EXACT_RE = re.compile(
    rf"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*({UNIT_ALTERNATION})?\s*$"
)
QTY_INLINE_RE = re.compile(
    rf"(?<![A-Za-z0-9_.\-])([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)(?:\s*({UNIT_ALTERNATION})(?![A-Za-z0-9_/]))?(?![A-Za-z0-9_])"
)

# Parameter extraction patterns
KV_LINE_RE = re.compile(
    rf"^\s*['\"]?([A-Za-z][A-Za-z0-9_\-\.]{{1,42}})['\"]?\s*[:=]\s*['\"]?([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:\s*(?:{UNIT_ALTERNATION}))?|[A-Za-z0-9_.\-/+]+)['\"]?"
)
INLINE_KV_RE = re.compile(
    rf"(?<![A-Za-z0-9_\-])([A-Za-z][A-Za-z0-9_\-]{{1,36}})\s*=\s*['\"]?([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:\s*(?:{UNIT_ALTERNATION}))?|[A-Za-z0-9_.\-/+]+)['\"]?"
)
CLI_FLAG_RE = re.compile(
    rf"--([A-Za-z][A-Za-z0-9_\-]{{1,36}})(?:=|\s+)['\"]?([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:\s*(?:{UNIT_ALTERNATION}))?|[^\s\"'#,;]+)['\"]?"
)
ARGPARSE_RE = re.compile(
    r"add_argument\(\s*['\"]--([A-Za-z][A-Za-z0-9_\-]{1,36})['\"][^)]*?default\s*=\s*([^,\)]+)"
)

OBSERVED_PATH_RE = re.compile(
    r"(?:^|[/\\_\-])(log|logs|stdout|stderr|metric|metrics|result|results|eval|run_?\d*|output|summary|history|report|benchmark|measured|observed|final_info|trace)(?:$|[/\\_\-\.])",
    re.IGNORECASE,
)
OBSERVED_LINE_RE = re.compile(
    r"(?:^\s*\[(?:INFO|LOG|RUN|EVAL|OBSERVED|MEASURED)\]|^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}|\b(?:observed|measured|actual|final_info|test_acc|val_loss|val_acc|elapsed|throughput|epoch\s+\d+/\d+)\b)",
    re.IGNORECASE,
)

# 6 Mandatory Reproducibility Pillars (exact V3 names)
MANDATORY_PILLARS: list[tuple[str, re.Pattern[str]]] = [
    (
        "problem_and_method",
        re.compile(r"\b(problem|formulation|objective|methods?|procedures?|algorithms?|steps?|pipeline|workflow)\b|问题定义|方法|步骤|算法|流程", re.I),
    ),
    (
        "dataset_and_splits",
        re.compile(r"\b(datasets?|corpus|preprocessing|splits?|train(?:ing)?[/\- ]val|cross[- ]validation)\b|数据集|预处理|划分|训练集", re.I),
    ),
    (
        "baselines_and_fair_budget",
        re.compile(r"\b(baselines?|comparisons?|ablations?|fair(?:ness)?|same[- ]budget|matched[- ]budget|control(?:led)?)\b|基线|对照|同预算|消融|公平比较", re.I),
    ),
    (
        "hyperparameters_and_seeds",
        re.compile(r"\b(hyperparameters?|parameters?|learning[_ ]rate|batch[_ ]size|random[_ ]seeds?|seeds?|repeats?)\b|超参数|参数表|随机种子|重复次数", re.I),
    ),
    (
        "metrics_and_statistics",
        re.compile(r"\b(metrics?|accuracy|f1|auc|rmse|mae|loss|p[- ]value|confidence\s+interval|std|standard\s+deviation|significance|wilcoxon|t[- ]test)\b|评价指标|指标|统计|置信区间|标准差|显著性", re.I),
    ),
    (
        "compute_and_environment",
        re.compile(r"\b(compute|hardware|gpu|cpu|ram|memory|software|version|pytorch|tensorflow|environment|reproduc\w*|limitations?|failure\s+modes?)\b|算力|硬件|软件版本|运行环境|复现|局限|限制|失效", re.I),
    ),
]

LEAKAGE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "test_set_tuning_leakage",
        re.compile(
            r"(?:tun(?:e|ed|ing)|select(?:ed|ing)?|optimiz(?:e|ed|ing)|early[- ]stop(?:ping|ped)?|choos(?:e|ing))[^.\n]{0,80}\b(?:on|using|via|with)\s+(?:the\s+)?test\s+(?:set|split|data)"
            r"|在测试集上(?:调参|选择超参|早停|寻优)|利用测试集(?:调参|选择模型)",
            re.I,
        ),
    ),
    (
        "presplit_preprocessing_leakage",
        re.compile(
            r"(?:fit(?:ted|ting)?|comput(?:e|ed|ing)|normaliz(?:e|ed|ing)|standardiz(?:e|ed|ing)|scal(?:e|ed|ing)|imput(?:e|ed|ing))[^.\n]{0,80}\b(?:full|entire|whole|all)\s+(?:dataset|data|samples)[^.\n]{0,40}\bbefore\s+split"
            r"|划分前对(?:全部|整个|全量)数据(?:归一化|标准化|拟合|填补)",
            re.I,
        ),
    ),
    (
        "test_in_training_leakage",
        re.compile(
            r"(?:includ(?:e|ed|ing)|mix(?:ed|ing)?|merg(?:e|ed|ing))[^.\n]{0,50}\btest\s+(?:set|samples|data)[^.\n]{0,40}\b(?:in(?:to)?|during)\s+train"
            r"|测试集(?:混入|参与)训练",
            re.I,
        ),
    ),
]

BOILERPLATE_LIMITATION_RE = re.compile(
    r"(?:future\s+work\s+will\s+(?:improve|explore|address|extend)|left\s+(?:for|as)\s+future\s+work|more\s+experiments\s+will\s+be\s+conducted|未来工作将进一步(?:改进|探索|完善))",
    re.I,
)

MISSING_MARKER_RE = re.compile(r"\[MISSING:\s*author_confirm(?:\s*[-:]\s*([^\]]+))?\]", re.I)

IGNORE_PROSE_NUM_CTX_RE = re.compile(
    r"(?:^\s*#{1,6}\s|^\s*\d+\.\s|\b(?:Step|Table|Tab\.|Figure|Fig\.|Eq\.|Equation|Section|Sec\.|Appendix|Algorithm|Alg\.|Listing|Phase|Pass|Pillar|Q)\s*\(?$|\[\s*$)",
    re.I,
)

STOP_KEYS = {
    "import", "from", "def", "class", "return", "if", "else", "elif", "for", "while", "try", "except",
    "true", "false", "none", "null", "http", "https", "file", "line", "note", "todo", "echo", "export",
}


def norm_param_name(k: str) -> str:
    low = k.strip().lower().replace("-", "_")
    leaf = low.split(".")[-1]
    return KEY_ALIASES.get(low, KEY_ALIASES.get(leaf, low))


def frac_to_clean_str(f: Fraction) -> str:
    if f.denominator == 1:
        return str(f.numerator)
    return f"{f.numerator}/{f.denominator}"


def parse_quantity(raw_str: str) -> dict[str, Any] | None:
    """Parse a numeric value (with optional SI unit) into exact canonical Fraction."""
    s = raw_str.strip().strip("\"',;")
    m = QTY_EXACT_RE.match(s)
    if not m:
        return None
    num_s = m.group(1)
    unit = m.group(2) or ""
    try:
        val = Fraction(num_s)
    except Exception:
        return None

    if unit:
        if unit not in UNIT_TABLE:
            return None
        dim, canon_unit, mult = UNIT_TABLE[unit]
        canon_val = val * mult
        return {
            "raw_value": s,
            "numeric_str": num_s,
            "unit": unit,
            "dimension": dim,
            "canonical_unit": canon_unit,
            "canonical_fraction": frac_to_clean_str(canon_val),
            "canonical_float": float(canon_val),
            "raw_fraction": frac_to_clean_str(val),
        }
    return {
        "raw_value": s,
        "numeric_str": num_s,
        "unit": "",
        "dimension": "dimensionless",
        "canonical_unit": "",
        "canonical_fraction": frac_to_clean_str(val),
        "canonical_float": float(val),
        "raw_fraction": frac_to_clean_str(val),
    }


def classify_origin_stage(rel_path: str, ext: str, line_text: str = "") -> str:
    """Classify provenance strictly as 'planned' (config/code/script) vs 'observed' (logs/metrics/results)."""
    if ext in {".log", ".out"}:
        return "observed"
    if OBSERVED_PATH_RE.search(rel_path):
        return "observed"
    if ext == ".csv" and not re.search(r"config|param|grid|plan|sweep", rel_path, re.I):
        return "observed"
    if ext in {".txt", ".md"} and line_text and OBSERVED_LINE_RE.search(line_text):
        return "observed"
    return "planned"


def _find_json_key_line(lines: list[str], key_leaf: str) -> int:
    pat = re.compile(rf'"{re.escape(key_leaf)}"\s*:')
    for idx, ln in enumerate(lines, start=1):
        if pat.search(ln):
            return idx
    return 1


def _walk_json_obj(
    obj: Any,
    prefix: str,
    rel: str,
    file_lines: list[str],
    stage: str,
    sink: list[tuple[str, str, str, str]],
) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            full_k = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, (str, int, float, bool)) and v is not None:
                lno = _find_json_key_line(file_lines, str(k))
                sink.append((norm_param_name(full_k), str(v), stage, f"{rel}:{lno}"))
            elif isinstance(v, dict):
                _walk_json_obj(v, full_k, rel, file_lines, stage, sink)


def extract_facts(input_dir: Path) -> dict[str, Any]:
    """Multi-format artifact extractor with planned/observed separation & exact Fraction SI equivalence."""
    raw_records: dict[str, list[dict[str, Any]]] = {}
    artifact_numbers_raw: set[str] = set()
    artifact_canonical_sigs: set[tuple[str, str]] = set()  # (dimension, canonical_fraction)
    scanned_files: list[dict[str, str]] = []

    def add_record(key: str, raw_val: str, stage: str, source: str) -> None:
        if not key or key in STOP_KEYS or len(raw_val) > 64:
            return
        val_clean = raw_val.strip().strip("\"',;")
        if not val_clean:
            return
        q = parse_quantity(val_clean)
        rec: dict[str, Any] = {
            "raw_value": val_clean,
            "origin_stage": stage,
            "source": source,
            "is_numeric": q is not None,
        }
        if q is not None:
            rec.update({
                "numeric_str": q["numeric_str"],
                "unit": q["unit"],
                "canonical_dimension": q["dimension"],
                "canonical_value_exact": q["canonical_fraction"],
                "canonical_unit": q["canonical_unit"],
            })
            artifact_canonical_sigs.add((q["dimension"], q["canonical_fraction"]))
            artifact_canonical_sigs.add(("dimensionless", q["raw_fraction"]))
            artifact_numbers_raw.add(q["numeric_str"].lower())
        raw_records.setdefault(key, []).append(rec)

    for fp in sorted(input_dir.rglob("*")):
        if not fp.is_file():
            continue
        if any(part in SKIP_DIRS for part in fp.parts):
            continue
        ext = fp.suffix.lower()
        if ext not in SCAN_EXTS or fp.name == "case.json":
            continue

        rel = fp.relative_to(input_dir).as_posix()
        file_stage = classify_origin_stage(rel, ext)
        scanned_files.append({"file": rel, "default_stage": file_stage})
        text = fp.read_text(encoding="utf-8", errors="replace")
        file_lines = text.splitlines()

        # Harvest all standalone quantities & units from raw text for prose grounding
        for qm in QTY_INLINE_RE.finditer(text):
            num_s = qm.group(1)
            unit_s = qm.group(2) or ""
            artifact_numbers_raw.add(num_s.lower())
            pq = parse_quantity(f"{num_s} {unit_s}".strip())
            if pq is not None:
                artifact_canonical_sigs.add((pq["dimension"], pq["canonical_fraction"]))
                artifact_canonical_sigs.add(("dimensionless", pq["raw_fraction"]))

        # 1. Structured JSON
        if ext == ".json":
            try:
                obj = json.loads(text)
                sink: list[tuple[str, str, str, str]] = []
                _walk_json_obj(obj, "", rel, file_lines, file_stage, sink)
                for k, v, st, src in sink:
                    add_record(k, v, st, src)
            except Exception:
                pass

        # 2. CSV tables
        if ext == ".csv":
            try:
                rows = list(csv.reader(io.StringIO(text)))
                if len(rows) >= 2:
                    headers = [h.strip() for h in rows[0]]
                    for r_idx, row in enumerate(rows[1:], start=2):
                        for col_i, cell in enumerate(row):
                            if col_i < len(headers) and headers[col_i]:
                                cell_s = cell.strip()
                                if parse_quantity(cell_s) is not None:
                                    add_record(norm_param_name(headers[col_i]), cell_s, file_stage, f"{rel}:{r_idx}")
            except Exception:
                pass

        # 3. Line-by-line extraction (YAML/INI/TOML/PY/SH/LOG/TXT/MD)
        for lineno, line in enumerate(file_lines, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", "//", "/*", "*")):
                continue
            line_stage = classify_origin_stage(rel, ext, line)

            # Python argparse defaults
            if ext == ".py":
                for am in ARGPARSE_RE.finditer(line):
                    dval = am.group(2).strip().strip("\"'")
                    if dval and dval not in ("None", "True", "False"):
                        add_record(norm_param_name(am.group(1)), dval, "planned", f"{rel}:{lineno}")

            # Leading key: value or key = value (skip JSON handled above to avoid duplicate noise)
            if ext != ".json":
                km = KV_LINE_RE.match(line)
                if km and not stripped.startswith(("import ", "from ", "def ", "class ", "if ", "for ", "while ", "return ")):
                    nk = norm_param_name(km.group(1))
                    add_record(nk, km.group(2), line_stage, f"{rel}:{lineno}")

            # Inline k=v pairs (critical for .log lines like "epoch=50 lr=3e-4 timeout=6000 ms")
            if ext in {".log", ".txt", ".sh", ".bash", ".md", ".out"}:
                for im in INLINE_KV_RE.finditer(line):
                    nk = norm_param_name(im.group(1))
                    add_record(nk, im.group(2), line_stage, f"{rel}:{lineno}")

            # CLI flags (--lr 3e-4, --timeout=6000ms)
            for fm in CLI_FLAG_RE.finditer(line):
                nk = norm_param_name(fm.group(1))
                add_record(nk, fm.group(2), line_stage, f"{rel}:{lineno}")

    # Deduplicate and compare using exact canonical Fraction signatures
    dedup_params: dict[str, list[dict[str, Any]]] = {}
    conflicts: list[dict[str, Any]] = []
    equivalent_units: list[dict[str, Any]] = []

    for k, occs in sorted(raw_records.items()):
        uniq: list[dict[str, Any]] = []
        seen: set[tuple[str, str, str]] = set()
        for o in occs:
            key_tup = (o["raw_value"], o["source"], o["origin_stage"])
            if key_tup not in seen:
                seen.add(key_tup)
                uniq.append(o)
        dedup_params[k] = uniq

        def canon_sig(o: dict[str, Any]) -> tuple[str, str]:
            if o["is_numeric"]:
                return (o["canonical_dimension"], o["canonical_value_exact"])
            return ("string", o["raw_value"].lower())

        sigs = {canon_sig(o) for o in uniq}
        raw_vals = sorted({o["raw_value"] for o in uniq})
        stages = sorted({o["origin_stage"] for o in uniq})

        if len(sigs) == 1:
            if len(raw_vals) > 1:
                only_sig = next(iter(sigs))
                sample_o = uniq[0]
                equivalent_units.append({
                    "parameter": k,
                    "status": "equivalent_units_no_conflict",
                    "raw_values": raw_vals,
                    "canonical_dimension": only_sig[0],
                    "canonical_value_exact": only_sig[1],
                    "canonical_unit": sample_o.get("canonical_unit", ""),
                    "origin_stages": stages,
                    "occurrences": uniq,
                })
        else:
            planned_sigs = {canon_sig(o) for o in uniq if o["origin_stage"] == "planned"}
            observed_sigs = {canon_sig(o) for o in uniq if o["origin_stage"] == "observed"}
            dims = {s[0] for s in sigs if s[0] != "string"}

            if planned_sigs and observed_sigs and planned_sigs != observed_sigs:
                ctype = "planned_vs_observed_drift"
                sev = "high"
            elif len(dims) > 1:
                ctype = "unit_dimension_mismatch"
                sev = "high"
            elif stages == ["planned"]:
                ctype = "cross_config_conflict"
                sev = "high"
            else:
                ctype = "cross_run_variance"
                sev = "medium"

            conflicts.append({
                "parameter": k,
                "conflict_type": ctype,
                "severity": sev,
                "raw_values": raw_vals,
                "origin_stages": stages,
                "planned_values": sorted({o["raw_value"] for o in uniq if o["origin_stage"] == "planned"}),
                "observed_values": sorted({o["raw_value"] for o in uniq if o["origin_stage"] == "observed"}),
                "occurrences": uniq,
            })

    return {
        "scanned_files": scanned_files,
        "parameter_count": len(dedup_params),
        "parameters": dedup_params,
        "conflicts": conflicts,
        "equivalent_units_no_conflict": equivalent_units,
        "artifact_numbers": sorted(artifact_numbers_raw),
        "artifact_canonical_quantities": sorted([list(x) for x in artifact_canonical_sigs]),
    }


def render_param_table(facts: dict[str, Any]) -> str:
    lines = [
        "| Parameter | Planned Value(s) | Observed Value(s) | Canonical (SI) | Source(s) | Status |",
        "|---|---|---|---|---|---|",
    ]
    conflict_map = {c["parameter"]: c["conflict_type"] for c in facts.get("conflicts", [])}
    equiv_set = {e["parameter"] for e in facts.get("equivalent_units_no_conflict", [])}

    for k, occs in (facts.get("parameters") or {}).items():
        p_vals = ", ".join(sorted({o["raw_value"] for o in occs if o["origin_stage"] == "planned"})) or "-"
        o_vals = ", ".join(sorted({o["raw_value"] for o in occs if o["origin_stage"] == "observed"})) or "-"
        canon = "-"
        for o in occs:
            if o.get("is_numeric"):
                cu = o.get("canonical_unit", "")
                canon = f"{o['canonical_value_exact']} {cu}".strip()
                break
        srcs = ", ".join(o["source"] for o in occs[:4])
        if k in conflict_map:
            status = f"CONFLICT ({conflict_map[k]})"
        elif k in equiv_set:
            status = "EQUIVALENT_UNITS"
        else:
            status = "OK"
        lines.append(f"| `{k}` | `{p_vals}` | `{o_vals}` | `{canon}` | `{srcs}` | {status} |")
    return "\n".join(lines) + "\n"


def _infer_missing_field(line: str, explicit_tag: str | None) -> str:
    if explicit_tag and explicit_tag.strip():
        return explicit_tag.strip()
    # Look for "field_name: [MISSING..." or "| `field_name` | [MISSING..."
    m_tbl = re.search(r"\|\s*`?([A-Za-z0-9_\-\s\u4e00-\u9fff]{2,36})`?\s*\|[^|]*\[MISSING:", line)
    if m_tbl:
        return m_tbl.group(1).strip()
    m_kv = re.search(r"([A-Za-z0-9_\-\u4e00-\u9fff]{2,36})\s*[:=：]\s*\[MISSING:", line)
    if m_kv:
        return m_kv.group(1).strip()
    return "unspecified_field"


def audit_draft(
    facts: dict[str, Any],
    draft: str,
    case_doc: dict[str, Any] | None = None,
    result_doc: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit drafted Methods & Experiments against 6 pillars, exact SI provenance, leakage red flags, and clarification queue."""
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Six mandatory reproducibility pillars
    pillar_coverage: dict[str, bool] = {}
    for pname, pat in MANDATORY_PILLARS:
        ok = bool(pat.search(draft))
        pillar_coverage[pname] = ok
        if not ok:
            errors.append(f"Missing mandatory reproducibility pillar: {pname}")

    # 2. Unaddressed cross-file & planned-vs-observed conflicts
    unaddressed_conflicts: list[dict[str, Any]] = []
    draft_low = draft.lower()
    for c in facts.get("conflicts") or []:
        p = c["parameter"]
        if p not in draft_low and p.replace("_", " ") not in draft_low:
            unaddressed_conflicts.append(c)
            warnings.append(
                f"Unaddressed {c['conflict_type']} on '{p}' "
                f"(planned={c.get('planned_values')}, observed={c.get('observed_values')})."
            )

    # 3. Ungrounded prose-number detector (exact Fraction + SI equivalence aware!)
    known_canon: set[tuple[str, str]] = {
        (str(pair[0]), str(pair[1])) for pair in (facts.get("artifact_canonical_quantities") or [])
    }
    known_raw_fracs: set[str] = set()
    for n_str in facts.get("artifact_numbers") or []:
        try:
            known_raw_fracs.add(frac_to_clean_str(Fraction(n_str)))
        except Exception:
            pass

    ungrounded_prose_numbers: list[dict[str, Any]] = []
    seen_ungrounded: set[tuple[int, str]] = set()
    if known_canon or known_raw_fracs:
        for lineno, line in enumerate(draft.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            # Strip code-style provenance paths like config.yaml:12 or run_01.log:4 so line numbers aren't flagged
            clean_line = re.sub(r"[A-Za-z0-9_./\-]+\.[a-zA-Z]{1,6}:\d+", " ", line)
            for m in QTY_INLINE_RE.finditer(clean_line):
                num_s = m.group(1)
                unit_s = m.group(2) or ""
                raw_tok = f"{num_s}%" if unit_s == "%" else (f"{num_s} {unit_s}".strip() if unit_s else num_s)
                prefix = clean_line[: m.start()]
                if IGNORE_PROSE_NUM_CTX_RE.search(prefix):
                    continue
                # Skip bare citation years like (2024) or [2024]
                if not unit_s and re.fullmatch(r"(?:19|20)\d{2}", num_s):
                    after = clean_line[m.end() : m.end() + 2]
                    if prefix.endswith(("(", "[", ", ")) or after.startswith((")", "]")):
                        continue
                # Skip trivial small bare integers 0..10 and 100 ONLY when dimensionless (no unit!)
                if not unit_s and re.fullmatch(r"\d+", num_s) and (int(num_s) <= 10 or int(num_s) == 100):
                    continue

                pq = parse_quantity(raw_tok)
                if pq is None:
                    continue
                is_grounded = False
                if (pq["dimension"], pq["canonical_fraction"]) in known_canon:
                    is_grounded = True
                elif not unit_s and pq["raw_fraction"] in known_raw_fracs:
                    is_grounded = True
                elif unit_s == "%" and pq["raw_fraction"] in known_raw_fracs:
                    is_grounded = True
                elif unit_s == "%":
                    # Also match decimal fraction in artifacts (e.g. 91.2% matches 0.912)
                    try:
                        dec_frac = frac_to_clean_str(Fraction(num_s) / Fraction(100))
                        if dec_frac in known_raw_fracs or ("dimensionless", dec_frac) in known_canon:
                            is_grounded = True
                    except Exception:
                        pass

                if not is_grounded and (lineno, raw_tok) not in seen_ungrounded:
                    seen_ungrounded.add((lineno, raw_tok))
                    ungrounded_prose_numbers.append({
                        "line": lineno,
                        "raw_text": raw_tok,
                        "dimension": pq["dimension"],
                        "canonical_value_exact": pq["canonical_fraction"],
                        "canonical_unit": pq["canonical_unit"],
                        "context": stripped[:140],
                    })

    if ungrounded_prose_numbers:
        sample_vals = [x["raw_text"] for x in ungrounded_prose_numbers[:10]]
        warnings.append(
            f"Found {len(ungrounded_prose_numbers)} ungrounded prose number(s) with no match in source/log facts: {sample_vals}"
        )

    # 4. Train/val/test leakage & separation detector
    leakage_warnings: list[dict[str, Any]] = []
    for lineno, line in enumerate(draft.splitlines(), start=1):
        for kind, pat in LEAKAGE_PATTERNS:
            if pat.search(line):
                leakage_warnings.append({"kind": kind, "line": lineno, "context": line.strip()[:140]})
                warnings.append(f"Data leakage red flag ({kind}) at line {lineno}: {line.strip()[:100]}")

    if ("train" in draft_low or "训练" in draft) and not re.search(r"\b(test|eval|validation|val)\b|测试|验证|评估", draft, re.I):
        leakage_warnings.append({"kind": "missing_eval_separation", "line": 0, "context": "Training protocol described without explicit validation/test separation."})
        warnings.append("Training is mentioned without explicit validation/test protocol separation.")

    # 5. Boilerplate limitations warning
    if BOILERPLATE_LIMITATION_RE.search(draft):
        warnings.append("Generic boilerplate limitation phrase detected; replace with concrete failure modes and operating bounds.")

    # 6. Structured author clarification queue from [MISSING: author_confirm] + unresolved conflicts
    clarification_questions: list[dict[str, Any]] = []
    q_idx = 1
    seen_fields: set[str] = set()
    for lineno, line in enumerate(draft.splitlines(), start=1):
        for mm in MISSING_MARKER_RE.finditer(line):
            field = _infer_missing_field(line, mm.group(1))
            if field in seen_fields:
                continue
            seen_fields.add(field)
            clarification_questions.append({
                "question_id": f"Q{q_idx}",
                "severity": "blocking",
                "field": field,
                "line": lineno,
                "reason": "Marked [MISSING: author_confirm] in draft because value was absent from provided artifacts.",
                "source_context": line.strip()[:140],
                "question": f"Please confirm the exact value, unit, and source provenance for '{field}' (line {lineno}).",
            })
            q_idx += 1

    for c in facts.get("conflicts") or []:
        if c["conflict_type"] in ("planned_vs_observed_drift", "cross_config_conflict", "unit_dimension_mismatch"):
            field = c["parameter"]
            if field in seen_fields:
                continue
            seen_fields.add(field)
            clarification_questions.append({
                "question_id": f"Q{q_idx}",
                "severity": "blocking",
                "field": field,
                "line": None,
                "reason": f"Detected {c['conflict_type']} across input artifacts: planned={c.get('planned_values')}, observed={c.get('observed_values')}.",
                "source_context": ", ".join(o["source"] for o in c["occurrences"][:4]),
                "question": f"Which value of '{field}' governed the final reported experiments (planned={c.get('planned_values')} vs observed={c.get('observed_values')})?",
            })
            q_idx += 1

    # 7. Optional Harbor output_contract basic check (full recursive check via verify_contract.py)
    if case_doc and result_doc is not None:
        oc = case_doc.get("output_contract")
        reqs = oc.get("required_fields", []) if isinstance(oc, dict) else []
        for rf in reqs:
            if rf not in result_doc:
                errors.append(f"Missing output_contract field in result.json: {rf}")

    return {
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "pillar_coverage": pillar_coverage,
        "errors": errors,
        "warnings": warnings,
        "ungrounded_prose_numbers": ungrounded_prose_numbers,
        "unaddressed_conflicts": [c["parameter"] for c in unaddressed_conflicts],
        "leakage_warnings": leakage_warnings,
        "author_clarification_questions": clarification_questions,
    }


def run_self_test() -> int:
    """Adversarial self-test covering SI Fraction equivalence, genuine conflicts, planned vs observed separation, ungrounded prose numbers, leakage red flags, and clarification queue."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "logs").mkdir()
        (p / "config.yaml").write_text(
            "timeout: 6 s\n"
            "weight_decay: 0.001\n"
            "lr: 1e-4\n"
            "window: 6 s\n"
            "batch_size: 64\n"
            "epochs: 50\n",
            encoding="utf-8",
        )
        (p / "logs" / "run_01.log").write_text(
            "[INFO] timeout=6000 ms weight_decay=1e-3 lr=3e-4 window=12 s batch_size=64 val_acc=0.912\n",
            encoding="utf-8",
        )

        facts = extract_facts(p)
        equiv_keys = {e["parameter"] for e in facts["equivalent_units_no_conflict"]}
        conflict_map = {c["parameter"]: c for c in facts["conflicts"]}

        # 1. Exact SI equivalence: 6 s == 6000 ms AND 0.001 == 1e-3 -> NO conflict!
        assert "timeout" in equiv_keys and "timeout" not in conflict_map, f"Expected timeout equivalence: {facts}"
        assert "weight_decay" in equiv_keys and "weight_decay" not in conflict_map, f"Expected weight_decay equivalence: {facts}"

        # 2. Real conflicts & planned vs observed separation: lr (1e-4 vs 3e-4) and window (6 s vs 12 s)
        assert "learning_rate" in conflict_map and conflict_map["learning_rate"]["conflict_type"] == "planned_vs_observed_drift", conflict_map
        assert "window" in conflict_map and conflict_map["window"]["conflict_type"] == "planned_vs_observed_drift", conflict_map
        lr_stages = {o["origin_stage"] for o in facts["parameters"]["learning_rate"]}
        assert lr_stages == {"planned", "observed"}, lr_stages

        # 3. Clean grounded draft covering all 6 pillars + [MISSING: author_confirm]
        good_draft = (
            "## Problem and Method\nStep 1: Preprocess input sequence -> encode -> stop at 50 epochs.\n"
            "## Dataset and Splits\nTrain/validation/test split; sample_count: [MISSING: author_confirm].\n"
            "## Baselines and Fair Budget\nCompare against matched-budget baseline with identical compute.\n"
            "## Hyperparameters and Seeds\n"
            "learning_rate=3e-4 observed in run_01.log (planned 1e-4 in config.yaml), batch_size=64, "
            "weight_decay=0.001, timeout=6 s (logged as 6000 ms), window=12 s vs planned 6 s. "
            "random_seed: [MISSING: author_confirm].\n"
            "## Metrics and Statistics\nValidation accuracy reached 91.2%; statistical significance test: [MISSING: author_confirm].\n"
            "## Compute and Environment\nHardware GPU model: [MISSING: author_confirm]; failure bound above 50 epochs.\n"
        )
        r_ok = audit_draft(facts, good_draft)
        assert r_ok["passed"], f"Expected pass, got {r_ok}"
        assert len(r_ok["ungrounded_prose_numbers"]) == 0, f"Unexpected ungrounded numbers: {r_ok['ungrounded_prose_numbers']}"
        assert len(r_ok["leakage_warnings"]) == 0, r_ok["leakage_warnings"]
        assert len(r_ok["author_clarification_questions"]) >= 4, r_ok["author_clarification_questions"]

        # 4. Adversarial draft with ungrounded numbers (60 s, 99.7%), data leakage, and missing pillars
        bad_draft = (
            "## Method\nWe trained with timeout 60 s and achieved 99.7% accuracy.\n"
            "Hyperparameters were tuned on the test set to maximize score.\n"
            "Future work will improve performance.\n"
        )
        r_bad = audit_draft(facts, bad_draft)
        assert not r_bad["passed"] and r_bad["error_count"] >= 3, r_bad
        ug_texts = {u["raw_text"] for u in r_bad["ungrounded_prose_numbers"]}
        assert "60 s" in ug_texts and "99.7%" in ug_texts, ug_texts
        assert any(lw["kind"] == "test_set_tuning_leakage" for lw in r_bad["leakage_warnings"]), r_bad["leakage_warnings"]

    print("methods_extractor_auditor.py V3 self-test PASSED")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Methods & Experiments fact extractor (planned vs observed + SI Fraction equivalence) & 6-pillar auditor (Writing-09 V3).")
    sub = ap.add_subparsers(dest="cmd")

    p_ex = sub.add_parser("extract", help="Extract parameters (planned vs observed), SI equivalences, and conflicts with file:line provenance")
    p_ex.add_argument("--input-dir", required=True, help="Directory containing source configs, code, scripts, logs, and notes")
    p_ex.add_argument("--out-json", required=True, help="Path to write extracted_facts.json")
    p_ex.add_argument("--out-table", help="Optional path to write provenance Markdown parameter table")

    p_au = sub.add_parser("audit", help="Audit drafted Methods & Experiments section against extracted facts")
    p_au.add_argument("--facts", required=True, help="Path to extracted_facts.json")
    p_au.add_argument("--draft", required=True, help="Path to drafted Methods & Experiments file (.md or .tex)")
    p_au.add_argument("--case", help="Optional path to /input/case.json")
    p_au.add_argument("--result", help="Optional path to /app/output/result.json")
    p_au.add_argument("--report", help="Optional path to write audit_report.json")

    ap.add_argument("--self-test", action="store_true", help="Run built-in adversarial self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    if args.cmd == "extract":
        facts = extract_facts(Path(args.input_dir))
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8")
        if args.out_table:
            Path(args.out_table).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_table).write_text(render_param_table(facts), encoding="utf-8")
        print(
            f"Scanned {len(facts['scanned_files'])} files, {facts['parameter_count']} params, "
            f"{len(facts['conflicts'])} conflicts, {len(facts['equivalent_units_no_conflict'])} SI equivalences."
        )
        return 0

    if args.cmd == "audit":
        facts = json.loads(Path(args.facts).read_text(encoding="utf-8"))
        draft = Path(args.draft).read_text(encoding="utf-8", errors="replace")
        c_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig")) if args.case and Path(args.case).is_file() else None
        r_doc = json.loads(Path(args.result).read_text(encoding="utf-8-sig")) if args.result and Path(args.result).is_file() else None
        rep = audit_draft(facts, draft, c_doc, r_doc)
        txt = json.dumps(rep, ensure_ascii=False, indent=2)
        if args.report:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(txt, encoding="utf-8")
        print(txt)
        return 0 if rep["passed"] else 1

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
