#!/usr/bin/env python3
"""Zero-dependency Methods & Experiments extractor/auditor (Writing-09 red candidate).

Directly reads an arbitrary input directory; preserves V3/V4 exact-Fraction provenance.
Heuristic findings are warnings (rc=0). HARD_ERROR is reserved for real output-contract
failures, ungrounded experimental numbers, and same-scope numeric contradictions.
"""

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

SCAN_EXTS = {
    ".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".py", ".sh", ".bash",
    ".log", ".out", ".txt", ".md", ".csv", ".tsv",
}
SKIP_DIRS = {"__pycache__", ".git", ".venv", "venv", "node_modules", ".idea", ".mypy_cache"}
BOOLEAN_STRINGS = {"true": "true", "false": "false", "yes": "true", "no": "false", "on": "true", "off": "false"}
PLANNED_FILE_RE = re.compile(
    r"(?:^|[/\\_\-])(?:config|configs|configuration|params?|grid|plan|planned|sweep|train|training|default|defaults|settings?)(?:$|[/\\_\-.])",
    re.I,
)
MULTI_RUN_PATH_RE = re.compile(
    r"(?:^|[/\\_\-])(?:runs?|seeds?|sweeps?|grid|results?|metrics?|logs?|benchmarks?|experiments?)(?:$|[/\\_\-.])",
    re.I,
)
RUN_ID_RE = re.compile(
    r"(?:^|[/\\_\-\s])((?:run|seed|trial|repeat|fold|experiment|exp|job)[_\-]?[A-Za-z0-9]+)(?:$|[/\\_\-.])",
    re.I,
)

KEY_ALIASES = {
    "lr": "learning_rate",
    "learning-rate": "learning_rate",
    "learning rate": "learning_rate",
    "init_lr": "learning_rate",
    "base_lr": "learning_rate",
    "bs": "batch_size",
    "batch-size": "batch_size",
    "batch size": "batch_size",
    "train_batch_size": "batch_size",
    "per_device_train_batch_size": "batch_size",
    "eval_batch_size": "eval_batch_size",
    "seed": "random_seed",
    "random_state": "random_seed",
    "n_repeats": "repeats",
    "num_runs": "repeats",
    "random-seed": "random_seed",
    "random seed": "random_seed",
    "epoch": "epochs",
    "num_epochs": "epochs",
    "max_epochs": "epochs",
    "wd": "weight_decay",
    "weight-decay": "weight_decay",
    "weight decay": "weight_decay",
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
QTY_GROUP_PAT = rf"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)(?:\s*({UNIT_ALTERNATION})(?![A-Za-z0-9_/]))?"
CSV_QUANTITY_RE = re.compile(
    rf"^\s*({QTY_GROUP_PAT})(?:\s*(?:±|\+/-)\s*({QTY_GROUP_PAT}))?\s*$"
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

# 6 Mandatory Reproducibility Pillars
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

# Benign structural/reference exemptions retained from V4 to reduce false positives.
FILE_LINE_REF_RE = re.compile(r"[A-Za-z0-9_./\-]+\.[a-zA-Z]{1,6}:\d+")
SECTION_OBJ_REF_RE = re.compile(
    r"\b(?:Sections?|Secs?\.|Tables?|Tabs?\.|Figures?|Figs?\.|Eqs?\.|Equations?|Steps?|Algorithms?|Algs?\.|Appendix|Appendices|Listings?|Phases?|Passes|Pass|Pillars?|Stages?|Cases?|Parts?|Questions?|Q)\s*"
    r"\(?[A-Z]?\d+(?:\.\d+)*\)?(?:\s*(?:and|&|,|[-–—])\s*\(?[A-Z]?\d+(?:\.\d+)*\)?)*",
    re.I,
)
ZH_OBJ_REF_RE = re.compile(r"(?:第\s*\d+(?:\.\d+)*\s*[章节步阶段项条]|(?:表|图|公式|步骤|算法|支柱)\s*\d+(?:\.\d+)*)")
MULTI_DOT_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])\d+\.\d+\.\d+(?:\.\d+)*\b")
CITATION_BRACKET_RE = re.compile(r"\[\s*\d+(?:\s*[-–—,]\s*\d+)*\s*\]")
LIST_MARKER_RE = re.compile(r"^\s*(?:>\s*)?(?:\(\d+\)|\d+[.)、]|（\d+）)\s+")
TABLE_INDEX_CELL_RE = re.compile(r"^\s*\|\s*\d+\s*\|")
STRUCTURAL_NOUN_AFTER_RE = re.compile(
    r"^\s*(?:pillars?|splits?|stages?|steps?|tables?|figures?|sections?|phases?|parts?|items?|checks?|columns?|rows?|questions?|cases?|rules?|modes?|tables|支柱|阶段|步骤|划分|表|图|节|项|列|行|问题|规则)\b",
    re.I,
)
IGNORE_PROSE_NUM_CTX_RE = re.compile(
    r"(?:^\s*#{1,6}\s|^\s*\d+[.)]\s|\b(?:Step|Table|Tab\.|Figure|Fig\.|Eq\.|Equation|Section|Sec\.|Appendix|Algorithm|Alg\.|Listing|Phase|Pass|Pillar|Stage|Version|v|Q)\s*\(?$|\[\s*$)",
    re.I,
)

# Markdown table parsing helpers
MD_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$")
NON_VALUE_COL_HDR_RE = re.compile(r"\b(canonical|source|provenance|file|status|verdict|scope|notes?|comment|trigger|impact|boundary|description|operation|condition)\b|规范|来源|出处|状态|说明|备注|条件|边界", re.I)
EXACT_FRAC_RE = re.compile(rf"(?<![A-Za-z0-9_.\-])(\d+)/(\d+)(?:\s*({UNIT_ALTERNATION})(?![A-Za-z0-9_/]))?")

STOP_KEYS = {
    "import", "from", "def", "class", "return", "if", "else", "elif", "for", "while", "try", "except",
    "true", "false", "none", "null", "http", "https", "file", "line", "note", "todo", "echo", "export",
    "step", "item", "parameter", "baseline", "metric", "status", "source", "scope",
}


def norm_param_name(k: str) -> str:
    low = re.sub(r"\s+", "_", k.strip().strip("`*_\"'").lower()).replace("-", "_")
    low = re.sub(r"_+", "_", low).strip("_")
    leaf = low.split(".")[-1]
    return KEY_ALIASES.get(low, KEY_ALIASES.get(leaf, low))


def frac_to_clean_str(f: Fraction) -> str:
    if f.denominator == 1:
        return str(f.numerator)
    return f"{f.numerator}/{f.denominator}"


def parse_quantity(raw_str: str) -> dict[str, Any] | None:
    """Parse a numeric value (with optional SI unit) into exact canonical Fraction."""
    s = raw_str.strip().strip("\"',;`*")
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


def parse_csv_quantity(raw: str) -> str | None:
    """Extract the central exact quantity from a CSV cell; blanks remain missing."""
    match = CSV_QUANTITY_RE.match(raw)
    if not match:
        return None
    return match.group(1).strip()


def quantity_equiv_sigs(pq: dict[str, Any]) -> set[tuple[str, str]]:
    """Return canonical exact-Fraction signature(s) for SI & percent/decimal equivalence matching."""
    sigs: set[tuple[str, str]] = {(pq["dimension"], pq["canonical_fraction"])}
    if pq["unit"] == "%":
        try:
            dec_frac = frac_to_clean_str(Fraction(pq["numeric_str"]) / Fraction(100))
            sigs.add(("dimensionless", dec_frac))
        except Exception:
            pass
    elif pq["dimension"] == "dimensionless":
        try:
            pct_frac = frac_to_clean_str(Fraction(pq["numeric_str"]) * Fraction(100))
            sigs.add(("percent", pct_frac))
        except Exception:
            pass
    return sigs


def classify_origin_stage(rel_path: str, ext: str, line_text: str = "") -> str:
    """Classify source role without treating a path label as a scientific fact."""
    if ext in {".log", ".out"}:
        return "observed"
    if re.search(r"(?:^|[/\\_\-])(?:planned?|configs?|grid|sweep)(?:$|[/\\_\-.])", rel_path, re.I):
        return "planned"
    if OBSERVED_PATH_RE.search(rel_path):
        return "observed"
    if ext in {".csv", ".tsv"} and not re.search(r"config|param|grid|plan|sweep", rel_path, re.I):
        return "observed"
    if ext in {".txt", ".md"} and line_text and OBSERVED_LINE_RE.search(line_text):
        return "observed"
    return "planned"


def _run_scope(rel_path: str, source: str = "") -> str:
    """Best-effort execution scope; unknown scopes are mixed only with explicit warnings."""
    probe = f"{rel_path} {source}"
    match = RUN_ID_RE.search(probe)
    return match.group(1).lower() if match else "default"


def _comparison_scope(rel_path: str, stage: str, source: str = "", section: str = "") -> tuple[str, str, str]:
    """Return (comparison_class, run scope, section) for conservative grouping.

    Different executions are compared as variations, not contradictions; an unknown
    scope remains explicitly marked ``default`` for manual review.
    """
    low = f"{rel_path} {source}".lower()
    multi = bool(MULTI_RUN_PATH_RE.search(rel_path)) or bool(re.search(r"\[.*(?:seed|run|trial|sweep)", low))
    planned_multi = stage == "planned" and (
        multi or bool(re.search(r"(?:^|[/\\_\-])(?:planned?|grid|sweep)(?:$|[/\\_\-.])", rel_path, re.I))
    )
    observed_multi = stage == "observed" and (multi or Path(rel_path).suffix.lower() in {".csv", ".tsv"})
    is_multi = planned_multi or observed_multi
    return ("multi_setting" if is_multi else "single_setting", _run_scope(rel_path, source), section or "default")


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
        val_clean = raw_val.strip().strip("\"',;`*")
        if not val_clean:
            return
        val_clean = BOOLEAN_STRINGS.get(val_clean.lower(), val_clean)
        q = parse_quantity(val_clean)
        source_hint = source
        source_locator = source.split(" ", 1)[0]
        rel_path = source_locator.rsplit(":", 1)[0]
        comparison_class, run_scope, _ = _comparison_scope(rel_path, stage, source_hint)
        rec: dict[str, Any] = {
            "raw_value": val_clean,
            "origin_stage": stage,
            "source": source_locator,
            "comparison_class": comparison_class,
            "run_scope": run_scope,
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

        # 2. Delimited wide/missing tables: empty cells never become zero/false.
        if ext in {".csv", ".tsv"}:
            try:
                delimiter = "\t" if ext == ".tsv" else ","
                rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
                if len(rows) >= 2:
                    headers = [h.strip().lstrip("\ufeff") for h in rows[0]]
                    for r_idx, row in enumerate(rows[1:], start=2):
                        row_scope = ""
                        for scope_header in ("run_id", "run", "seed", "trial", "fold"):
                            if scope_header in headers:
                                cell_index = headers.index(scope_header)
                                if cell_index < len(row) and row[cell_index].strip():
                                    row_scope = f"run_{row[cell_index].strip()}"
                                    break
                        for col_i, cell in enumerate(row):
                            if col_i < len(headers) and headers[col_i]:
                                cell_s = parse_csv_quantity(cell)
                                if cell_s is not None:
                                    add_record(norm_param_name(headers[col_i]), cell_s, file_stage, f"{rel}:{r_idx} {row_scope}")
            except (csv.Error, UnicodeError):
                # Malformed text is surfaced by scan coverage, never converted into a fact.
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

    # Deduplicate and compare exact canonical signatures by conservative execution scope.
    dedup_params: dict[str, list[dict[str, Any]]] = {}
    conflicts: list[dict[str, Any]] = []
    variations: list[dict[str, Any]] = []
    equivalent_units: list[dict[str, Any]] = []

    def canon_sig(o: dict[str, Any]) -> tuple[str, str]:
        if o["is_numeric"]:
            return (o["canonical_dimension"], o["canonical_value_exact"])
        return ("string", o["raw_value"].lower())

    def conflict_record(k: str, members: list[dict[str, Any]], conflict_type: str) -> dict[str, Any]:
        return {
            "parameter": k,
            "conflict_type": conflict_type,
            "severity": "high",
            "code": "NUMERIC_CONFLICT",
            "raw_values": sorted({o["raw_value"] for o in members}),
            "origin_stages": sorted({o["origin_stage"] for o in members}),
            "planned_values": sorted({o["raw_value"] for o in members if o["origin_stage"] == "planned"}),
            "observed_values": sorted({o["raw_value"] for o in members if o["origin_stage"] == "observed"}),
            "run_scopes": sorted({o.get("run_scope", "default") for o in members}),
            "occurrences": members,
        }

    for k, occs in sorted(raw_records.items()):
        uniq: list[dict[str, Any]] = []
        seen: set[tuple[str, str, str]] = set()
        for o in occs:
            key_tup = (o["raw_value"], o["source"], o["origin_stage"])
            if key_tup not in seen:
                seen.add(key_tup)
                uniq.append(o)
        dedup_params[k] = uniq
        numeric = [o for o in uniq if o["is_numeric"]]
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
            continue

        conflicting_members: list[dict[str, Any]] = []
        single = [o for o in numeric if o.get("comparison_class") == "single_setting"]
        multi = [o for o in numeric if o.get("comparison_class") == "multi_setting"]

        # Same-stage contradictions are hard only in one config scope or one run/file.
        same_scope_groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        for occ in single + [o for o in multi if o["origin_stage"] == "observed" and Path(o["source"].split(":", 1)[0]).suffix.lower() not in {".csv", ".tsv"}]:
            source_file = occ["source"].split(":", 1)[0]
            scope = occ.get("run_scope", "default")
            if occ["origin_stage"] == "planned":
                source_file = "*"
            same_scope_groups.setdefault((occ["origin_stage"], scope, source_file), []).append(occ)
        for (stage, _, _), members in same_scope_groups.items():
            if len({canon_sig(o) for o in members}) > 1:
                conflicting_members.extend(members)
                conflicts.append(conflict_record(
                    k, members, "cross_config_conflict" if stage == "planned" else "same_run_numeric_conflict"
                ))

        # A single planned setting versus a single observed execution exposes real drift.
        # Multi-run/sweep/result-table values are kept as variations, not contradictions.
        planned = [o for o in single if o["origin_stage"] == "planned"]
        observed = [o for o in numeric if o["origin_stage"] == "observed"]
        planned_sigs = {canon_sig(o) for o in planned}
        observed_sigs = {canon_sig(o) for o in observed}
        if planned and len(planned_sigs) == 1 and len(observed_sigs) == 1 and planned_sigs != observed_sigs:
            members = planned + observed
            conflicting_members.extend(members)
            conflicts.append(conflict_record(k, members, "planned_vs_observed_drift"))

        # Non-numeric or explicitly multi-setting differences are reviewable variations.
        covered_ids = {id(o) for o in conflicting_members}
        remaining = [o for o in uniq if id(o) not in covered_ids]
        if remaining and (len({canon_sig(o) for o in remaining}) > 1 or multi):
            variations.append({
                "parameter": k,
                "variation_type": "multi_setting_values" if multi else "non_numeric_or_cross_scope_values",
                "raw_values": sorted({o["raw_value"] for o in remaining}),
                "origin_stages": sorted({o["origin_stage"] for o in remaining}),
                "occurrences": remaining,
            })

    return {
        "scanned_files": scanned_files,
        "parameter_count": len(dedup_params),
        "parameters": dedup_params,
        "conflicts": conflicts,
        "variations": variations,
        "equivalent_units_no_conflict": equivalent_units,
        "artifact_numbers": sorted(artifact_numbers_raw),
        "artifact_canonical_quantities": sorted([list(x) for x in artifact_canonical_sigs]),
    }


def render_param_table(facts: dict[str, Any]) -> str:
    lines = [
        "| Parameter | Planned | Observed | Canonical SI | Scope | Source (`file:line`) | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    conflict_map = {c["parameter"]: c["conflict_type"] for c in facts.get("conflicts", [])}
    equiv_set = {e["parameter"] for e in facts.get("equivalent_units_no_conflict", [])}
    variation_set = {v["parameter"] for v in facts.get("variations", [])}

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
        elif k in variation_set:
            status = "VARIATION (multi-setting/cross-scope)"
        else:
            status = "OK"
        scopes = ", ".join(sorted({o.get("run_scope", "default") for o in occs}))
        lines.append(f"| `{k}` | `{p_vals}` | `{o_vals}` | `{canon}` | `{scopes}` | `{srcs}` | {status} |")
    return "\n".join(lines) + "\n"


def _split_md_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def parse_markdown_table_params(draft: str) -> tuple[dict[str, list[dict[str, Any]]], set[int]]:
    """Parse Markdown tables in draft to extract (param_name -> numeric cell values) and table line numbers."""
    lines = draft.splitlines()
    table_lines: set[int] = set()
    table_params: dict[str, list[dict[str, Any]]] = {}

    i = 0
    n = len(lines)
    while i < n:
        if i + 1 < n and "|" in lines[i] and MD_TABLE_SEP_RE.match(lines[i + 1]):
            headers = _split_md_table_row(lines[i])
            table_lines.add(i + 1)  # 1-based header line
            table_lines.add(i + 2)  # 1-based separator line
            # Identify numeric-value columns (skip Source/Status/Scope/Notes/Condition columns)
            value_col_idxs = [
                ci for ci in range(1, len(headers))
                if not NON_VALUE_COL_HDR_RE.search(headers[ci])
            ]
            if not value_col_idxs and len(headers) > 1:
                value_col_idxs = [1]

            j = i + 2
            while j < n and "|" in lines[j] and lines[j].strip():
                lineno = j + 1
                table_lines.add(lineno)
                cells = _split_md_table_row(lines[j])
                if len(cells) >= 2:
                    raw_key = cells[0].strip().strip("`*_")
                    if raw_key and not re.fullmatch(r"\d+", raw_key):
                        pkey = norm_param_name(raw_key)
                        if pkey and pkey not in STOP_KEYS and re.match(r"^[a-z][a-z0-9_]{1,42}$", pkey):
                            for ci in value_col_idxs:
                                if ci >= len(cells):
                                    continue
                                cell_clean = FILE_LINE_REF_RE.sub(" ", cells[ci])
                                cell_clean = MISSING_MARKER_RE.sub(" ", cell_clean)
                                for qm in QTY_INLINE_RE.finditer(cell_clean):
                                    num_s = qm.group(1)
                                    unit_s = qm.group(2) or ""
                                    raw_tok = f"{num_s}%" if unit_s == "%" else (f"{num_s} {unit_s}".strip() if unit_s else num_s)
                                    pq = parse_quantity(raw_tok)
                                    if pq is not None:
                                        table_params.setdefault(pkey, []).append({
                                            "line": lineno,
                                            "column": headers[ci] if ci < len(headers) else f"col_{ci}",
                                            "raw_value": raw_tok,
                                            "quantity": pq,
                                            "sigs": quantity_equiv_sigs(pq),
                                        })
                j += 1
            i = j
        else:
            i += 1
    return table_params, table_lines


def extract_prose_param_mentions(
    draft: str,
    table_lines: set[int],
    candidate_keys: set[str],
) -> dict[str, list[dict[str, Any]]]:
    """Extract numeric parameter mentions from non-table prose lines for bidirectional reconciliation."""
    prose_params: dict[str, list[dict[str, Any]]] = {}
    # Build patterns for known parameter names (including aliases and space/hyphen variants)
    alias_forms: dict[str, str] = {}
    for k in candidate_keys:
        if k and len(k) >= 2 and k not in STOP_KEYS:
            alias_forms[k] = k
            alias_forms[k.replace("_", " ")] = k
            alias_forms[k.replace("_", "-")] = k
    for ak, canon_k in KEY_ALIASES.items():
        if canon_k in candidate_keys or ak in candidate_keys:
            alias_forms[ak] = canon_k

    # Sort longer forms first to prevent partial prefix matches
    key_pats = sorted({re.escape(f) for f in alias_forms if len(f) >= 2}, key=len, reverse=True)
    prose_kv_re = (
        re.compile(
            rf"(?<![A-Za-z0-9_\-])`?({'|'.join(key_pats)})`?\s*(?:=|[:：]|(?:is|was|of|set\s+to|equals?|to|at|为)\s+)\s*`?{QTY_GROUP_PAT}`?",
            re.IGNORECASE,
        )
        if key_pats
        else None
    )

    for lineno, line in enumerate(draft.splitlines(), start=1):
        if lineno in table_lines:
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        clean = FILE_LINE_REF_RE.sub(" ", line)
        seen_on_line: set[tuple[str, str]] = set()

        # 1. Explicit key=value in prose
        for im in INLINE_KV_RE.finditer(clean):
            nk = norm_param_name(im.group(1))
            pq = parse_quantity(im.group(2))
            if nk and nk not in STOP_KEYS and pq is not None:
                raw_tok = pq["raw_value"]
                if (nk, raw_tok) not in seen_on_line:
                    seen_on_line.add((nk, raw_tok))
                    prose_params.setdefault(nk, []).append({
                        "line": lineno,
                        "raw_value": raw_tok,
                        "quantity": pq,
                        "sigs": quantity_equiv_sigs(pq),
                        "context": stripped[:140],
                    })

        # 2. Natural-language mentions of known parameters ("batch size of 128", "timeout is 6000 ms")
        if prose_kv_re is not None:
            for pm in prose_kv_re.finditer(clean):
                matched_key = pm.group(1).strip().lower()
                nk = alias_forms.get(matched_key, norm_param_name(matched_key))
                num_s = pm.group(2)
                unit_s = pm.group(3) or ""
                raw_tok = f"{num_s}%" if unit_s == "%" else (f"{num_s} {unit_s}".strip() if unit_s else num_s)
                pq = parse_quantity(raw_tok)
                if nk and pq is not None and (nk, raw_tok) not in seen_on_line:
                    seen_on_line.add((nk, raw_tok))
                    prose_params.setdefault(nk, []).append({
                        "line": lineno,
                        "raw_value": raw_tok,
                        "quantity": pq,
                        "sigs": quantity_equiv_sigs(pq),
                        "context": stripped[:140],
                    })

    return prose_params


def _infer_missing_field(line: str, explicit_tag: str | None) -> str:
    if explicit_tag and explicit_tag.strip():
        return explicit_tag.strip()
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
    """Audit drafted Methods & Experiments against 6 pillars, exact SI provenance, table-vs-prose consistency, leakage red flags, and clarification queue."""
    hard_errors: list[dict[str, Any]] = []
    warnings: list[str] = []

    # 1. Six mandatory reproducibility pillars
    pillar_coverage: dict[str, bool] = {}
    for pname, pat in MANDATORY_PILLARS:
        ok = bool(pat.search(draft))
        pillar_coverage[pname] = ok
        if not ok:
            warnings.append(f"HEURISTIC missing_pillar: {pname}; author review required (not a hard failure).")

    # 2. Unaddressed cross-file & planned-vs-observed conflicts
    unaddressed_conflicts: list[dict[str, Any]] = []
    draft_low = draft.lower()
    for c in facts.get("conflicts") or []:
        p = c["parameter"]
        hard_errors.append({
            "code": "NUMERIC_CONFLICT",
            "parameter": p,
            "conflict_type": c.get("conflict_type"),
            "message": f"Same-scope numeric contradiction for '{p}': {c.get('raw_values')}",
            "occurrences": c.get("occurrences", []),
        })
        if p not in draft_low and p.replace("_", " ") not in draft_low:
            unaddressed_conflicts.append(c)
            warnings.append(
                f"Unaddressed {c['conflict_type']} on '{p}' "
                f"(planned={c.get('planned_values')}, observed={c.get('observed_values')})."
            )

    # 3. Bidirectional Markdown Table-vs-Prose & Table-vs-Facts Numeric Reconciliation (V4)
    facts_params: dict[str, list[dict[str, Any]]] = facts.get("parameters") or {}
    table_params, table_lines = parse_markdown_table_params(draft)
    candidate_keys = set(table_params.keys()) | set(facts_params.keys())
    prose_params = extract_prose_param_mentions(draft, table_lines, candidate_keys)

    table_vs_prose_conflicts: list[dict[str, Any]] = []
    seen_tvp: set[tuple[str, str, int]] = set()
    for pkey, t_entries in sorted(table_params.items()):
        t_sigs: set[tuple[str, str]] = set()
        for te in t_entries:
            t_sigs |= te["sigs"]
        t_raws = sorted({te["raw_value"] for te in t_entries})
        t_lines_list = sorted({te["line"] for te in t_entries})

        # Facts values for context
        f_occs = facts_params.get(pkey) or []
        f_raws = sorted({o["raw_value"] for o in f_occs})
        f_sigs: set[tuple[str, str]] = set()
        for o in f_occs:
            if o.get("is_numeric"):
                pq_f = parse_quantity(o["raw_value"])
                if pq_f is not None:
                    f_sigs |= quantity_equiv_sigs(pq_f)

        # 3a. Cross-check draft prose vs draft table (exact Fraction SI equivalence!)
        for pe in prose_params.get(pkey, []):
            if not (pe["sigs"] & t_sigs):
                dedup_k = (pkey, pe["raw_value"], pe["line"])
                if dedup_k not in seen_tvp:
                    seen_tvp.add(dedup_k)
                    conflict_rec = {
                        "parameter": pkey,
                        "table_values": t_raws,
                        "table_lines": t_lines_list,
                        "prose_value": pe["raw_value"],
                        "prose_line": pe["line"],
                        "facts_values": f_raws,
                        "context": pe["context"],
                        "reason": (
                            f"Table reports {t_raws} (line(s) {t_lines_list}) while prose reports "
                            f"'{pe['raw_value']}' (line {pe['line']}) for '{pkey}' (not SI-equivalent)."
                        ),
                    }
                    table_vs_prose_conflicts.append(conflict_rec)
                    hard_errors.append({"code": "NUMERIC_CONFLICT", "parameter": pkey, **conflict_rec})
                    warnings.append(f"HARD numeric table-vs-prose conflict on '{pkey}': {conflict_rec['reason']}")

        # 3b. Cross-check draft table vs extracted_facts.json for parameter-value swap detection
        if f_sigs:
            for te in t_entries:
                if not (te["sigs"] & f_sigs):
                    hard_errors.append({
                        "code": "UNGROUNDED_NUMBER", "parameter": pkey, "line": te["line"],
                        "raw_text": te["raw_value"], "facts_values": f_raws,
                        "message": f"Table value for '{pkey}' has no matching value in artifacts.",
                    })
                    warnings.append(
                        f"HARD table-vs-facts mismatch on '{pkey}' at line {te['line']}: "
                        f"table has '{te['raw_value']}' while source artifacts record {f_raws}."
                    )

    # 4. Ungrounded prose-number detector (exact Fraction + SI equivalence + V4 benign exemptions!)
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
            if not stripped or stripped.startswith("#") or MD_TABLE_SEP_RE.match(stripped):
                continue
            # Strip benign non-experimental numeric constructs before scanning
            clean_line = FILE_LINE_REF_RE.sub(" ", line)
            clean_line = LIST_MARKER_RE.sub(" ", clean_line)
            clean_line = TABLE_INDEX_CELL_RE.sub("| |", clean_line)
            clean_line = SECTION_OBJ_REF_RE.sub(" ", clean_line)
            clean_line = ZH_OBJ_REF_RE.sub(" ", clean_line)
            clean_line = CITATION_BRACKET_RE.sub(" ", clean_line)
            clean_line = MULTI_DOT_NUM_RE.sub(" ", clean_line)

            # Exempt grounded exact-fraction representations (e.g., 3/10000 or 1/1000 from Canonical SI column)
            def _blank_grounded_frac(fm: re.Match[str]) -> str:
                num_i, den_i = int(fm.group(1)), int(fm.group(2))
                unit_f = fm.group(3) or ""
                if den_i == 0:
                    return fm.group(0)
                fval = Fraction(num_i, den_i)
                fstr = frac_to_clean_str(fval)
                if unit_f and unit_f in UNIT_TABLE:
                    dim_f, _, mult_f = UNIT_TABLE[unit_f]
                    if (dim_f, frac_to_clean_str(fval * mult_f)) in known_canon:
                        return " "
                elif fstr in known_raw_fracs or ("dimensionless", fstr) in known_canon:
                    return " "
                return fm.group(0)

            clean_line = EXACT_FRAC_RE.sub(_blank_grounded_frac, clean_line)

            for m in QTY_INLINE_RE.finditer(clean_line):
                num_s = m.group(1)
                unit_s = m.group(2) or ""
                raw_tok = f"{num_s}%" if unit_s == "%" else (f"{num_s} {unit_s}".strip() if unit_s else num_s)
                prefix = clean_line[: m.start()]
                suffix = clean_line[m.end() :]
                if IGNORE_PROSE_NUM_CTX_RE.search(prefix):
                    continue
                # Exempt calendar years 1990-2030 when dimensionless (no unit)
                if not unit_s and re.fullmatch(r"\d{4}", num_s):
                    yr = int(num_s)
                    if 1990 <= yr <= 2030:
                        continue
                # Exempt bare citation years outside 1990-2030 inside parens/brackets e.g. (1986)
                if not unit_s and re.fullmatch(r"(?:19|20)\d{2}", num_s):
                    if prefix.endswith(("(", "[", ", ")) or suffix.startswith((")", "]")):
                        continue
                # Exempt structural document/workflow counts ("6 pillars", "3 splits", "2 stages", "12 columns")
                if not unit_s and re.fullmatch(r"\d+", num_s) and STRUCTURAL_NOUN_AFTER_RE.match(suffix):
                    continue
                # Exempt trivial small bare integers 0..10 and 100 ONLY when dimensionless (no unit!)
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
                    try:
                        dec_frac = frac_to_clean_str(Fraction(num_s) / Fraction(100))
                        if dec_frac in known_raw_fracs or ("dimensionless", dec_frac) in known_canon:
                            is_grounded = True
                    except Exception:
                        pass

                if not is_grounded and (lineno, raw_tok) not in seen_ungrounded:
                    seen_ungrounded.add((lineno, raw_tok))
                    rec = {
                        "line": lineno,
                        "raw_text": raw_tok,
                        "dimension": pq["dimension"],
                        "canonical_value_exact": pq["canonical_fraction"],
                        "canonical_unit": pq["canonical_unit"],
                        "context": stripped[:140],
                    }
                    ungrounded_prose_numbers.append(rec)
                    hard_errors.append({"code": "UNGROUNDED_NUMBER", **rec})

    if ungrounded_prose_numbers:
        sample_vals = [x["raw_text"] for x in ungrounded_prose_numbers[:10]]
        warnings.append(
            f"Found {len(ungrounded_prose_numbers)} ungrounded prose number(s) with no match in source/log facts: {sample_vals}"
        )

    # 5. Train/val/test leakage & separation detector
    leakage_warnings: list[dict[str, Any]] = []
    for lineno, line in enumerate(draft.splitlines(), start=1):
        for kind, pat in LEAKAGE_PATTERNS:
            if pat.search(line):
                leakage_warnings.append({"kind": kind, "line": lineno, "context": line.strip()[:140]})
                warnings.append(f"Data leakage red flag ({kind}) at line {lineno}: {line.strip()[:100]}")

    if ("train" in draft_low or "训练" in draft) and not re.search(r"\b(test|eval|validation|val)\b|测试|验证|评估", draft, re.I):
        leakage_warnings.append({"kind": "missing_eval_separation", "line": 0, "context": "Training protocol described without explicit validation/test separation."})
        warnings.append("Training is mentioned without explicit validation/test protocol separation.")

    # 6. Boilerplate limitations warning
    if BOILERPLATE_LIMITATION_RE.search(draft):
        warnings.append("Generic boilerplate limitation phrase detected; replace with concrete failure modes and operating bounds.")

    # 7. Structured author clarification queue from [MISSING: author_confirm] + unresolved conflicts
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
        if c["conflict_type"] in ("planned_vs_observed_drift", "cross_config_conflict", "same_run_numeric_conflict", "unit_dimension_mismatch"):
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

    # 8. Exact Harbor contract checks are hard; review-only schema notes are not.
    contract_report: dict[str, Any] | None = None
    if case_doc is not None and result_doc is not None:
        from verify_contract import verify_contract
        contract_report = verify_contract(case_doc, result_doc)
        for detail in contract_report.get("errors", []):
            hard_errors.append({"code": "CONTRACT_ERROR", "message": detail})
        for detail in contract_report.get("review", []):
            warnings.append(f"CONTRACT_REVIEW (rc=0): {detail}")

    error_messages = [e.get("message") or e.get("reason") or str(e) for e in hard_errors]
    return {
        "passed": not hard_errors,
        "rc": 0 if not hard_errors else 1,
        "status": "ok" if not hard_errors else "HARD_ERROR",
        "error_count": len(hard_errors),
        "warning_count": len(warnings),
        "pillar_coverage": pillar_coverage,
        "hard_errors": hard_errors,
        "errors": error_messages,
        "warnings": warnings,
        "contract": contract_report,
        "extraction": {
            "scanned_files": facts.get("scanned_files", []),
            "parameter_count": facts.get("parameter_count", 0),
            "conflicts": facts.get("conflicts", []),
            "equivalent_units_no_conflict": facts.get("equivalent_units_no_conflict", []),
        },
        "variations": facts.get("variations", []),
        "table_vs_prose_conflicts": table_vs_prose_conflicts,
        "ungrounded_prose_numbers": ungrounded_prose_numbers,
        "unaddressed_conflicts": [c["parameter"] for c in unaddressed_conflicts],
        "leakage_warnings": leakage_warnings,
        "author_clarification_questions": clarification_questions,
    }


def run_self_test() -> int:
    """Adversarial self-test covering SI Fraction equivalence, planned/observed drift, table-vs-prose bidirectional reconciliation, benign-number exemptions, ungrounded numbers, leakage red flags, and clarification queue."""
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

        # 3. Clean grounded draft covering all 6 pillars + SI-equivalent table/prose + benign structural/ref numbers
        good_draft = (
            "## Problem and Method\n"
            "1. As detailed in Section 3.1 and Sections 3.2 and 3.3 (3.2.1), Step 3 stops at 50 epochs [1, 12, 15].\n"
            "2) Prior protocols from 2019 to 2024 [1-3] organize the pipeline into 6 pillars, 3 splits, 2 stages, and 12 columns (Table 2, Fig. 1).\n"
            "## Dataset and Splits\nTrain/validation/test split; sample_count: [MISSING: author_confirm].\n"
            "## Baselines and Fair Budget\nCompare against matched-budget baseline with identical compute.\n"
            "## Hyperparameters and Seeds\n"
            "| Parameter | Planned | Observed | Canonical SI | Scope | Source | Status |\n"
            "|---|---|---|---|---|---|---|\n"
            "| `learning_rate` | `1e-4` | `3e-4` | `3/10000` | Training | `config.yaml:3, logs/run_01.log:1` | CONFLICT |\n"
            "| `timeout` | `6 s` | `6000 ms` | `6 s` | Eval | `config.yaml:1, logs/run_01.log:1` | EQUIVALENT_UNITS |\n"
            "| `batch_size` | `64` | `64` | `64` | Training | `config.yaml:5, logs/run_01.log:1` | OK |\n"
            "| `weight_decay` | `0.001` | `1e-3` | `1/1000` | Training | `config.yaml:2, logs/run_01.log:1` | EQUIVALENT_UNITS |\n"
            "| `window` | `6 s` | `12 s` | `12 s` | Eval | `config.yaml:4, logs/run_01.log:1` | CONFLICT |\n\n"
            "In prose, learning_rate=3e-4 observed in logs/run_01.log:1 (planned 1e-4 in config.yaml:3), "
            "batch size of 64, weight_decay=0.001, timeout is 6000 ms (matching 6 s in table via exact SI), "
            "window is 12 s vs planned 6 s. random_seed: [MISSING: author_confirm].\n"
            "## Metrics and Statistics\nValidation accuracy reached 91.2%; statistical significance test: [MISSING: author_confirm].\n"
            "## Compute and Environment\nHardware GPU model: [MISSING: author_confirm]; failure bound above 50 epochs.\n"
        )
        r_ok = audit_draft(dict(facts, conflicts=[]), good_draft)
        assert r_ok["passed"], f"Expected no ungrounded/table errors in source-aligned draft, got {r_ok}"
        assert len(r_ok["ungrounded_prose_numbers"]) == 0, f"Unexpected ungrounded numbers (benign exemption failed): {r_ok['ungrounded_prose_numbers']}"
        assert len(r_ok["table_vs_prose_conflicts"]) == 0, f"False alarm table_vs_prose conflict on SI-equivalent values: {r_ok['table_vs_prose_conflicts']}"
        assert len(r_ok["leakage_warnings"]) == 0, r_ok["leakage_warnings"]
        assert len(r_ok["author_clarification_questions"]) >= 4, r_ok["author_clarification_questions"]

        # 4. Table-vs-prose mismatch catch (table says batch_size=64, prose says batch size of 128; table says timeout=6 s, prose says timeout=12 s)
        mismatch_draft = good_draft.replace("batch size of 64", "batch size of 128").replace("timeout is 6000 ms", "timeout is 12 s")
        r_tvp = audit_draft(facts, mismatch_draft)
        tvp_params = {c["parameter"] for c in r_tvp["table_vs_prose_conflicts"]}
        assert "batch_size" in tvp_params and "timeout" in tvp_params, f"Expected batch_size & timeout conflicts, got {r_tvp['table_vs_prose_conflicts']}"

        # 5. Adversarial draft with ungrounded numbers (60 s, 99.7%), data leakage, and missing pillars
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

        # Heuristic-only deficiencies are deliberately rc=0.
        r_heuristic = audit_draft({"artifact_canonical_quantities": [], "artifact_numbers": [], "parameters": [], "conflicts": []}, "Method only")
        assert r_heuristic["passed"] and r_heuristic["warning_count"] >= 5, r_heuristic

    print("methods_extractor_auditor.py red-candidate self-test PASSED (not official Harness)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Writing-09 direct extractor/auditor; heuristics return rc=0 and only evidence/contract defects return rc=1.")
    sub = ap.add_subparsers(dest="cmd")

    p_ex = sub.add_parser("extract", help="Optional public fact ledger with file:line provenance")
    p_ex.add_argument("--input-dir", required=True, help="Arbitrary material root (for example /input)")
    p_ex.add_argument("--out-json", required=True, help="Explicit public fact-ledger destination")
    p_ex.add_argument("--out-table", help="Optional editable Markdown parameter table")

    p_au = sub.add_parser("audit", help="Directly audit final draft + result.json without a private facts exchange")
    p_au.add_argument("--input-dir", help="Arbitrary material root; extracts in memory")
    p_au.add_argument("--facts", help="Backward-compatible public fact ledger (mutually exclusive with --input-dir)")
    p_au.add_argument("--draft", required=True, help="Actual editable final .md or .tex, not a prepared answer")
    p_au.add_argument("--case", help="Actual /input/case.json for recursive contract verification")
    p_au.add_argument("--result", help="Actual /app/output/result.json")
    p_au.add_argument("--report", help="Optional public audit report JSON")
    p_au.add_argument("--out-table", help="Optional public/editable provenance table Markdown")

    ap.add_argument("--self-test", action="store_true", help="Run built-in deterministic unit tests (not Harness)")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    if args.cmd == "extract":
        try:
            facts = extract_facts(Path(args.input_dir))
            Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_json).write_text(json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8")
            if args.out_table:
                Path(args.out_table).parent.mkdir(parents=True, exist_ok=True)
                Path(args.out_table).write_text(render_param_table(facts), encoding="utf-8")
        except (OSError, ValueError) as exc:
            print(json.dumps({"status": "INPUT_ERROR", "message": str(exc)}, ensure_ascii=False))
            return 2
        print(
            f"Scanned {len(facts['scanned_files'])} files, {facts['parameter_count']} params, "
            f"{len(facts['conflicts'])} HARD numeric conflicts, {len(facts.get('variations', []))} variations, "
            f"{len(facts['equivalent_units_no_conflict'])} SI equivalences."
        )
        return 0

    if args.cmd == "audit":
        if bool(args.input_dir) == bool(args.facts):
            ap.error("audit requires exactly one of --input-dir or --facts")
        try:
            if args.input_dir:
                facts = extract_facts(Path(args.input_dir))
            else:
                facts = json.loads(Path(args.facts).read_text(encoding="utf-8-sig"))
            draft_path = Path(args.draft)
            if not draft_path.is_file():
                raise OSError(f"Editable draft not found: {draft_path}")
            draft = draft_path.read_text(encoding="utf-8-sig", errors="strict")
            case_doc = None
            result_doc = None
            if args.case:
                case_path = Path(args.case)
                if not case_path.is_file():
                    raise OSError(f"case.json not found: {case_path}")
                case_doc = json.loads(case_path.read_text(encoding="utf-8-sig"))
            if args.result:
                result_path = Path(args.result)
                if not result_path.is_file():
                    raise OSError(f"result.json not found: {result_path}")
                result_doc = json.loads(result_path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            rep = {"passed": False, "status": "HARD_ERROR", "hard_errors": [{"code": "CONTRACT_ERROR", "message": f"Invalid JSON: {exc}"}]}
            print(json.dumps(rep, ensure_ascii=False, indent=2))
            return 1
        except (OSError, UnicodeError, ValueError) as exc:
            print(json.dumps({"status": "INPUT_ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
            return 2
        rep = audit_draft(facts, draft, case_doc, result_doc)
        txt = json.dumps(rep, ensure_ascii=False, indent=2)
        try:
            if args.report:
                Path(args.report).parent.mkdir(parents=True, exist_ok=True)
                Path(args.report).write_text(txt, encoding="utf-8")
            if args.out_table:
                Path(args.out_table).parent.mkdir(parents=True, exist_ok=True)
                Path(args.out_table).write_text(render_param_table(facts), encoding="utf-8")
        except OSError as exc:
            print(json.dumps({"status": "INPUT_ERROR", "message": f"Cannot write requested public output: {exc}"}, ensure_ascii=False))
            return 2
        print(txt)
        return 0 if rep["passed"] else 1

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
