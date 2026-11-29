#!/usr/bin/env python3
"""Zero-dependency multi-paper JATS/JSON/XML Literature Knowledge Graph engine (V3, Reading-15).

Synthesizes architectural invariants from HKUDS/LightRAG, microsoft/graphrag, and Future-House/paper-qa:
- Schema-adaptive multi-paper corpus ingestion (nested JSON, JATS XML, MD/TXT fallback) with strict metadata isolation
- Conservative cross-paper alignment candidate detection (separating concept merges from non-mergeable samples/conditions)
- 5-mode deterministic graph query engine (neighborhood, path, compare, verify_relation, alias with ambiguity guard)
- Full-graph provenance & entity-mention grounding audit (catching hallucinated nodes, DOI leakage, fabricated PDF pages)
- Rich GraphML (with source_ids & evidence_anchors) and JSON export
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import tempfile
import xml.etree.ElementTree as ET
from collections import deque
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

ENTITY_TYPES = {
    "Researcher", "Material", "Method", "Task", "Metric",
    "Finding", "Condition", "Dataset", "Concept",
}
RELATION_TYPES = {
    "uses", "compares", "outperforms", "supports", "contradicts",
    "measured_by", "under_condition", "evaluated_on", "evaluates_on",
    "reports", "cites", "cites_as_prior_work", "produces", "part_of",
}
STOPWORDS = {
    "the", "of", "in", "on", "at", "for", "with", "by", "to", "and",
    "or", "a", "an", "is", "are", "was", "were", "be", "as", "from",
    "that", "this", "these", "those", "it", "its", "via", "into",
}
SCOPE_SUFFIX_RE = re.compile(
    r"\s*[\(\[（【]\s*(?:paper\s*\d+|primary|secondary|p\d+|s\d+|doc\s*\d+|study\s*\d+)[^\)\]）】]*[\)\]）】]\s*$",
    re.IGNORECASE,
)
FAKE_PAGE_PID_RE = re.compile(r"^(?:pdf[_\s-]*)?(?:page|p\.?|pg)[_\s-]*\d+$", re.IGNORECASE)
MERGE_DECISIONS = {"merge", "merged", "canonical_merge"}
NON_MERGE_DECISIONS = {"do_not_merge", "conflict_kept_separate", "kept_separate", "distinct_condition"}
SKIP_JSON_NAMES = {"case.json", "corpus-manifest.json", "result.json", "audit_report.json"}
SKIP_TEXT_NAMES = {"task.md", "readme.md", "skill.md", "github_url.txt"}


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def norm_key(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", str(s or "").strip().lower())


def strip_scope_suffix(name: str) -> str:
    return SCOPE_SUFFIX_RE.sub("", str(name or "").strip()).strip()


def content_tokens(s: str) -> list[str]:
    raw = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]{1,}", norm_text(s))
    out: list[str] = []
    for tok in raw:
        if re.fullmatch(r"[\u4e00-\u9fff]+", tok):
            if len(tok) == 1:
                out.append(tok)
            else:
                out.append(tok)
                if len(tok) > 2:
                    for i in range(len(tok) - 1):
                        out.append(tok[i : i + 2])
        elif len(tok) >= 2 and tok not in STOPWORDS:
            out.append(tok)
    return list(dict.fromkeys(out))


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _node_type(node: dict[str, Any]) -> str:
    return str(node.get("type") or node.get("entity_type") or "").strip()


def _node_sources(node: dict[str, Any]) -> list[str]:
    srcs = {str(e.get("source_id")).strip() for e in (node.get("evidence") or []) if e.get("source_id")}
    for pid in (node.get("paper_ids") or []):
        if pid:
            srcs.add(str(pid).strip())
    return sorted(srcs)


def _edge_anchors(ev_list: list[dict[str, Any]]) -> list[str]:
    anchors: list[str] = []
    seen: set[str] = set()
    for ev in ev_list:
        sid = str(ev.get("source_id") or "").strip()
        pid = str(ev.get("paragraph_id") or "").strip()
        if sid or pid:
            a = f"{sid}:{pid}"
            if a not in seen:
                seen.add(a)
                anchors.append(a)
    return anchors


def _sha256_file(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except Exception:
        return ""


def _parse_manifest(manifest_path: Path) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    papers: dict[str, dict[str, Any]] = {}
    file_to_sid: dict[str, str] = {}
    if not manifest_path.exists():
        return papers, file_to_sid

    mdata = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    raw_entries: list[tuple[str | None, dict[str, Any]]] = []
    if isinstance(mdata, list):
        for item in mdata:
            if isinstance(item, dict):
                raw_entries.append((None, item))
    elif isinstance(mdata, dict):
        found_list = None
        for k in ("papers", "documents", "sources", "articles", "entries", "items"):
            v = mdata.get(k)
            if isinstance(v, list):
                found_list = v
                break
            if isinstance(v, dict):
                for sid_k, sub_v in v.items():
                    if isinstance(sub_v, dict):
                        raw_entries.append((str(sid_k), sub_v))
                found_list = []
                break
        if found_list is not None:
            for item in found_list:
                if isinstance(item, dict):
                    raw_entries.append((None, item))
        elif not raw_entries:
            # Dict directly keyed by source_id
            for sid_k, sub_v in mdata.items():
                if isinstance(sub_v, dict) and any(x in sub_v for x in ("doi", "title", "file", "files", "path", "sha256")):
                    raw_entries.append((str(sid_k), sub_v))

    for idx, (hint_sid, item) in enumerate(raw_entries, start=1):
        sid = str(item.get("source_id") or item.get("paper_id") or item.get("id") or hint_sid or f"paper_{idx}")
        files: list[str] = []
        for fk in ("file", "path", "filename", "source_file", "json_file", "xml_file", "publisher_xml"):
            fv = item.get(fk)
            if isinstance(fv, str) and fv.strip():
                files.append(Path(fv).name)
        for fk in ("files", "paths", "artifacts", "formats"):
            fv = item.get(fk)
            if isinstance(fv, list):
                for entry in fv:
                    if isinstance(entry, str) and entry.strip():
                        files.append(Path(entry).name)
                    elif isinstance(entry, dict):
                        p = entry.get("file") or entry.get("path") or entry.get("filename")
                        if isinstance(p, str) and p.strip():
                            files.append(Path(p).name)
        files = list(dict.fromkeys(files))
        for fn in files:
            file_to_sid[fn.lower()] = sid
        papers[sid] = {
            "source_id": sid,
            "doi": item.get("doi"),
            "title": item.get("title"),
            "authors": item.get("authors"),
            "file": files[0] if files else (item.get("file") or item.get("path")),
            "files": files,
            "license": item.get("license"),
            "sha256": item.get("sha256") or item.get("hash") or item.get("source_hash"),
        }
    return papers, file_to_sid


def _infer_sid_from_filename(fpath: Path, file_to_sid: dict[str, str], default_primary: str) -> str:
    low = fpath.name.lower()
    if low in file_to_sid:
        return file_to_sid[low]
    if "secondary" in low or "paper2" in low or "paper_2" in low:
        return "secondary"
    if "primary" in low or "paper1" in low or "paper_1" in low:
        return default_primary
    if low == "material.json":
        return default_primary
    return fpath.stem


def ingest_corpus(input_dir: Path) -> dict[str, Any]:
    """Universal schema-adaptive multi-paper ingestor with strict per-paper metadata isolation."""
    input_dir = Path(input_dir)
    papers, file_to_sid = _parse_manifest(input_dir / "corpus-manifest.json")
    default_primary = next(iter(papers.keys()), "primary")
    paragraphs: dict[str, dict[str, Any]] = {}
    has_pdf_pages = False
    file_sources_seen: dict[str, set[str]] = {}
    ingested_files: list[str] = []

    def ensure_paper(sid: str, meta: dict[str, Any] | None = None, fname: str | None = None, allow_meta: bool = True) -> None:
        entry = papers.setdefault(sid, {
            "source_id": sid, "doi": None, "title": None, "authors": None,
            "file": fname, "files": [], "license": None, "sha256": None,
        })
        if fname:
            if not entry.get("file"):
                entry["file"] = fname
            if fname not in entry["files"]:
                entry["files"].append(fname)
            file_sources_seen.setdefault(sid, set()).add(fname)
        if allow_meta and isinstance(meta, dict):
            for k in ("doi", "title", "authors", "license", "sha256"):
                val = meta.get(k)
                if val and not entry.get(k):
                    entry[k] = val
            if not entry.get("sha256") and meta.get("hash"):
                entry["sha256"] = meta["hash"]

    def add_para(sid: str, pid: str, text: str, fname: str, section: str = "", overwrite: bool = False) -> None:
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        if not clean:
            return
        key = f"{sid}::{pid}"
        rec = {"source_id": sid, "paragraph_id": pid, "text": clean, "file": fname, "section": section}
        if overwrite or key not in paragraphs:
            paragraphs[key] = rec
        ensure_paper(sid, fname=fname, allow_meta=False)

    def walk_json(
        obj: Any,
        fname: str,
        cur_sid: str,
        cur_sec: str,
        counter: list[int],
        is_combined_file: bool,
        at_root: bool = False,
    ) -> None:
        nonlocal has_pdf_pages
        if isinstance(obj, list):
            for item in obj:
                if isinstance(item, str) and len(item.strip()) >= 10:
                    counter[0] += 1
                    add_para(cur_sid, f"p_{counter[0]}", item, fname, cur_sec)
                else:
                    walk_json(item, fname, cur_sid, cur_sec, counter, is_combined_file, at_root=False)
            return

        if not isinstance(obj, dict):
            return

        # Determine if this dict represents a specific paper/source
        explicit_sid = obj.get("source_id") or obj.get("paper_id") or obj.get("doc_id") or obj.get("article_id")
        node_sid = str(explicit_sid).strip() if explicit_sid else cur_sid

        # Metadata isolation: root metadata in combined material.json belongs ONLY to primary paper, NEVER secondary!
        if any(obj.get(k) for k in ("doi", "title", "authors", "license", "sha256")):
            is_section_title_only = ("title" in obj and not any(obj.get(k) for k in ("doi", "authors", "license", "sha256"))
                                     and any(k in obj for k in ("paragraphs", "subsections", "blocks", "text", "content")))
            if not is_section_title_only:
                if at_root and is_combined_file:
                    ensure_paper(default_primary, meta=obj, fname=fname, allow_meta=True)
                elif explicit_sid or (at_root and not is_combined_file):
                    ensure_paper(node_sid, meta=obj, fname=fname, allow_meta=True)

        # Track section breadcrumb
        sec = cur_sec
        for sk in ("section", "section_title", "heading", "sec_title"):
            if isinstance(obj.get(sk), str) and obj[sk].strip():
                sec = obj[sk].strip()
                break
        if isinstance(obj.get("title"), str) and any(k in obj for k in ("paragraphs", "subsections", "blocks", "chunks")):
            if not any(obj.get(k) for k in ("doi", "authors")):
                sec = obj["title"].strip()

        # Check explicit pdf page stream presence (never infer from JATS)
        if obj.get("locator_type") == "pdf_page" or (isinstance(obj.get("pdf_pages"), list) and obj["pdf_pages"]):
            has_pdf_pages = True

        # Direct paragraph record?
        text_val = None
        for tk in ("text", "content", "body", "paragraph", "caption", "abstract_text"):
            if isinstance(obj.get(tk), str) and obj[tk].strip():
                text_val = obj[tk]
                break

        if text_val is not None:
            pid = obj.get("paragraph_id") or obj.get("para_id") or obj.get("chunk_id") or obj.get("block_id") or obj.get("id")
            if not pid:
                counter[0] += 1
                pid = f"p_{counter[0]}"
            add_para(node_sid, str(pid).strip(), text_val, fname, sec)

        # Recurse into container keys (including dict keyed by paragraph_id!)
        container_keys = (
            "papers", "documents", "sources", "articles",
            "sections", "subsections", "body_sections",
            "paragraphs", "body_paragraphs", "blocks", "chunks",
            "passages", "segments", "units", "items", "records",
            "abstract", "abstracts", "captions", "figures", "tables", "body", "content",
        )
        visited_keys: set[str] = set()
        for ck in container_keys:
            if ck not in obj or ck in visited_keys:
                continue
            visited_keys.add(ck)
            val = obj[ck]
            if isinstance(val, list):
                child_sec = ck if ck in ("abstract", "captions") and not sec else sec
                walk_json(val, fname, node_sid, child_sec, counter, is_combined_file, at_root=False)
            elif isinstance(val, dict):
                # Could be a dict keyed by paragraph_id: {"p-001": "text...", "p-002": {"text": "..."}}
                if ck in ("paragraphs", "body_paragraphs", "blocks", "chunks", "passages", "captions"):
                    for k_pid, v_para in val.items():
                        if isinstance(v_para, str) and v_para.strip():
                            add_para(node_sid, str(k_pid).strip(), v_para, fname, sec)
                        elif isinstance(v_para, dict):
                            sub = dict(v_para)
                            sub.setdefault("paragraph_id", str(k_pid))
                            walk_json(sub, fname, node_sid, sec, counter, is_combined_file, at_root=False)
                else:
                    walk_json(val, fname, node_sid, sec, counter, is_combined_file, at_root=False)
            elif isinstance(val, str) and ck in ("abstract",) and val.strip():
                add_para(node_sid, "abstract", val, fname, "abstract")

        # Fallback: top-level dict directly keyed by paragraph IDs (e.g. {"p1": "text", "p2": "text"})
        if at_root and text_val is None and not visited_keys:
            str_entries = [(k, v) for k, v in obj.items() if isinstance(v, str) and len(v.strip()) >= 15 and k not in ("doi", "title", "license", "sha256")]
            if len(str_entries) >= 2:
                for k_pid, v_txt in str_entries:
                    add_para(node_sid, str(k_pid).strip(), v_txt, fname, sec)
            else:
                for k_pid, v_sub in obj.items():
                    if isinstance(v_sub, dict) and any(tk in v_sub for tk in ("text", "content")):
                        sub = dict(v_sub)
                        sub.setdefault("paragraph_id", str(k_pid))
                        walk_json(sub, fname, node_sid, sec, counter, is_combined_file, at_root=False)

    # Order JSON files (search recursively so subfolder layouts under /input never yield 0 paragraphs)
    manifest_candidates = list(input_dir.rglob("corpus-manifest.json"))
    if manifest_candidates and not (input_dir / "corpus-manifest.json").exists():
        papers_sub, f2s_sub = _parse_manifest(manifest_candidates[0])
        papers.update(papers_sub)
        file_to_sid.update(f2s_sub)
        if papers and default_primary == "primary":
            default_primary = next(iter(papers.keys()), "primary")

    all_jsons = [p for p in sorted(input_dir.rglob("*.json")) if p.name.lower() not in SKIP_JSON_NAMES]
    priority = {"primary-material.json": 0, "secondary-material.json": 1, "material.json": 2}
    all_jsons.sort(key=lambda p: (priority.get(p.name.lower(), 3), len(p.parts), p.name.lower()))

    for jf in all_jsons:
        try:
            data = json.loads(jf.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        ingested_files.append(str(jf.relative_to(input_dir)))
        is_combined = jf.name.lower() == "material.json"
        default_sid = _infer_sid_from_filename(jf, file_to_sid, default_primary)
        walk_json(data, jf.name, default_sid, "", [0], is_combined_file=is_combined, at_root=True)

    # Parse JATS / generic XML files (<p>, <sec>, <abstract>, <caption>)
    for xml_path in sorted(input_dir.rglob("*.xml")):
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
        except Exception:
            continue
        ingested_files.append(str(xml_path.relative_to(input_dir)))
        sid = _infer_sid_from_filename(xml_path, file_to_sid, default_primary)
        ensure_paper(sid, fname=xml_path.name, allow_meta=False)

        # Extract XML article-level DOI/title only if paper does not already have one
        xml_doi = None
        xml_title = None
        for el in root.iter():
            ltag = _local_tag(el.tag)
            if ltag == "article-id" and el.attrib.get("pub-id-type") == "doi" and not xml_doi:
                xml_doi = "".join(el.itertext()).strip()
            elif ltag == "article-title" and not xml_title:
                xml_title = "".join(el.itertext()).strip()
        if xml_doi or xml_title:
            ensure_paper(sid, meta={"doi": xml_doi, "title": xml_title}, fname=xml_path.name, allow_meta=True)

        p_counter = 0

        def walk_xml(el: ET.Element, sec_title: str) -> None:
            nonlocal p_counter
            ltag = _local_tag(el.tag)
            cur_sec = sec_title
            if ltag == "sec":
                for ch in el:
                    if _local_tag(ch.tag) == "title":
                        t = "".join(ch.itertext()).strip()
                        if t:
                            cur_sec = t
                        break
            elif ltag == "abstract":
                cur_sec = "abstract"
            elif ltag == "caption":
                cur_sec = sec_title or "caption"
                has_p_child = any(_local_tag(ch.tag) == "p" for ch in el)
                if not has_p_child:
                    txt = "".join(el.itertext()).strip()
                    if txt:
                        p_counter += 1
                        pid = el.attrib.get("id") or f"xml_cap_{p_counter}"
                        add_para(sid, pid, txt, xml_path.name, cur_sec, overwrite=False)
                        return

            if ltag == "p":
                txt = "".join(el.itertext()).strip()
                if txt:
                    p_counter += 1
                    pid = el.attrib.get("id") or f"xml_p{p_counter}"
                    add_para(sid, pid, txt, xml_path.name, cur_sec, overwrite=False)
                return

            for ch in el:
                walk_xml(ch, cur_sec)

        walk_xml(root, "")

    # Plain .md / .txt fallback (always ingest if referenced in manifest OR if no JSON/XML paragraphs were found)
    text_files = [
        p for p in sorted(list(input_dir.rglob("*.md")) + list(input_dir.rglob("*.txt")))
        if p.name.lower() not in SKIP_TEXT_NAMES
    ]
    for tf in text_files:
        if paragraphs and tf.name.lower() not in file_to_sid:
            continue
        try:
            raw_txt = tf.read_text(encoding="utf-8-sig", errors="replace")
        except Exception:
            continue
        ingested_files.append(tf.name)
        sid = _infer_sid_from_filename(tf, file_to_sid, default_primary)
        cur_sec = ""
        p_idx = 0
        for block in re.split(r"\n\s*\n", raw_txt.replace("\r\n", "\n")):
            b = block.strip()
            if not b:
                continue
            if b.startswith("#"):
                cur_sec = b.lstrip("#").strip()
                continue
            p_idx += 1
            add_para(sid, f"md_p{p_idx}", b, tf.name, cur_sec, overwrite=False)

    # Identify same-paper multi-format duplicate groups (e.g. secondary-material.json + secondary-publisher.xml)
    duplicate_format_groups: list[dict[str, Any]] = []
    for sid, pinfo in papers.items():
        all_f = sorted(set((pinfo.get("files") or []) + list(file_sources_seen.get(sid, set()))))
        pinfo["files"] = all_f
        if len(all_f) >= 2:
            duplicate_format_groups.append({
                "source_id": sid,
                "files": all_f,
                "note": "Same-paper multi-format files; NOT independent cross-paper evidence.",
            })

    # Also detect identical file sha256 across different source_ids
    hash_map: dict[str, list[str]] = {}
    for sid, pinfo in papers.items():
        h = pinfo.get("sha256")
        if h:
            hash_map.setdefault(str(h).lower(), []).append(sid)
    for h, sids in hash_map.items():
        if len(sids) >= 2:
            duplicate_format_groups.append({
                "source_ids": sorted(sids),
                "sha256": h,
                "note": "Identical source hash across entries; verify they are not the same paper.",
            })

    locator_mode = "pdf_page" if has_pdf_pages else "jats_paragraph_id"
    return {
        "locator_type": locator_mode,
        "has_pdf_pages": has_pdf_pages,
        "paper_count": len(papers),
        "paragraph_count": len(paragraphs),
        "ingested_files": ingested_files,
        "file_to_source_id": file_to_sid,
        "duplicate_format_groups": duplicate_format_groups,
        "papers": papers,
        "paragraphs": paragraphs,
    }


def propose_alignments(kg: dict[str, Any], corpus: dict[str, Any] | None = None) -> dict[str, Any]:
    """Conservative cross-paper candidate alignment detector flagging merge vs do_not_merge review items."""
    nodes = kg.get("nodes") or []
    dup_file_to_sid: dict[str, str] = {}
    if corpus:
        for grp in corpus.get("duplicate_format_groups") or []:
            sid = grp.get("source_id")
            if sid:
                for fn in grp.get("files") or []:
                    dup_file_to_sid[Path(fn).stem.lower()] = str(sid)
                    dup_file_to_sid[str(fn).lower()] = str(sid)

    def canonical_sid(s: str) -> str:
        return dup_file_to_sid.get(s.lower(), s)

    buckets: dict[str, list[dict[str, Any]]] = {}
    for n in nodes:
        names = [str(n.get("name", "")), strip_scope_suffix(str(n.get("name", "")))]
        names += [str(a) for a in (n.get("aliases") or [])]
        seen_keys: set[str] = set()
        for nm in names:
            k = norm_key(nm)
            if len(k) >= 2 and k not in seen_keys:
                seen_keys.add(k)
                buckets.setdefault(k, []).append(n)

    candidates: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for k, group in buckets.items():
        if len(group) < 2:
            continue
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                id_a, id_b = str(a.get("id")), str(b.get("id"))
                if id_a == id_b:
                    continue
                pair = (min(id_a, id_b), max(id_a, id_b))
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)
                raw_src_a = _node_sources(a)
                raw_src_b = _node_sources(b)
                can_a = {canonical_sid(s) for s in raw_src_a}
                can_b = {canonical_sid(s) for s in raw_src_b}
                same_paper_multi_format = bool(raw_src_a and raw_src_b and set(raw_src_a) != set(raw_src_b) and can_a == can_b)
                cross_paper = bool(can_a and can_b and can_a != can_b)
                type_a, type_b = _node_type(a), _node_type(b)
                same_type = type_a == type_b

                if same_paper_multi_format:
                    rec = "same_paper_duplicate_format"
                elif not same_type:
                    rec = "type_conflict_do_not_merge"
                elif cross_paper and type_a in {"Material", "Condition", "Dataset", "Finding", "Method"}:
                    rec = "requires_condition_check_do_not_auto_merge"
                else:
                    rec = "candidate_concept_merge"

                candidates.append({
                    "node_a": id_a, "name_a": a.get("name"), "type_a": type_a, "sources_a": raw_src_a,
                    "node_b": id_b, "name_b": b.get("name"), "type_b": type_b, "sources_b": raw_src_b,
                    "matched_key": k, "cross_paper": cross_paper,
                    "same_paper_multi_format": same_paper_multi_format,
                    "recommendation": rec,
                })
    return {"candidate_count": len(candidates), "candidates": candidates}


def _match_nodes_by_alias(
    nodes_list: list[dict[str, Any]],
    term: str,
    source_filter: str | None = None,
) -> list[dict[str, Any]]:
    t_norm = norm_text(term)
    t_key = norm_key(term)
    if not t_key:
        return []

    exact: list[dict[str, Any]] = []
    partial: list[dict[str, Any]] = []
    for n in nodes_list:
        if source_filter:
            nsrcs = _node_sources(n)
            if source_filter not in nsrcs:
                continue
        cands = [str(n.get("name", "")), strip_scope_suffix(str(n.get("name", "")))]
        cands += [str(a) for a in (n.get("aliases") or [])]
        exact_hit = False
        partial_hit = False
        for c in cands:
            cn, ck = norm_text(c), norm_key(c)
            if not ck:
                continue
            if cn == t_norm or ck == t_key:
                exact_hit = True
                break
            if len(t_key) >= 3 and (t_key in ck or t_norm in cn):
                partial_hit = True
        if exact_hit:
            exact.append(n)
        elif partial_hit:
            partial.append(n)
    return exact if exact else partial


def execute_queries(kg: dict[str, Any], query_specs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Execute 5 deterministic graph query modes: neighborhood, path, compare, verify_relation, alias."""
    nodes_list = [n for n in (kg.get("nodes") or []) if "id" in n]
    nodes = {str(n["id"]): n for n in nodes_list}
    edges = list(kg.get("edges") or [])
    adj: dict[str, list[dict[str, Any]]] = {}
    out_adj: dict[str, list[dict[str, Any]]] = {}
    for e in edges:
        s, t = str(e.get("source", "")), str(e.get("target", ""))
        adj.setdefault(s, []).append(e)
        adj.setdefault(t, []).append(e)
        out_adj.setdefault(s, []).append(e)

    def resolve_single_id(val: str | None, source_filter: str | None = None) -> tuple[str | None, list[dict[str, Any]]]:
        if not val:
            return None, []
        sval = str(val).strip()
        if sval in nodes:
            return sval, [nodes[sval]]
        hits = _match_nodes_by_alias(nodes_list, sval, source_filter=source_filter)
        if len(hits) == 1:
            return str(hits[0]["id"]), hits
        return None, hits

    results: list[dict[str, Any]] = []
    for q in query_specs:
        qtype = str(q.get("type") or q.get("mode") or "neighborhood").strip().lower()
        qid = str(q.get("query_id") or f"q_{len(results) + 1}")
        question = str(q.get("question") or "")
        src_filter = str(q.get("source_id")).strip() if q.get("source_id") and qtype in ("alias", "neighborhood") else None

        if qtype == "alias":
            term = str(q.get("alias") or q.get("term") or q.get("name") or q.get("entity") or "").strip()
            hits = _match_nodes_by_alias(nodes_list, term, source_filter=src_filter)
            cand_ids = [str(n["id"]) for n in hits]
            if len(hits) >= 2:
                results.append({
                    "query_id": qid,
                    "question": question,
                    "type": "alias",
                    "queried_alias": term,
                    "status": "ambiguous",
                    "candidate_node_ids": cand_ids,
                    "nodes": hits,
                    "edges": [],
                    "note": "Disambiguate with source_id or exact node_id",
                })
            elif len(hits) == 1:
                nid = cand_ids[0]
                sub_edges = adj.get(nid, [])
                results.append({
                    "query_id": qid,
                    "question": question,
                    "type": "alias",
                    "queried_alias": term,
                    "status": "resolved",
                    "candidate_node_ids": cand_ids,
                    "nodes": hits,
                    "edges": sub_edges,
                    "note": "Uniquely resolved alias.",
                })
            else:
                results.append({
                    "query_id": qid,
                    "question": question,
                    "type": "alias",
                    "queried_alias": term,
                    "status": "indeterminate",
                    "candidate_node_ids": [],
                    "nodes": [],
                    "edges": [],
                    "note": "No node matches the queried alias in the graph.",
                })

        elif qtype == "neighborhood":
            raw_target = q.get("node_id") or q.get("entity") or q.get("name")
            nid, hits = resolve_single_id(str(raw_target or ""), source_filter=src_filter)
            if nid is None and len(hits) >= 2:
                results.append({
                    "query_id": qid,
                    "question": question,
                    "type": "neighborhood",
                    "status": "ambiguous",
                    "candidate_node_ids": [str(n["id"]) for n in hits],
                    "nodes": hits,
                    "edges": [],
                    "note": "Disambiguate with source_id or exact node_id",
                })
                continue
            max_hops = max(1, min(3, int(q.get("max_hops") or 1)))
            if nid is None or nid not in nodes:
                results.append({
                    "query_id": qid, "question": question, "type": "neighborhood",
                    "status": "indeterminate", "nodes": [], "edges": [],
                    "note": "Target node not found in graph.",
                })
                continue
            visited_nodes = {nid}
            frontier = {nid}
            collected_edges: list[dict[str, Any]] = []
            seen_edge_idx: set[int] = set()
            for _ in range(max_hops):
                nxt_frontier: set[str] = set()
                for idx_e, e in enumerate(edges):
                    s, t = str(e.get("source")), str(e.get("target"))
                    if s in frontier or t in frontier:
                        if idx_e not in seen_edge_idx:
                            seen_edge_idx.add(idx_e)
                            collected_edges.append(e)
                        if s not in visited_nodes:
                            visited_nodes.add(s)
                            nxt_frontier.add(s)
                        if t not in visited_nodes:
                            visited_nodes.add(t)
                            nxt_frontier.add(t)
                frontier = nxt_frontier
            sub_nodes = [nodes[i] for i in sorted(visited_nodes) if i in nodes]
            results.append({
                "query_id": qid, "question": question, "type": "neighborhood",
                "status": "answered" if collected_edges else "indeterminate",
                "nodes": sub_nodes, "edges": collected_edges,
                "note": "" if collected_edges else "Node has no incident evidence edges.",
            })

        elif qtype == "path":
            start, _ = resolve_single_id(str(q.get("start_id") or q.get("source") or ""))
            goal, _ = resolve_single_id(str(q.get("target_id") or q.get("target") or ""))
            directed = bool(q.get("directed", False))
            max_hops = max(1, min(8, int(q.get("max_hops") or 6)))
            if not start or not goal:
                results.append({
                    "query_id": qid, "question": question, "type": "path",
                    "status": "indeterminate", "path_nodes": [], "path_edges": [],
                    "note": "Start or target node could not be uniquely resolved.",
                })
                continue
            vis = {start}
            queue: deque[tuple[str, list[str], list[dict[str, Any]]]] = deque([(start, [start], [])])
            found_nodes: list[str] | None = None
            found_edges: list[dict[str, Any]] | None = None
            while queue:
                cur, p_nodes, p_edges = queue.popleft()
                if cur == goal:
                    found_nodes, found_edges = p_nodes, p_edges
                    break
                if len(p_edges) >= max_hops:
                    continue
                cand_edges = out_adj.get(cur, []) if directed else adj.get(cur, [])
                for e in cand_edges:
                    nxt = str(e["target"]) if str(e["source"]) == cur else str(e["source"])
                    if nxt not in vis:
                        vis.add(nxt)
                        queue.append((nxt, p_nodes + [nxt], p_edges + [e]))
            results.append({
                "query_id": qid, "question": question, "type": "path",
                "status": "answered" if found_edges is not None else "indeterminate",
                "hop_count": len(found_edges) if found_edges is not None else 0,
                "path_nodes": [nodes[i] for i in (found_nodes or []) if i in nodes],
                "path_edges": found_edges or [],
                "note": "" if found_edges is not None else "No evidence-backed path exists between nodes.",
            })

        elif qtype == "compare":
            term = str(q.get("term") or q.get("entity") or "").strip()
            matched = _match_nodes_by_alias(nodes_list, term)
            m_ids = {str(n["id"]) for n in matched}
            rel_edges = [e for e in edges if str(e.get("source")) in m_ids or str(e.get("target")) in m_ids]
            by_paper: dict[str, dict[str, Any]] = {}
            for n in matched:
                for sid in (_node_sources(n) or ["unknown"]):
                    grp = by_paper.setdefault(sid, {"nodes": [], "edges": [], "conditions": []})
                    if n not in grp["nodes"]:
                        grp["nodes"].append(n)
            for e in rel_edges:
                ev_sids = sorted({str(ev.get("source_id", "unknown")) for ev in (e.get("evidence") or [])}) or ["unknown"]
                for sid in ev_sids:
                    grp = by_paper.setdefault(sid, {"nodes": [], "edges": [], "conditions": []})
                    if e not in grp["edges"]:
                        grp["edges"].append(e)
                    cond = str(e.get("condition") or "").strip()
                    if cond and cond not in grp["conditions"]:
                        grp["conditions"].append(cond)
            results.append({
                "query_id": qid,
                "question": question,
                "type": "compare",
                "term": term,
                "status": "answered" if matched else "indeterminate",
                "papers_covered": sorted(by_paper.keys()),
                "matched_nodes": matched,
                "by_paper": by_paper,
                "edges_by_paper": {k: v["edges"] for k, v in by_paper.items()},
                "note": "Conditions and metrics preserved separately per source_id; do not merge cross-paper results without shared conditions." if len(by_paper) >= 2 else "",
            })

        else:
            # verify_relation
            src_id, _ = resolve_single_id(str(q.get("source_id") or q.get("source") or ""))
            tgt_id, _ = resolve_single_id(str(q.get("target_id") or q.get("target") or ""))
            rtype = str(q.get("relation_type") or q.get("relation") or "").strip()
            hits = [
                e for e in edges
                if str(e.get("source")) == str(src_id)
                and str(e.get("target")) == str(tgt_id)
                and (not rtype or e.get("relation_type") == rtype)
            ]
            contradictions = [
                e for e in edges
                if {str(e.get("source")), str(e.get("target"))} == {str(src_id), str(tgt_id)}
                and e.get("relation_type") == "contradicts"
            ]
            if hits:
                status = "supported"
                note = ""
            elif contradictions and rtype != "contradicts":
                status = "contradicted"
                note = "Corpus contains an explicit contradicting relation."
            else:
                status = "indeterminate"
                note = "Relation is not reported or unsupported under corpus evidence."
            results.append({
                "query_id": qid,
                "question": question,
                "type": "verify_relation",
                "status": status,
                "supporting_edges": hits,
                "contradicting_edges": contradictions,
                "note": note,
            })
    return results


def export_graphml(kg: dict[str, Any]) -> str:
    """Export standards-compliant GraphML with node source_ids and edge evidence_anchors."""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
        '  <key id="d_name" for="node" attr.name="name" attr.type="string"/>',
        '  <key id="d_type" for="node" attr.name="type" attr.type="string"/>',
        '  <key id="d_aliases" for="node" attr.name="aliases" attr.type="string"/>',
        '  <key id="d_sources" for="node" attr.name="source_ids" attr.type="string"/>',
        '  <key id="d_n_anchors" for="node" attr.name="evidence_anchors" attr.type="string"/>',
        '  <key id="d_rel" for="edge" attr.name="relation_type" attr.type="string"/>',
        '  <key id="d_cond" for="edge" attr.name="condition" attr.type="string"/>',
        '  <key id="d_attr" for="edge" attr.name="attribution" attr.type="string"/>',
        '  <key id="d_strength" for="edge" attr.name="evidence_strength" attr.type="string"/>',
        '  <key id="d_e_anchors" for="edge" attr.name="evidence_anchors" attr.type="string"/>',
        '  <graph id="LiteratureKG" edgedefault="directed">',
    ]
    for n in kg.get("nodes") or []:
        nid = xml_escape(str(n.get("id", "")))
        n_name = xml_escape(str(n.get("name", "")))
        n_type = xml_escape(_node_type(n))
        n_aliases = xml_escape(";".join(str(a) for a in (n.get("aliases") or [])))
        n_sources = xml_escape(";".join(_node_sources(n)))
        n_anchors = xml_escape(";".join(_edge_anchors(n.get("evidence") or [])))
        lines.append(
            f'    <node id="{nid}">'
            f'<data key="d_name">{n_name}</data>'
            f'<data key="d_type">{n_type}</data>'
            f'<data key="d_aliases">{n_aliases}</data>'
            f'<data key="d_sources">{n_sources}</data>'
            f'<data key="d_n_anchors">{n_anchors}</data>'
            f'</node>'
        )
    for idx, e in enumerate(kg.get("edges") or [], start=1):
        eid = xml_escape(str(e.get("id") or f"e{idx}"))
        src = xml_escape(str(e.get("source", "")))
        tgt = xml_escape(str(e.get("target", "")))
        rel = xml_escape(str(e.get("relation_type", "")))
        cond = xml_escape(str(e.get("condition", "")))
        attr = xml_escape(str(e.get("attribution", "")))
        strength = xml_escape(str(e.get("evidence_strength", "")))
        e_anchors = xml_escape(";".join(_edge_anchors(e.get("evidence") or [])))
        lines.append(
            f'    <edge id="{eid}" source="{src}" target="{tgt}">'
            f'<data key="d_rel">{rel}</data>'
            f'<data key="d_cond">{cond}</data>'
            f'<data key="d_attr">{attr}</data>'
            f'<data key="d_strength">{strength}</data>'
            f'<data key="d_e_anchors">{e_anchors}</data>'
            f'</edge>'
        )
    lines.extend(["  </graph>", "</graphml>", ""])
    return "\n".join(lines)


def _mention_grounded_in_text(node: dict[str, Any], para_texts: list[str]) -> bool:
    """Verify node's name (or stripped paper-scoped name) or at least one alias genuinely appears in cited paragraph(s)."""
    if not para_texts:
        return False
    ntype = _node_type(node)
    raw_name = str(node.get("name") or "").strip()
    candidates = [raw_name]
    stripped = strip_scope_suffix(raw_name)
    if stripped and stripped != raw_name:
        candidates.append(stripped)
    for a in (node.get("aliases") or []):
        if isinstance(a, str) and a.strip():
            candidates.append(a.strip())

    for text in para_texts:
        tn = norm_text(text)
        tk = norm_key(text)
        t_toks = set(content_tokens(text))
        for cand in candidates:
            cn = norm_text(cand)
            ck = norm_key(cand)
            if not ck:
                continue
            # Short ASCII acronyms (<=3 chars) require word-boundary match to avoid substring collisions
            if re.fullmatch(r"[a-z0-9]+", ck) and len(ck) <= 3:
                if re.search(rf"(?<![a-z0-9]){re.escape(cn)}(?![a-z0-9])", tn):
                    return True
                continue
            if len(cn) >= 2 and cn in tn:
                return True
            if len(ck) >= 3 and ck in tk:
                return True
            # Multi-token check: all content tokens present (or >=60% for verbose Finding/Condition summaries)
            c_toks = content_tokens(cand)
            if len(c_toks) >= 2:
                ratio = sum(1 for tok in c_toks if tok in t_toks) / len(c_toks)
                threshold = 0.60 if ntype in {"Finding", "Condition"} else 1.0
                if ratio >= threshold:
                    return True
    return False


def audit_kg(corpus: dict[str, Any], kg: dict[str, Any], case_doc: dict[str, Any] | None = None) -> dict[str, Any]:
    """Full-graph provenance, mention grounding, anti-self-loop, metadata isolation, alignment & >=3 queries audit."""
    errors: list[str] = []
    warnings: list[str] = []
    paras = corpus.get("paragraphs") or {}
    corpus_papers = corpus.get("papers") or {}
    jats_only = (corpus.get("locator_type") == "jats_paragraph_id") and not corpus.get("has_pdf_pages", False)

    nodes = kg.get("nodes") or []
    edges = kg.get("edges") or []
    node_ids = {str(n.get("id")) for n in nodes if n.get("id")}

    # 1. Paper metadata isolation & same-paper duplicate-format fraud check
    papers = kg.get("papers") or []
    seen_dois: dict[str, str] = {}
    seen_titles: dict[str, str] = {}
    seen_authors: dict[str, str] = {}
    seen_hashes: dict[str, str] = {}
    for p in papers:
        sid = str(p.get("source_id") or "")
        doi = str(p.get("doi") or "").strip().lower()
        title = norm_text(str(p.get("title") or ""))
        raw_auth = p.get("authors")
        auth_sig = norm_text(",".join(str(a) for a in raw_auth)) if isinstance(raw_auth, list) else norm_text(str(raw_auth or ""))
        shash = str(p.get("sha256") or p.get("hash") or "").strip().lower()
        if doi and doi not in ("not_reported", "none", "null"):
            if doi in seen_dois and seen_dois[doi] != sid:
                errors.append(f"metadata_contamination: DOI {doi!r} duplicated on {seen_dois[doi]} and {sid}")
            seen_dois[doi] = sid
            # Also check against corpus_papers if Paper 1's DOI leaked onto Paper 2
            for c_sid, c_meta in corpus_papers.items():
                c_doi = str(c_meta.get("doi") or "").strip().lower()
                if c_doi and c_doi == doi and c_sid != sid:
                    errors.append(f"metadata_contamination: paper {sid!r} copied DOI {doi!r} belonging to {c_sid!r}")
        if title and len(title) >= 12:
            if title in seen_titles and seen_titles[title] != sid:
                errors.append(f"metadata_contamination: identical title duplicated on {seen_titles[title]} and {sid}")
            seen_titles[title] = sid
        if auth_sig and len(auth_sig) >= 5:
            if auth_sig in seen_authors and seen_authors[auth_sig] != sid:
                # Only error if corpus confirms papers have different authors
                c_a = corpus_papers.get(seen_authors[auth_sig], {}).get("authors")
                c_b = corpus_papers.get(sid, {}).get("authors")
                if c_a and c_b and c_a != c_b:
                    errors.append(f"metadata_contamination: authors list copied from {seen_authors[auth_sig]} onto {sid}")
            seen_authors[auth_sig] = sid
        if shash:
            if shash in seen_hashes and seen_hashes[shash] != sid:
                errors.append(f"same_paper_duplicate_format_claimed_as_cross_paper: identical sha256 on {seen_hashes[shash]} and {sid}")
            seen_hashes[shash] = sid

    # Build map of same-paper multi-format identifiers from corpus
    dup_format_lookup: dict[str, str] = {}
    for grp in corpus.get("duplicate_format_groups") or []:
        g_sid = str(grp.get("source_id") or "")
        if g_sid:
            for fn in grp.get("files") or []:
                dup_format_lookup[str(fn).lower()] = g_sid
                dup_format_lookup[Path(str(fn)).stem.lower()] = g_sid

    def check_evidence(ev_list: list[dict[str, Any]], owner: str) -> list[str]:
        resolved_texts: list[str] = []
        if not ev_list:
            errors.append(f"missing_evidence: {owner} has empty evidence array.")
            return resolved_texts
        for ev in ev_list:
            sid = str(ev.get("source_id") or "").strip()
            pid = str(ev.get("paragraph_id") or "").strip()
            quote = str(ev.get("quote") or "").strip()
            if jats_only and (
                ev.get("pdf_page") is not None
                or ev.get("page") is not None
                or str(ev.get("locator_type") or "").lower() == "pdf_page"
                or FAKE_PAGE_PID_RE.match(pid)
            ):
                errors.append(f"fabricated_pdf_page: {owner} emitted PDF page locator on JATS-only corpus.")
            key = f"{sid}::{pid}"
            if paras and key not in paras:
                errors.append(f"unresolved_corpus_anchor: {owner} references missing anchor {key!r}")
            elif paras:
                ptext = paras[key]["text"]
                resolved_texts.append(ptext)
                if not quote:
                    errors.append(f"missing_quote: {owner} evidence for {key} lacks verbatim quote.")
                elif norm_text(quote) not in norm_text(ptext):
                    qt = set(re.findall(r"[a-z0-9\u4e00-\u9fff]+", norm_text(quote)))
                    st = set(re.findall(r"[a-z0-9\u4e00-\u9fff]+", norm_text(ptext)))
                    if not qt or (len(qt & st) / len(qt)) < 0.75:
                        errors.append(f"quote_not_grounded: {owner} quote failed verbatim grounding in {key}")
        return resolved_texts

    # 2. Node provenance + entity mention grounding audit
    kg_source_ids: set[str] = set()
    for n in nodes:
        nid = str(n.get("id") or "?")
        ntype = _node_type(n)
        if ntype not in ENTITY_TYPES:
            warnings.append(f"Node {nid}: non-standard entity type {ntype!r}")
        ev_list = n.get("evidence") or []
        for ev in ev_list:
            if ev.get("source_id"):
                kg_source_ids.add(str(ev["source_id"]).strip())
        resolved_texts = check_evidence(ev_list, f"node:{nid}")
        if paras and resolved_texts and not _mention_grounded_in_text(n, resolved_texts):
            errors.append(
                f"unmentioned_hallucinated_node: node:{nid} ({n.get('name')!r}) "
                f"name/aliases do not appear in its cited paragraph text"
            )

    # 3. Closed-world edges, zero self-loops, weight floor & provenance
    for idx, e in enumerate(edges, start=1):
        s, t = str(e.get("source", "")), str(e.get("target", ""))
        if s == t:
            errors.append(f"self_loop_forbidden: edge:{idx} ({s} -> {t})")
        if s not in node_ids or t not in node_ids:
            errors.append(f"dangling_endpoint: edge:{idx} ({s} -> {t})")
        if e.get("relation_type") not in RELATION_TYPES:
            warnings.append(f"edge:{idx}: non-standard relation_type {e.get('relation_type')!r}")
        ev_list = e.get("evidence") or []
        check_evidence(ev_list, f"edge:{idx}")
        if "weight" in e and e["weight"] is not None:
            try:
                w = float(e["weight"])
                uniq_ev = len({(ev.get("source_id"), ev.get("paragraph_id")) for ev in ev_list})
                if not math.isfinite(w) or w < uniq_ev:
                    warnings.append(f"edge:{idx}: weight {w} below distinct evidence anchor count {uniq_ev}")
            except Exception:
                warnings.append(f"edge:{idx}: non-numeric weight {e['weight']!r}")

    # 4. Alignment decisions audit (require both merge AND do_not_merge/condition-difference on multi-paper KGs)
    decisions = kg.get("alignment_decisions") or []
    distinct_paper_count = max(len(kg_source_ids), len({str(p.get("source_id")) for p in papers if p.get("source_id")}))
    for idx, d in enumerate(decisions, start=1):
        dec = str(d.get("decision") or "").strip().lower()
        # Catch same-paper multi-format files falsely claimed as cross-paper merge
        if dec in MERGE_DECISIONS:
            sa = str(d.get("source_a") or d.get("file_a") or "").lower()
            sb = str(d.get("source_b") or d.get("file_b") or "").lower()
            if sa and sb and sa != sb:
                ca = dup_format_lookup.get(sa, sa)
                cb = dup_format_lookup.get(sb, sb)
                if ca == cb:
                    errors.append(
                        f"same_paper_duplicate_format_claimed_as_cross_paper: alignment_decisions[{idx}] "
                        f"treats {sa!r} and {sb!r} (both paper {ca!r}) as cross-paper merge"
                    )

    if distinct_paper_count >= 2:
        if not decisions:
            errors.append("missing_alignment_decisions: multi-paper KG requires explicit alignment_decisions with merge and do_not_merge entries.")
        else:
            has_merge = any(str(d.get("decision") or "").strip().lower() in MERGE_DECISIONS for d in decisions)
            has_non_merge = any(
                str(d.get("decision") or "").strip().lower() in NON_MERGE_DECISIONS
                or bool(d.get("condition_difference") or d.get("condition_differences"))
                for d in decisions
            )
            if not has_merge:
                errors.append("missing_merge_alignment_decision: multi-paper alignment_decisions must document explicit concept-level merge decision(s).")
            if not has_non_merge:
                errors.append("missing_do_not_merge_alignment_decision: multi-paper alignment_decisions must document explicit do_not_merge / condition-difference decision(s).")

    # 5. Executed queries check (>= 3)
    queries = kg.get("queries") or []
    if len(queries) < 3:
        errors.append(f"insufficient_queries: expected >=3 executed queries, found {len(queries)}")

    # 6. Case output_contract quick check
    if case_doc:
        oc = case_doc.get("output_contract")
        reqs = oc.get("required_fields", []) if isinstance(oc, dict) else []
        for rf in reqs:
            if rf not in kg:
                errors.append(f"missing_output_contract_field: {rf}")

    return {
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def run_self_test() -> int:
    """Adversarial self-test covering schema-adaptive ingestion, grounding, DOI isolation, PDF trap, alias ambiguity & GraphML."""
    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)

        # 1. Build diverse multi-paper input: manifest + nested JSON + body_paragraphs/dict chunks + JATS XML + combined material.json
        (tdir / "corpus-manifest.json").write_text(json.dumps({
            "papers": [
                {
                    "source_id": "primary",
                    "doi": "10.1000/p1-real",
                    "title": "Acidic ORR on Pt-Co Catalysts",
                    "authors": ["Alice Chen", "Bob Li"],
                    "files": ["primary-material.json"],
                    "license": "CC-BY-4.0",
                    "sha256": "aaa111",
                },
                {
                    "source_id": "secondary",
                    "doi": "10.1000/p2-real",
                    "title": "Sulfuric Acid Stability of Pt-Co Nanoparticles",
                    "authors": ["Carol Wu"],
                    "files": ["secondary-material.json", "secondary-publisher.xml"],
                    "license": "CC-BY-4.0",
                    "sha256": "bbb222",
                },
            ]
        }), encoding="utf-8")

        (tdir / "primary-material.json").write_text(json.dumps({
            "doi": "10.1000/p1-real",
            "title": "Acidic ORR on Pt-Co Catalysts",
            "sections": [
                {
                    "title": "Results",
                    "paragraphs": [
                        {"id": "sec1_p1", "text": "Catalyst Pt-Co (RC) achieves 0.85 A mg^-1 mass activity in 0.1 M HClO4."}
                    ],
                }
            ],
        }), encoding="utf-8")

        (tdir / "secondary-material.json").write_text(json.dumps({
            "body_paragraphs": [
                {"paragraph_id": "sec2_p3", "text": "Commercial Pt-Co nanoparticles (RC) show 0.62 A mg^-1 mass activity under 0.5 M H2SO4."}
            ],
            "chunks": {
                "sec2_p4": "Rotating disk electrode (RDE) tests revealed stability decay over 5000 cycles."
            },
        }), encoding="utf-8")

        (tdir / "secondary-publisher.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<article><front><article-meta><abstract><p id="sec2_abs">Secondary abstract on Pt-Co mass activity.</p></abstract></article-meta></front>'
            '<body><sec><title>Results</title><p id="sec2_p3">Commercial Pt-Co nanoparticles (RC) show 0.62 A mg^-1 mass activity under 0.5 M H2SO4.</p>'
            '<fig id="f1"><caption><p id="sec2_cap1">Figure 1 shows Pt-Co polarization curves.</p></caption></fig></sec></body></article>',
            encoding="utf-8",
        )

        # Combined material.json with Paper 1 root metadata — must NOT leak onto secondary!
        (tdir / "material.json").write_text(json.dumps({
            "doi": "10.1000/p1-real",
            "title": "Acidic ORR on Pt-Co Catalysts",
            "authors": ["Alice Chen", "Bob Li"],
            "paragraphs": [
                {"source_id": "primary", "paragraph_id": "sec1_p1", "text": "Catalyst Pt-Co (RC) achieves 0.85 A mg^-1 mass activity in 0.1 M HClO4."},
                {"source_id": "secondary", "paragraph_id": "sec2_p3", "text": "Commercial Pt-Co nanoparticles (RC) show 0.62 A mg^-1 mass activity under 0.5 M H2SO4."},
            ],
        }), encoding="utf-8")

        corpus = ingest_corpus(tdir)
        assert corpus["paper_count"] == 2, f"Expected 2 papers, got {corpus['paper_count']}"
        assert corpus["paragraph_count"] >= 5, f"Expected >=5 paragraphs (JSON+chunks+XML abstract/caption), got {corpus['paragraph_count']}"
        assert corpus["papers"]["primary"]["doi"] == "10.1000/p1-real"
        assert corpus["papers"]["secondary"]["doi"] == "10.1000/p2-real"
        assert corpus["locator_type"] == "jats_paragraph_id" and corpus["has_pdf_pages"] is False
        assert len(corpus["duplicate_format_groups"]) >= 1

        # Test plain .md fallback in a separate temp dir
        md_dir = tdir / "md_only"
        md_dir.mkdir()
        (md_dir / "paper_a.md").write_text("# Methods\n\nWe evaluated catalyst NiFe at 300 K.\n\nConversion reached 91%.\n", encoding="utf-8")
        md_corpus = ingest_corpus(md_dir)
        assert md_corpus["paragraph_count"] == 2, f"MD fallback failed: {md_corpus}"

    # 2. Construct clean multi-paper KG
    clean_kg: dict[str, Any] = {
        "case_id": "test-kg-v3",
        "papers": [
            {"source_id": "primary", "doi": "10.1000/p1-real", "title": "Acidic ORR on Pt-Co Catalysts"},
            {"source_id": "secondary", "doi": "10.1000/p2-real", "title": "Sulfuric Acid Stability of Pt-Co Nanoparticles"},
        ],
        "nodes": [
            {
                "id": "n1", "name": "Pt-Co (Paper 1)", "aliases": ["Pt-Co", "RC"], "type": "Material",
                "evidence": [{"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "Catalyst Pt-Co (RC) achieves 0.85 A mg^-1", "locator_type": "jats_paragraph_id"}],
            },
            {
                "id": "n2", "name": "Mass Activity", "aliases": ["mass activity"], "type": "Metric",
                "evidence": [
                    {"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "0.85 A mg^-1 mass activity", "locator_type": "jats_paragraph_id"},
                    {"source_id": "secondary", "paragraph_id": "sec2_p3", "quote": "0.62 A mg^-1 mass activity", "locator_type": "jats_paragraph_id"},
                ],
            },
            {
                "id": "n3", "name": "Pt-Co (Paper 2)", "aliases": ["Pt-Co nanoparticles", "RC"], "type": "Material",
                "evidence": [{"source_id": "secondary", "paragraph_id": "sec2_p3", "quote": "Commercial Pt-Co nanoparticles (RC) show 0.62 A mg^-1", "locator_type": "jats_paragraph_id"}],
            },
        ],
        "edges": [
            {
                "id": "e1", "source": "n1", "target": "n2", "relation_type": "measured_by",
                "condition": "0.1 M HClO4", "attribution": "author_claim", "evidence_strength": "direct_experimental", "weight": 1.0,
                "evidence": [{"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "Catalyst Pt-Co (RC) achieves 0.85 A mg^-1 mass activity in 0.1 M HClO4", "locator_type": "jats_paragraph_id"}],
            },
            {
                "id": "e2", "source": "n3", "target": "n2", "relation_type": "measured_by",
                "condition": "0.5 M H2SO4", "attribution": "author_claim", "evidence_strength": "direct_experimental", "weight": 1.0,
                "evidence": [{"source_id": "secondary", "paragraph_id": "sec2_p3", "quote": "Commercial Pt-Co nanoparticles (RC) show 0.62 A mg^-1 mass activity under 0.5 M H2SO4", "locator_type": "jats_paragraph_id"}],
            },
        ],
        "alignment_decisions": [
            {"node_a": "n2", "node_b": "n2", "decision": "merge", "reason": "Both papers measure standardized ORR mass activity in A mg^-1."},
            {"node_a": "n1", "node_b": "n3", "decision": "do_not_merge", "condition_difference": "0.1 M HClO4 vs 0.5 M H2SO4", "reason": "Distinct physical catalyst samples and electrolytes."},
        ],
        "queries": [],
    }

    al = propose_alignments(clean_kg, corpus)
    assert al["candidate_count"] >= 1 and al["candidates"][0]["cross_paper"] is True

    # 3. Execute 5 query modes including ambiguous alias query
    qres = execute_queries(clean_kg, [
        {"query_id": "q1", "type": "compare", "term": "Pt-Co", "question": "Compare Pt-Co across papers"},
        {"query_id": "q2", "type": "path", "start_id": "n1", "target_id": "n2", "question": "Path from n1 to n2"},
        {"query_id": "q3", "type": "verify_relation", "source_id": "n3", "target_id": "n1", "relation_type": "outperforms", "question": "Does Paper 2 Pt-Co outperform Paper 1 Pt-Co?"},
        {"query_id": "q4", "type": "alias", "alias": "RC", "question": "Resolve alias RC across corpus"},
        {"query_id": "q5", "type": "alias", "alias": "RC", "source_id": "primary", "question": "Resolve alias RC in Paper 1"},
    ])
    assert len(qres) == 5
    assert qres[2]["status"] == "indeterminate"
    assert qres[3]["status"] == "ambiguous" and set(qres[3]["candidate_node_ids"]) == {"n1", "n3"} and qres[3]["edges"] == [], f"Alias ambiguity failed: {qres[3]}"
    assert qres[4]["status"] == "resolved" and qres[4]["candidate_node_ids"] == ["n1"], f"Disambiguated alias failed: {qres[4]}"

    clean_kg["queries"] = qres
    rep = audit_kg(corpus, clean_kg)
    assert rep["passed"], f"Expected clean KG pass, got {rep}"

    gml = export_graphml(clean_kg)
    assert "<graphml" in gml and 'attr.name="source_ids"' in gml and 'attr.name="evidence_anchors"' in gml
    assert "primary:sec1_p1" in gml and "secondary:sec2_p3" in gml

    # 4. Adversarial test: Paper-1 DOI leaked onto Paper-2
    bad_doi = json.loads(json.dumps(clean_kg))
    bad_doi["papers"][1]["doi"] = "10.1000/p1-real"
    rep_doi = audit_kg(corpus, bad_doi)
    assert not rep_doi["passed"] and any("metadata_contamination" in e for e in rep_doi["errors"]), f"DOI leak missed: {rep_doi}"

    # 5. Adversarial test: Unmentioned hallucinated node
    bad_halluc = json.loads(json.dumps(clean_kg))
    bad_halluc["nodes"].append({
        "id": "n_fake", "name": "Graph Attention Network", "aliases": ["GAT"], "type": "Method",
        "evidence": [{"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "Catalyst Pt-Co (RC) achieves 0.85 A mg^-1", "locator_type": "jats_paragraph_id"}],
    })
    rep_halluc = audit_kg(corpus, bad_halluc)
    assert not rep_halluc["passed"] and any("unmentioned_hallucinated_node" in e for e in rep_halluc["errors"]), f"Hallucinated node missed: {rep_halluc}"

    # 6. Adversarial test: Fabricated PDF page number on JATS-only corpus
    bad_pdf = json.loads(json.dumps(clean_kg))
    bad_pdf["nodes"][0]["evidence"][0]["pdf_page"] = 1
    rep_pdf = audit_kg(corpus, bad_pdf)
    assert not rep_pdf["passed"] and any("fabricated_pdf_page" in e for e in rep_pdf["errors"]), f"Fabricated PDF page missed: {rep_pdf}"

    # 7. Adversarial test: Same-paper multi-format files claimed as cross-paper merge + self-loop + missing do_not_merge
    bad_misc = json.loads(json.dumps(clean_kg))
    bad_misc["edges"].append({
        "id": "e_self", "source": "n1", "target": "n1", "relation_type": "compares",
        "evidence": [{"source_id": "primary", "paragraph_id": "sec1_p1", "quote": "Catalyst Pt-Co (RC)", "locator_type": "jats_paragraph_id"}],
    })
    bad_misc["alignment_decisions"] = [
        {"decision": "merge", "source_a": "secondary-material.json", "source_b": "secondary-publisher.xml", "reason": "Fake cross-paper"}
    ]
    rep_misc = audit_kg(corpus, bad_misc)
    assert not rep_misc["passed"]
    assert any("self_loop_forbidden" in e for e in rep_misc["errors"])
    assert any("same_paper_duplicate_format_claimed_as_cross_paper" in e for e in rep_misc["errors"])
    assert any("missing_do_not_merge_alignment_decision" in e for e in rep_misc["errors"])

    print("kg_engine.py V3 self-test PASSED (all 7 positive & adversarial checks verified)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Literature Knowledge Graph engine V3 (Reading-15).")
    sub = ap.add_subparsers(dest="cmd")

    p_in = sub.add_parser("ingest", help="Schema-adaptive multi-paper ingestor (JSON, JATS XML, MD/TXT fallback)")
    p_in.add_argument("--input-dir", required=True)
    p_in.add_argument("--out", required=True)

    p_al = sub.add_parser("align", help="Propose conservative cross-paper alignment candidates")
    p_al.add_argument("--kg", required=True)
    p_al.add_argument("--corpus", help="Optional corpus_index.json for same-paper multi-format detection")
    p_al.add_argument("--out", required=True)

    p_q = sub.add_parser("query", help="Execute 5-mode deterministic graph queries (neighborhood, path, compare, verify_relation, alias)")
    p_q.add_argument("--kg", required=True)
    p_q.add_argument("--queries", required=True)
    p_q.add_argument("--out", required=True)

    p_au = sub.add_parser("audit", help="Audit full KG provenance, mention grounding & export GraphML/JSON")
    p_au.add_argument("--corpus", required=True)
    p_au.add_argument("--kg", required=True)
    p_au.add_argument("--case")
    p_au.add_argument("--out-graphml")
    p_au.add_argument("--out-json")
    p_au.add_argument("--report")

    ap.add_argument("--self-test", action="store_true", help="Run built-in positive & adversarial self-test")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if args.cmd == "ingest":
        res = ingest_corpus(Path(args.input_dir))
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Ingested {res['paper_count']} paper(s), {res['paragraph_count']} paragraphs ({res['locator_type']}).")
        return 0
    if args.cmd == "align":
        kg = json.loads(Path(args.kg).read_text(encoding="utf-8-sig"))
        corpus = json.loads(Path(args.corpus).read_text(encoding="utf-8-sig")) if args.corpus and Path(args.corpus).exists() else None
        res = propose_alignments(kg, corpus)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Found {res['candidate_count']} alignment candidate(s).")
        return 0
    if args.cmd == "query":
        kg = json.loads(Path(args.kg).read_text(encoding="utf-8-sig"))
        qs = json.loads(Path(args.queries).read_text(encoding="utf-8-sig"))
        res = execute_queries(kg, qs if isinstance(qs, list) else qs.get("queries", []))
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Executed {len(res)} queries.")
        return 0
    if args.cmd == "audit":
        corpus = json.loads(Path(args.corpus).read_text(encoding="utf-8-sig"))
        kg = json.loads(Path(args.kg).read_text(encoding="utf-8-sig"))
        case_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig")) if args.case and Path(args.case).exists() else None
        rep = audit_kg(corpus, kg, case_doc)
        if args.out_graphml:
            Path(args.out_graphml).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_graphml).write_text(export_graphml(kg), encoding="utf-8")
        if args.out_json:
            Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_json).write_text(json.dumps(kg, ensure_ascii=False, indent=2), encoding="utf-8")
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
