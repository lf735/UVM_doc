#!/usr/bin/env python3
"""
UVM 1.2 Source Code Database Generator
Analyzes exclusive source files in uvm-versions/uvm-1.2/src to extract:
- File hierarchy and bidirectional include graph (includes <-> included_by)
- Class hierarchy with bidirectional inheritance links (parent <-> children)
- Class methods with exact line positions (declaration & out-of-body implementation)
- Overridden method detection (bidirectional child <-> ancestor overrides)
- Functional macros (excluding include guard macros) categorized with documentation
- Dedicated DPI / C sub-database linked to SystemVerilog DPI imports
- Full comment and docstring extraction (NaturalDocs)

Outputs:
- data/uvm_source_database.json (complete, hierarchical & bidirectional JSON)
- data/uvm_source_database.sqlite (normalized relational SQLite database)
- data/uvm_dpi_database.json (dedicated DPI-C database)
"""

import os
import re
import sys
import json
import html
import sqlite3
import argparse
from datetime import date
from pathlib import Path
from collections import defaultdict

# Root workspace paths
BASE_DIR = Path(__file__).resolve().parent.parent
REGISTRY_PATH = BASE_DIR / "config" / "uvm_versions.json"
SRC_DIR = BASE_DIR / "uvm-versions" / "uvm-1.2" / "src"
COMPAT_DIR = None
DOCS_INDEX_DIR = BASE_DIR / "uvm-versions" / "uvm-1.2" / "docs" / "html" / "index"
DATA_DIR = BASE_DIR / "data"

SUBSYSTEMS = [
    'base', 'comps', 'dap', 'dpi', 'macros',
    'reg', 'seq', 'tlm1', 'tlm2', 'compat', 'deprecated'
]


def load_version_registry():
    if REGISTRY_PATH.is_file():
        with open(REGISTRY_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {
        "defaultVersion": "uvm-1.2",
        "versions": [{
            "id": "uvm-1.2",
            "label": "UVM 1.2",
            "standard": "Accellera UVM 1.2",
            "sourceDir": "uvm-versions/uvm-1.2",
            "outputRoot": "versions/uvm-1.2",
            "hasLegacyNaturalDocs": True,
        }]
    }


def extract_uvm_standard_tags(raw_lines):
    """Extract @uvm-ieee, @uvm-accellera, @uvm-contrib, @uvm-compat tags from comment lines."""
    if not raw_lines:
        return None, None
    status = None
    clause = None
    for line in raw_lines:
        m_ieee = re.search(r'@uvm-ieee\s+(1800\.2-\d{4})(?:\s+auto)?\s+([0-9]+(?:\.[0-9]+)*(?:\.[a-z0-9]+)?)', line, re.IGNORECASE)
        if m_ieee:
            status = "ieee"
            clause = f"{m_ieee.group(1)} §{m_ieee.group(2)}"
            continue
        m_ieee_raw = re.search(r'@uvm-ieee\s+([^\r\n*]+)', line, re.IGNORECASE)
        if m_ieee_raw and not status:
            status = "ieee"
            clause = m_ieee_raw.group(1).strip()
            continue
        if '@uvm-accellera' in line and not status:
            status = "accellera"
        elif '@uvm-contrib' in line and not status:
            status = "contrib"
        elif '@uvm-compat' in line and not status:
            status = "compat"
    return status, clause

def clean_doc_comment(raw_lines):
    """Parse NaturalDocs or inline comments into summary and full description."""
    if not raw_lines:
        return None
    cleaned = []
    for line in raw_lines:
        l = re.sub(r'^\s*(?://|/\*|\*)\s?', '', line)
        l = re.sub(r'\*/\s*$', '', l).rstrip()
        cleaned.append(l)

    meaningful = [
        l for l in cleaned
        if not re.match(r'^[=\-_~#*|/\s]{3,}$', l)
        and not re.match(r'^\s*@uvm-(?:ieee|accellera|contrib|compat)\b', l, re.IGNORECASE)
    ]
    if not meaningful:
        return None

    # Filter out top-of-file copyright and license header blocks
    is_legal_header = False
    first_non_empty = [l for l in meaningful if l.strip()]
    if first_non_empty:
        header_sample = " ".join(first_non_empty[:5]).lower()
        if "copyright" in header_sample or "licensed under the apache license" in header_sample or "all rights reserved" in header_sample:
            is_legal_header = True

    _nd_tag_pat = (
        r'^(?:CLASS|Function|Task|Method|MACRO|Group|Variable|Var|Property|Properties|'
        r'Topic|TITLE|Interface|Package|Typedef|Type|Enum|Enumeration|Port|Constant|Constants|'
        r'Parameter|Parameters|Section|File)\s*(?::|--?)\s*(?:NODOCS\s*(?::|--?)\s*)?(.*)'
    )
    if is_legal_header:
        # Search if there is a real doc tag afterwards (e.g. CLASS-, Class -, Function -- NODOCS --, etc.)
        doc_tag_idx = -1
        for idx, l in enumerate(meaningful):
            if re.match(_nd_tag_pat, l, re.IGNORECASE):
                doc_tag_idx = idx
                break
        if doc_tag_idx != -1:
            meaningful = meaningful[doc_tag_idx:]
        else:
            return None

    title = ""
    start_idx = 0
    for idx, l in enumerate(meaningful):
        m = re.match(_nd_tag_pat, l, re.IGNORECASE)
        if m:
            if not title:
                title = m.group(1).strip()
            start_idx = idx + 1
        elif start_idx > 0 and l.strip():
            break

    body_lines = meaningful[start_idx:]
    summary_parts = []
    in_summary = False
    for l in body_lines:
        if not l.strip():
            if in_summary:
                break
            continue
        in_summary = True
        summary_parts.append(l.strip())

    summary = " ".join(summary_parts).strip()
    full_text = "\n".join(body_lines).strip()

    return {
        "title": title,
        "summary": summary,
        "full_text": full_text
    }

def is_include_guard(macro_name, file_rel_path, lines, def_line_idx):
    """Determine if a macro is an anti-double inclusion guard."""
    fname = Path(file_rel_path).name.upper().replace('.', '_').replace('-', '_')
    mname = macro_name.upper()

    if mname.endswith('_SVH') or mname.endswith('_SV') or mname.endswith('_H') or mname == fname or mname.startswith('UVM_') and mname.endswith('_SVH'):
        window_start = max(0, def_line_idx - 5)
        window = lines[window_start:def_line_idx + 1]
        for w in window:
            if re.search(rf'^\s*`ifndef\s+{re.escape(macro_name)}\b', w):
                return True
    return False

def categorize_macro(name, file_rel_path):
    """Categorize a functional macro based on its name and location."""
    lname = name.lower()
    if 'deprecated' in file_rel_path or lname.startswith('uvm_sequence_utils'):
        return 'deprecated'
    if lname.startswith(('uvm_info', 'uvm_warning', 'uvm_error', 'uvm_fatal', 'uvm_message', 'uvm_report')):
        return 'reporting'
    if 'object_utils' in lname or 'component_utils' in lname or 'field_utils' in lname:
        return 'object_utils'
    if lname.startswith('uvm_field_'):
        return 'field_automation'
    if lname.startswith(('uvm_do', 'uvm_create', 'uvm_send', 'uvm_rand_send', 'uvm_declare_p_sequencer')):
        return 'sequence'
    if '_imp_decl' in lname or '_port_decl' in lname or 'tlm' in lname:
        return 'tlm'
    if 'callback' in lname or 'register_cb' in lname:
        return 'callbacks'
    if 'reg' in lname or 'uvm_reg' in lname:
        return 'reg'
    if lname.startswith(('uvm_version', 'uvm_major', 'uvm_minor', 'uvm_fix')):
        return 'version'
    if 'phase' in lname:
        return 'phase'
    return 'misc'

def parse_parameters(param_str):
    """Parse a SystemVerilog parameter or argument list into structured objects."""
    if not param_str or not param_str.strip():
        return []
    
    items = []
    current = []
    paren_depth = 0
    bracket_depth = 0
    for char in param_str:
        if char == '(':
            paren_depth += 1
        elif char == ')':
            paren_depth -= 1
        elif char == '[':
            bracket_depth += 1
        elif char == ']':
            bracket_depth -= 1
        elif char == ',' and paren_depth == 0 and bracket_depth == 0:
            items.append("".join(current).strip())
            current = []
            continue
        current.append(char)
    if current:
        items.append("".join(current).strip())

    params = []
    last_direction = "input"
    for item in items:
        if not item:
            continue
        default_val = None
        if '=' in item:
            parts = item.split('=', 1)
            item = parts[0].strip()
            default_val = parts[1].strip()

        m_dir = re.match(r'^(input|output|inout|ref)\s+(.*)', item)
        if m_dir:
            direction = m_dir.group(1)
            item = m_dir.group(2).strip()
            last_direction = direction
        else:
            direction = last_direction

        m_id = re.search(r'([a-zA-Z0-9_]+(?:\s*\[.*?\])?)$', item)
        if m_id:
            p_name = m_id.group(1).strip()
            p_type = item[:m_id.start()].strip()
            if not p_type:
                p_type = 'untyped'
        else:
            p_name = item
            p_type = 'untyped'

        params.append({
            "direction": direction,
            "type": p_type,
            "name": p_name,
            "default": default_val
        })
    return params

def _is_comment_only_line(s):
    """Return True if a stripped line contains only comment syntax (no code)."""
    if not s:
        return False
    if s.startswith('//'):
        return True
    if s.startswith('/*'):
        if '*/' in s:
            rem = re.sub(r'/\*.*?\*/', '', s).strip()
            return not rem or rem.startswith('//')
        return True
    if s.startswith('*'):
        return True
    return False


def parse_doc_and_tags_above(lines, line_idx):
    """Extract doc comments and (@uvm-ieee/@uvm-accellera/...) tags situated immediately above a declaration."""
    comment_lines = []
    idx = line_idx - 1
    # Allow small whitespace gap
    while idx >= 0 and not lines[idx].strip():
        idx -= 1
        if line_idx - idx > 3:
            return None, None, None

    in_block_comment = False
    while idx >= 0:
        l = lines[idx]
        stripped = l.strip()
        if in_block_comment:
            if '/*' in stripped:
                before = stripped.split('/*', 1)[0].strip()
                if before:
                    break
                comment_lines.insert(0, l)
                in_block_comment = False
                idx -= 1
                continue
            comment_lines.insert(0, l)
            idx -= 1
            continue

        if _is_comment_only_line(stripped):
            comment_lines.insert(0, l)
            idx -= 1
        elif stripped.endswith('*/') and '/*' not in stripped:
            in_block_comment = True
            comment_lines.insert(0, l)
            idx -= 1
        elif not stripped and comment_lines:
            # Allow at most 1 blank line inside a comment block; stop at 2+ blank lines (file header / copyright separator)
            if idx - 1 >= 0 and not lines[idx - 1].strip():
                break
            comment_lines.insert(0, l)
            idx -= 1
        else:
            break

    status, clause = extract_uvm_standard_tags(comment_lines)
    doc = clean_doc_comment(comment_lines)
    return doc, status, clause


def parse_doc_above(lines, line_idx):
    doc, _, _ = parse_doc_and_tags_above(lines, line_idx)
    return doc


_ND_MAP_TAG_RE = re.compile(
    r'^(?:CLASS|Function|Task|Method|MACRO|Group|Variable|Var|Property|Properties|'
    r'Topic|TITLE|Interface|Package|Typedef|Type|Enum|Enumeration|Port|Constant|Constants|'
    r'Parameter|Parameters|Section|File)\s*(?::|--?)\s*(?:NODOCS\s*(?::|--?)\s*)?(.*)',
    re.IGNORECASE,
)


def _normalize_nd_symbol_name(raw_name):
    if not raw_name:
        return ""
    s = re.sub(r'\s*#\s*\(.*', '', str(raw_name)).strip()
    s = re.sub(r'\(\s*\)$', '', s).strip()
    return s.lstrip('`').strip().lower()


def build_file_nd_comment_map(lines):
    """Scan all NaturalDocs comment blocks in a file and map each named tag to only its own following prose."""
    nd_map = {}
    n = len(lines)
    i = 0
    while i < n:
        st = lines[i].strip()
        if not (_is_comment_only_line(st) or st.startswith('/*')):
            i += 1
            continue
        block = []
        in_blk = False
        while i < n:
            cur = lines[i]
            cs = cur.strip()
            if in_blk:
                block.append(cur)
                if '*/' in cs:
                    in_blk = False
                i += 1
                continue
            if cs.startswith('/*'):
                block.append(cur)
                if '*/' not in cs[2:]:
                    in_blk = True
                i += 1
            elif _is_comment_only_line(cs):
                block.append(cur)
                i += 1
            elif not cs and block and i + 1 < n and (_is_comment_only_line(lines[i + 1].strip()) or lines[i + 1].strip().startswith('/*')):
                block.append(cur)
                i += 1
            else:
                break

        status, clause = extract_uvm_standard_tags(block)

        # Split block into segments per NaturalDocs header tag so each tag only owns prose before the next tag
        segments = []
        cur_tag = None
        cur_lines = []
        in_b = False
        for raw_l in block:
            s = raw_l.strip()
            if s.startswith('/*'):
                s = s[2:].strip()
                in_b = True
            if in_b:
                if '*/' in s:
                    s = s.split('*/', 1)[0].strip()
                    in_b = False
                s = re.sub(r'^\*\s?', '', s)
            elif s.startswith('//'):
                s = s[2:].strip()
            m_tag = _ND_MAP_TAG_RE.match(s)
            if m_tag:
                if cur_tag is not None:
                    segments.append((cur_tag, cur_lines))
                cur_tag = m_tag.group(1).strip()
                cur_lines = [raw_l]
            else:
                if cur_tag is not None:
                    cur_lines.append(raw_l)
        if cur_tag is not None:
            segments.append((cur_tag, cur_lines))

        for t_raw, seg_lines in segments:
            if not t_raw:
                continue
            seg_doc = clean_doc_comment(seg_lines)
            # Only keep doc if there is actual body prose (summary/full_text), otherwise None
            if seg_doc and not (seg_doc.get("summary") or seg_doc.get("full_text")):
                seg_doc = None
            norm = _normalize_nd_symbol_name(t_raw)
            if norm and norm not in nd_map:
                nd_map[norm] = (seg_doc, status, clause)
            if '::' in norm:
                short_n = norm.split('::')[-1].strip()
                if short_n and short_n not in nd_map:
                    nd_map[short_n] = (seg_doc, status, clause)

    return nd_map


def resolve_doc_for_symbol(lines, line_idx, symbol_name, nd_map=None):
    """Resolve doc for symbol, preferring per-tag split NaturalDocs comments when present."""
    norm_sym = _normalize_nd_symbol_name(symbol_name)
    if nd_map and norm_sym and norm_sym in nd_map:
        return nd_map[norm_sym]
    doc, status, clause = parse_doc_and_tags_above(lines, line_idx)
    if doc and nd_map:
        norm_title = _normalize_nd_symbol_name(doc.get("title", ""))
        if norm_title and norm_title != norm_sym and norm_title in nd_map:
            return (None, None, None)
    return doc, status, clause


def build_database(version_cfg=None, build_sqlite=None):
    if version_cfg is None:
        version_cfg = {
            "id": "uvm-1.2",
            "label": "UVM 1.2",
            "standard": "Accellera UVM 1.2",
            "sourceDir": "uvm-versions/uvm-1.2",
            "outputRoot": "versions/uvm-1.2",
            "hasLegacyNaturalDocs": True,
        }
    ver_id = version_cfg["id"]
    ver_label = version_cfg.get("label", f"UVM {ver_id}")
    source_root = BASE_DIR / version_cfg["sourceDir"]
    src_dir = source_root / "src"
    compat_dir = source_root / "compat"
    docs_index_dir = source_root / "docs" / "html" / "index"
    out_root = BASE_DIR if version_cfg.get("outputRoot", ".") in (".", "") else (BASE_DIR / version_cfg["outputRoot"])
    data_dir = out_root / "data"
    if build_sqlite is None:
        build_sqlite = (ver_id == "uvm-1.2")

    print(f"\nAnalyzing {ver_label} ({ver_id}) source files from: {src_dir}")
    assert src_dir.exists(), f"Source directory {src_dir} does not exist"

    # Data containers
    files_db = {}
    includes_list = []
    macros_db = {}
    classes_db = {}
    out_of_body_impls = []
    dpi_imports = []
    dpi_c_functions = []

    # 1. Walk and scan all files in src/ (and compat/ if present at distribution root)
    scan_entries = []
    for fpath in sorted(src_dir.rglob('*.*')):
        if fpath.is_file():
            scan_entries.append((fpath, fpath.relative_to(src_dir).as_posix()))
    if compat_dir.is_dir():
        for fpath in sorted(compat_dir.rglob('*.*')):
            if fpath.is_file() and fpath.suffix.lower() in ('.sv', '.svh', '.c', '.cc', '.h'):
                scan_entries.append((fpath, f"compat/{fpath.relative_to(compat_dir).as_posix()}"))
    print(f"Discovered {len(scan_entries)} total files.")

    for fpath, rel_path in scan_entries:
        ext = fpath.suffix.lower()
        subsystem = rel_path.split('/')[0] if '/' in rel_path else 'root'

        try:
            content = fpath.read_text(encoding='latin-1')
        except Exception as e:
            print(f"Error reading {rel_path}: {e}")
            continue

        lines = content.splitlines()
        total_lines = len(lines)
        blank_lines = sum(1 for l in lines if not l.strip())
        comment_lines = sum(1 for l in lines if l.strip().startswith(('//', '/*', '*')))
        code_lines = total_lines - blank_lines - comment_lines

        # Extract file header comment
        file_header = None
        header_raw = []
        for l in lines[:40]:
            if l.strip().startswith(('//', '/*', '*')):
                header_raw.append(l)
            elif header_raw and not l.strip():
                continue
            elif header_raw:
                break
        if header_raw:
            file_header = clean_doc_comment(header_raw)

        files_db[rel_path] = {
            "path": rel_path,
            "filename": fpath.name,
            "subsystem": subsystem,
            "extension": ext,
            "lines_total": total_lines,
            "lines_code": code_lines,
            "lines_comment": comment_lines,
            "lines_blank": blank_lines,
            "is_deprecated": 'deprecated' in rel_path.lower(),
            "header_doc": file_header,
            "includes": [],
            "included_by": [],
            "classes": [],
            "macros": []
        }

        # Handle C / C++ files in DPI
        if ext in ('.c', '.cc', '.h'):
            # Parse C functions with support for multi-line, pointers, and extern/static
            for idx, line in enumerate(lines):
                line_str = line.strip()
                if line_str.startswith(('//', '/*', '*', '#')) or not line_str:
                    continue

                # Regex matching C function definitions
                m_c = re.match(
                    r'^(?:(?:extern|static|inline)\s+)*'
                    r'((?:const\s+)?(?:unsigned\s+)?[a-zA-Z0-9_]+(?:\s*\*+|\*+\s*)?)\s*'
                    r'([a-zA-Z0-9_]+)\s*\(([\s\S]*?)\)',
                    line
                )
                if m_c:
                    ret_type = m_c.group(1).strip()
                    fn_name = m_c.group(2).strip()
                    args = m_c.group(3).strip()

                    # Avoid control flow keywords (if, while, for, switch)
                    if fn_name in ('if', 'while', 'for', 'switch', 'return', 'sizeof', 'defined'):
                        continue

                    # Check simulator target from filename
                    sim_target = 'generic'
                    if 'questa' in rel_path.lower():
                        sim_target = 'questa'
                    elif 'vcs' in rel_path.lower():
                        sim_target = 'vcs'
                    elif 'inca' in rel_path.lower():
                        sim_target = 'inca'

                    doc = parse_doc_above(lines, idx)
                    dpi_c_functions.append({
                        "file": rel_path,
                        "line": idx + 1,
                        "name": fn_name,
                        "return_type": ret_type,
                        "parameters": args,
                        "simulator_target": sim_target,
                        "doc": doc
                    })
            continue

        # SystemVerilog scanning (.sv, .svh)
        nd_comment_map = build_file_nd_comment_map(lines)
        i = 0
        while i < len(lines):
            line = lines[i]
            line_no = i + 1
            stripped = line.strip()

            # A. Includes: `include "..."
            m_inc = re.match(r'^\s*`include\s+["<](.*?)[\">]', line)
            if m_inc:
                target_inc = m_inc.group(1)
                # Resolve target path relative to src
                resolved = target_inc
                target_path = src_dir / target_inc
                if not target_path.exists():
                    # check relative to current dir
                    cand = (fpath.parent / target_inc).resolve()
                    if cand.is_relative_to(src_dir):
                        resolved = cand.relative_to(src_dir).as_posix()
                    elif compat_dir.is_dir() and cand.is_relative_to(compat_dir):
                        resolved = f"compat/{cand.relative_to(compat_dir).as_posix()}"

                includes_list.append({
                    "source": rel_path,
                    "target": target_inc,
                    "resolved": resolved,
                    "line": line_no
                })
                files_db[rel_path]["includes"].append({
                    "target": target_inc,
                    "resolved": resolved,
                    "line": line_no
                })

            # B. Macros: `define
            m_mac = re.match(r'^\s*`define\s+([a-zA-Z0-9_]+)(?:\((.*?)\))?', line)
            if m_mac and not stripped.startswith('//'):
                macro_name = m_mac.group(1)
                raw_params = m_mac.group(2)
                params_list = [p.strip() for p in raw_params.split(',')] if raw_params else []

                # Find end of macro (continuation \)
                end_line = line_no
                body_lines = [line]
                cur_i = i
                while cur_i < len(lines) and lines[cur_i].rstrip().endswith('\\'):
                    cur_i += 1
                    end_line = cur_i + 1
                    if cur_i < len(lines):
                        body_lines.append(lines[cur_i])

                # Check if it is an anti-double inclusion guard
                if is_include_guard(macro_name, rel_path, lines, i):
                    # Skip include guards from functional macro database
                    i = max(i, cur_i) + 1
                    continue

                doc, m_std_status, m_ieee_clause = resolve_doc_for_symbol(lines, i, macro_name, nd_comment_map)
                category = categorize_macro(macro_name, rel_path)
                
                # Clean body snippet
                body_snippet = "\n".join([re.sub(r'\\$', '', l).strip() for l in body_lines]).strip()
                # strip `define name part
                body_snippet = re.sub(r'^`define\s+[a-zA-Z0-9_]+(?:\(.*?\))?\s*', '', body_snippet).strip()

                macro_obj = {
                    "name": macro_name,
                    "file": rel_path,
                    "start_line": line_no,
                    "end_line": end_line,
                    "parameters": params_list,
                    "parameters_raw": raw_params,
                    "category": category,
                    "body_snippet": body_snippet[:300] if body_snippet else "",
                    "is_deprecated": category == 'deprecated' or 'deprecated' in rel_path.lower(),
                    "standard_status": m_std_status,
                    "ieee_clause": m_ieee_clause,
                    "doc": doc
                }
                macros_db[macro_name] = macro_obj
                files_db[rel_path]["macros"].append(macro_name)
                i = max(i, cur_i) + 1
                continue

            # C. DPI imports: import "DPI-C" ...
            if 'import "DPI-C"' in line:
                m_dpi = re.match(r'^\s*import\s+"DPI-C"\s+(?:context\s+)?(function|task)\s+(?:([a-zA-Z0-9_:\$\[\]]+)\s+)?([a-zA-Z0-9_]+)\s*\((.*?)\)\s*;', line)
                if m_dpi:
                    dpi_kind = m_dpi.group(1)
                    dpi_ret = m_dpi.group(2) or ("void" if dpi_kind == "function" else None)
                    dpi_name = m_dpi.group(3)
                    dpi_args = m_dpi.group(4)
                    dpi_doc = parse_doc_above(lines, i)
                    dpi_imports.append({
                        "file": rel_path,
                        "line": line_no,
                        "name": dpi_name,
                        "kind": dpi_kind,
                        "return_type": dpi_ret,
                        "parameters_raw": dpi_args,
                        "parameters": parse_parameters(dpi_args),
                        "doc": dpi_doc
                    })

            # D. Out-of-body method implementations: function/task [return_type] ClassName::MethodName(...)
            m_impl = re.match(r'^\s*(function|task)\s+(.*?)\b([a-zA-Z0-9_]+)::([a-zA-Z0-9_]+)\s*\(([\s\S]*?)(?:\)|$)', line)
            if m_impl and not stripped.startswith('//') and '``' not in line:
                m_kind = m_impl.group(1)
                m_ret = m_impl.group(2).strip() or ("void" if m_kind == "function" else None)
                c_name = m_impl.group(3)
                meth_name = m_impl.group(4)
                
                # Find start and end of this implementation
                impl_start_line = line_no
                end_token = f"end{m_kind}"
                impl_end_line = impl_start_line
                calls_super = False
                j = i
                while j < len(lines):
                    l_sub = lines[j]
                    clean_sub = re.sub(r'//.*', '', re.sub(r'"[^"]*"', '""', l_sub))
                    if f"super.{meth_name}" in clean_sub:
                        calls_super = True
                    if re.search(rf'\b{end_token}\b', clean_sub):
                        impl_end_line = j + 1
                        break
                    j += 1

                impl_doc, _, _ = resolve_doc_for_symbol(lines, i, meth_name, nd_comment_map)

                out_of_body_impls.append({
                    "class_name": c_name,
                    "method_name": meth_name,
                    "kind": m_kind,
                    "return_type": m_ret,
                    "file": rel_path,
                    "start_line": impl_start_line,
                    "end_line": impl_end_line,
                    "calls_super": calls_super,
                    "doc": impl_doc
                })

            # E. Class declarations: [virtual] class ClassName ...
            m_cls = re.match(r'^\s*(virtual\s+)?class\s+([a-zA-Z0-9_]+)', line)
            if m_cls and 'typedef' not in line and not stripped.startswith('//'):
                is_virtual = bool(m_cls.group(1))
                class_name = m_cls.group(2)
                class_start_line = line_no

                # Collect full header up to ';'
                header_lines = [line]
                h_idx = i
                while ';' not in "".join(header_lines) and h_idx < len(lines) - 1:
                    h_idx += 1
                    header_lines.append(lines[h_idx])
                full_header = " ".join(header_lines)

                # Parse extends
                m_ext = re.search(r'\bextends\s+([a-zA-Z0-9_:]+)(?:\s*#\s*\((.*?)\))?', full_header)
                extends_full = None
                extends_base = None
                if m_ext:
                    extends_base = m_ext.group(1).split('::')[-1]
                    extends_full = m_ext.group(1) + (f"#({m_ext.group(2)})" if m_ext.group(2) else "")

                # Parse parameters #( ... )
                m_params = re.search(r'class\s+[a-zA-Z0-9_]+\s*#\s*\(([\s\S]*?)\)\s*(?:extends|;)', full_header)
                class_params_raw = m_params.group(1).strip() if m_params else None

                class_doc, cls_std_status, cls_ieee_clause = resolve_doc_for_symbol(lines, i, class_name, nd_comment_map)

                # Find matching endclass
                endclass_line = class_start_line
                class_depth = 1
                methods_in_class = {}
                fields_in_class = {}
                in_macro_def = False
                k = h_idx + 1

                while k < len(lines):
                    k_line = lines[k]
                    k_no = k + 1
                    k_strip = k_line.strip()

                    # Skip preprocessor `define macro bodies (single and multi-line)
                    if in_macro_def:
                        if not k_line.rstrip().endswith('\\'):
                            in_macro_def = False
                        k += 1
                        continue
                    if re.match(r'^\s*`define\b', k_line):
                        if k_line.rstrip().endswith('\\'):
                            in_macro_def = True
                        k += 1
                        continue

                    # Nested class tracking
                    if re.match(r'^\s*(?:virtual\s+)?class\s+[a-zA-Z0-9_]+', k_line) and 'typedef' not in k_line and not k_strip.startswith('//'):
                        class_depth += 1

                    if re.match(r'^\s*endclass\b', k_line) and not k_strip.startswith('//'):
                        class_depth -= 1
                        if class_depth == 0:
                            endclass_line = k_no
                            break

                    # Methods declared inside class (handling single and multi-line declarations)
                    combined_decl = k_line
                    look_idx = k
                    if not k_strip.startswith('//') and not k_strip.startswith('*'):
                        while ('function' not in combined_decl and 'task' not in combined_decl) and (
                            any(mod in combined_decl.split() for mod in ('pure', 'virtual', 'extern', 'static', 'protected', 'local'))
                        ) and look_idx < min(len(lines) - 1, k + 3):
                            look_idx += 1
                            combined_decl = combined_decl.rstrip() + " " + lines[look_idx].strip()
                        if ('function' in combined_decl or 'task' in combined_decl) and '(' not in combined_decl:
                            while '(' not in combined_decl and ';' not in combined_decl and look_idx < min(len(lines) - 1, k + 4):
                                look_idx += 1
                                combined_decl = combined_decl.rstrip() + " " + lines[look_idx].strip()

                    m_mth = re.match(
                        r'^\s*(?:(extern|pure|virtual|local|protected|static)\s+)*'
                        r'(task|function)\b'
                        r'(.*?)\b([a-zA-Z0-9_]+)\s*\(([\s\S]*?)(?:\)|$)',
                        combined_decl
                    )
                    if m_mth and not k_strip.startswith('//') and not k_strip.startswith('*') and '::' not in combined_decl:
                        # Extract modifiers
                        prefix = combined_decl[:m_mth.start(2)]
                        modifiers = re.findall(r'\b(extern|pure|virtual|local|protected|static)\b', prefix)
                        m_kind = m_mth.group(2)
                        m_ret = m_mth.group(3).strip() or ("void" if m_kind == "function" else None)
                        m_name = m_mth.group(4)
                        m_args = m_mth.group(5)

                        # Modifiers flags
                        is_m_virtual = 'virtual' in modifiers
                        is_m_pure = 'pure' in modifiers
                        is_m_static = 'static' in modifiers
                        is_m_extern = 'extern' in modifiers
                        visibility = 'public'
                        if 'local' in modifiers:
                            visibility = 'local'
                        elif 'protected' in modifiers:
                            visibility = 'protected'

                        # Determine if inline or extern declaration
                        decl_start = k_no
                        decl_end = k_no
                        impl_file = None
                        impl_start = None
                        impl_end = None
                        is_inline = False
                        calls_super = False

                        # If multi-line arguments
                        full_decl_lines = [k_line]
                        decl_k = k
                        while ';' not in "".join(full_decl_lines) and f"end{m_kind}" not in "".join(full_decl_lines) and decl_k < len(lines) - 1:
                            decl_k += 1
                            full_decl_lines.append(lines[decl_k])
                        decl_end = decl_k + 1

                        # Re-extract complete balanced parameter list from full_decl_lines
                        clean_decl_str = re.sub(r'\s+', ' ', " ".join(re.sub(r'//.*', '', dl).strip() for dl in full_decl_lines)).strip()
                        p_open = clean_decl_str.find('(', clean_decl_str.find(m_name))
                        if p_open != -1:
                            depth = 0
                            p_close = -1
                            for ci in range(p_open, len(clean_decl_str)):
                                ch = clean_decl_str[ci]
                                if ch == '(':
                                    depth += 1
                                elif ch == ')':
                                    depth -= 1
                                    if depth == 0:
                                        p_close = ci
                                        break
                            if p_close != -1:
                                m_args = clean_decl_str[p_open + 1:p_close].strip()

                        # If not extern and not pure, find inline body
                        if not is_m_extern and not is_m_pure:
                            is_inline = True
                            impl_file = rel_path
                            impl_start = decl_start
                            # scan for endfunction/endtask
                            end_tok = f"end{m_kind}"
                            sub_k = decl_k
                            while sub_k < len(lines):
                                clean_sub = re.sub(r'//.*', '', re.sub(r'"[^"]*"', '""', lines[sub_k]))
                                if f"super.{m_name}" in clean_sub:
                                    calls_super = True
                                if re.search(rf'\b{end_tok}\b', clean_sub):
                                    impl_end = sub_k + 1
                                    break
                                sub_k += 1
                            k = sub_k  # advance
                        else:
                            k = max(decl_k, look_idx)

                        m_doc, m_std_status, m_ieee_clause = resolve_doc_for_symbol(lines, decl_start - 1, m_name, nd_comment_map)

                        methods_in_class[m_name] = {
                            "name": m_name,
                            "class": class_name,
                            "kind": m_kind,
                            "return_type": m_ret,
                            "modifiers": modifiers,
                            "visibility": visibility,
                            "is_virtual": is_m_virtual or is_m_pure,
                            "is_pure_virtual": is_m_pure,
                            "is_static": is_m_static,
                            "is_extern": is_m_extern,
                            "is_inline": is_inline,
                            "decl": {
                                "file": rel_path,
                                "start_line": decl_start,
                                "end_line": decl_end
                            },
                            "impl": {
                                "file": impl_file,
                                "start_line": impl_start,
                                "end_line": impl_end,
                                "is_inline": is_inline,
                                "calls_super": calls_super
                            } if is_inline else None,
                            "parameters": parse_parameters(m_args),
                            "parameters_raw": f"({m_args.strip()})" if (m_args and not m_args.strip().startswith('(')) else (m_args.strip() if m_args else "()"),
                            "standard_status": m_std_status,
                            "ieee_clause": m_ieee_clause,
                            "doc": m_doc,
                            "overrides": False,
                            "overridden_from": None,
                            "root_ancestor": None,
                            "is_override_of_pure_virtual": False,
                            "overridden_by": []
                        }
                    elif (
                        not k_strip.startswith('//')
                        and not k_strip.startswith('*')
                        and not k_strip.startswith('`')
                        and 'typedef' not in k_strip
                        and not re.match(r'^\s*(?:constraint|covergroup|property|sequence|begin|end|if|else|for|while|case|return)\b', k_strip)
                    ):
                        clean_f = re.sub(r'//.*$', '', k_line).strip()
                        m_fld = re.match(
                            r'^(?:(?:local|protected|static|const|rand|randc|virtual)\s+)*'
                            r'(?:(parameter|localparam)\s+)?'
                            r'([A-Za-z_][A-Za-z0-9_:]*)'
                            r'(?:\s*#\s*\([^;]*?\))?'
                            r'(?:\s*(?:signed|unsigned)\b)?'
                            r'(?:\s*\[[^\]]+\])*'
                            r'\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:\[[^\]]*\])*\s*(?:=[^;]*)?;',
                            clean_f
                        )
                        if m_fld:
                            is_param = bool(m_fld.group(1))
                            f_type = m_fld.group(2).split('::')[-1]
                            f_name = m_fld.group(3)
                            if f_type not in ('return', 'begin', 'end', 'if', 'else', 'for', 'while', 'case', 'import', 'export'):
                                f_vis = 'local' if re.search(r'\blocal\b', clean_f) else ('protected' if re.search(r'\bprotected\b', clean_f) else 'public')
                                f_kind = 'parameter' if is_param else ('port' if re.search(r'_(?:port|export|imp|socket)\b', f_type) else 'variable')
                                fields_in_class[f_name] = {
                                    "name": f_name,
                                    "kind": f_kind,
                                    "var_type": f_type,
                                    "visibility": f_vis,
                                    "file": rel_path,
                                    "line": k_no
                                }

                    k += 1

                classes_db[class_name] = {
                    "name": class_name,
                    "file": rel_path,
                    "start_line": class_start_line,
                    "end_line": endclass_line,
                    "is_virtual": is_virtual,
                    "parameters_raw": class_params_raw,
                    "extends_raw": extends_full,
                    "extends_base": extends_base,
                    "parent": extends_base,
                    "ancestors": [],
                    "children": [],
                    "descendants": [],
                    "depth": 0,
                    "is_deprecated": 'deprecated' in rel_path.lower(),
                    "standard_status": cls_std_status,
                    "ieee_clause": cls_ieee_clause,
                    "doc": class_doc,
                    "methods": methods_in_class,
                    "fields": fields_in_class
                }
                files_db[rel_path]["classes"].append(class_name)
                i = k  # advance past class

            i += 1

    print(f"Initial extraction complete:")
    print(f"- Files indexed: {len(files_db)}")
    print(f"- Classes indexed: {len(classes_db)}")
    print(f"- Macros indexed: {len(macros_db)}")
    print(f"- Out-of-body implementations: {len(out_of_body_impls)}")
    print(f"- DPI imports: {len(dpi_imports)}")
    print(f"- DPI C functions: {len(dpi_c_functions)}")

    # 2. Build reverse includes: who includes who
    for inc in includes_list:
        resolved = inc["resolved"]
        if resolved in files_db:
            files_db[resolved]["included_by"].append({
                "source": inc["source"],
                "line": inc["line"]
            })

    # 3. Match out-of-body implementations with class methods
    matched_impls = 0
    for impl in out_of_body_impls:
        c_name = impl["class_name"]
        m_name = impl["method_name"]
        if c_name in classes_db and m_name in classes_db[c_name]["methods"]:
            m_entry = classes_db[c_name]["methods"][m_name]
            m_entry["impl"] = {
                "file": impl["file"],
                "start_line": impl["start_line"],
                "end_line": impl["end_line"],
                "is_inline": False,
                "calls_super": impl["calls_super"]
            }
            # Merge doc if decl had none
            if not m_entry["doc"] and impl["doc"]:
                m_entry["doc"] = impl["doc"]
            matched_impls += 1
        elif c_name in classes_db:
            # Method was implemented out-of-body without an explicit declaration found (or macro generated)
            classes_db[c_name]["methods"][m_name] = {
                "name": m_name,
                "class": c_name,
                "kind": impl["kind"],
                "return_type": impl["return_type"],
                "modifiers": [],
                "visibility": "public",
                "is_virtual": False,
                "is_pure_virtual": False,
                "is_static": False,
                "is_extern": True,
                "is_inline": False,
                "decl": {
                    "file": impl["file"],
                    "start_line": impl["start_line"],
                    "end_line": impl["start_line"]
                },
                "impl": {
                    "file": impl["file"],
                    "start_line": impl["start_line"],
                    "end_line": impl["end_line"],
                    "is_inline": False,
                    "calls_super": impl["calls_super"]
                },
                "parameters": [],
                "parameters_raw": "",
                "doc": impl["doc"],
                "overrides": False,
                "overridden_from": None,
                "root_ancestor": None,
                "is_override_of_pure_virtual": False,
                "overridden_by": []
            }
    print(f"Matched {matched_impls} out-of-body implementations to class method declarations.")

    # 4. Bidirectional Inheritance Graph Resolution
    # Build children links and compute depth / ancestors
    for cname, cinfo in classes_db.items():
        parent_name = cinfo["extends_base"]
        if parent_name and parent_name in classes_db:
            classes_db[parent_name]["children"].append(cname)

    # Sort children for consistency
    for cname, cinfo in classes_db.items():
        cinfo["children"].sort()

    # Compute ancestors, descendants, and depth
    def get_ancestors(cname, visited=None):
        if visited is None:
            visited = set()
        if cname in visited or cname not in classes_db:
            return []
        visited.add(cname)
        parent = classes_db[cname]["extends_base"]
        if not parent or parent not in classes_db:
            return [parent] if parent else []
        return [parent] + get_ancestors(parent, visited)

    def get_descendants(cname, visited=None):
        if visited is None:
            visited = set()
        if cname in visited or cname not in classes_db:
            return []
        visited.add(cname)
        desc = []
        for child in classes_db[cname]["children"]:
            desc.append(child)
            desc.extend(get_descendants(child, visited))
        return sorted(list(set(desc)))

    for cname, cinfo in classes_db.items():
        anc = get_ancestors(cname)
        cinfo["ancestors"] = anc
        cinfo["depth"] = len(anc)
        cinfo["descendants"] = get_descendants(cname)

    # 5. Method Override Resolution (Bidirectional Child <-> Ancestor)
    total_overrides = 0
    for cname, cinfo in classes_db.items():
        for mname, minfo in cinfo["methods"].items():
            # Check ancestors
            for anc_name in cinfo["ancestors"]:
                if anc_name in classes_db and mname in classes_db[anc_name]["methods"]:
                    anc_meth = classes_db[anc_name]["methods"][mname]
                    minfo["overrides"] = True
                    minfo["overridden_from"] = anc_name
                    # Find root ancestor
                    root = anc_name
                    for deep_anc in cinfo["ancestors"][cinfo["ancestors"].index(anc_name)+1:]:
                        if deep_anc in classes_db and mname in classes_db[deep_anc]["methods"]:
                            root = deep_anc
                    minfo["root_ancestor"] = root
                    minfo["is_override_of_pure_virtual"] = anc_meth["is_pure_virtual"]
                    minfo["ancestor_decl"] = {
                        "class": anc_name,
                        "file": anc_meth["decl"]["file"],
                        "line": anc_meth["decl"]["start_line"]
                    }

                    # Add reverse link to ancestor method: overridden_by
                    anc_meth["overridden_by"].append({
                        "class": cname,
                        "file": minfo["decl"]["file"],
                        "line": minfo["decl"]["start_line"],
                        "impl_line": minfo["impl"]["start_line"] if minfo["impl"] else None
                    })
                    total_overrides += 1
                    break

    print(f"Resolved {total_overrides} overridden method relationships across class hierarchies.")

    # 6. Global Inverted Indexes
    methods_index = defaultdict(list)
    overrides_index = defaultdict(lambda: {"declared_in": [], "overridden_in": []})

    for cname, cinfo in classes_db.items():
        for mname, minfo in cinfo["methods"].items():
            methods_index[mname].append({
                "class": cname,
                "kind": minfo["kind"],
                "return_type": minfo["return_type"],
                "file": minfo["decl"]["file"],
                "line": minfo["decl"]["start_line"],
                "overrides": minfo["overrides"]
            })
            if minfo["overrides"]:
                overrides_index[mname]["overridden_in"].append({
                    "class": cname,
                    "overridden_from": minfo["overridden_from"],
                    "file": minfo["decl"]["file"],
                    "line": minfo["decl"]["start_line"]
                })
            else:
                overrides_index[mname]["declared_in"].append({
                    "class": cname,
                    "file": minfo["decl"]["file"],
                    "line": minfo["decl"]["start_line"]
                })

    symbols_index = []
    for cname, cinfo in classes_db.items():
        symbols_index.append({
            "name": cname,
            "type": "class",
            "class": None,
            "file": cinfo["file"],
            "line": cinfo["start_line"],
            "summary": cinfo["doc"]["summary"] if cinfo["doc"] else ""
        })
        for mname, minfo in cinfo["methods"].items():
            symbols_index.append({
                "name": f"{cname}::{mname}",
                "short_name": mname,
                "type": minfo["kind"],
                "class": cname,
                "file": minfo["decl"]["file"],
                "line": minfo["decl"]["start_line"],
                "summary": minfo["doc"]["summary"] if minfo["doc"] else ""
            })

    for mname, minfo in macros_db.items():
        symbols_index.append({
            "name": mname,
            "type": "macro",
            "class": None,
            "file": minfo["file"],
            "line": minfo["start_line"],
            "summary": minfo["doc"]["summary"] if minfo["doc"] else ""
        })

    # 6b. Extract Constants, Variables, Types, and Ports from NaturalDocs indices and SV sources
    existing_sym_keys = set((s["name"], s.get("class")) for s in symbols_index)

    file_lines_cache = {}
    def get_lines(rel_file):
        if rel_file not in file_lines_cache:
            if rel_file.startswith("compat/") and compat_dir.is_dir():
                p = compat_dir / rel_file[len("compat/"):]
            else:
                p = src_dir / rel_file
            if p.exists():
                try:
                    file_lines_cache[rel_file] = p.read_text(encoding="latin-1").splitlines()
                except Exception:
                    file_lines_cache[rel_file] = []
            else:
                file_lines_cache[rel_file] = []
        return file_lines_cache[rel_file]

    def find_decl_line(rel_file, sym_name, sym_type=None, parent_class=None):
        lines = get_lines(rel_file)
        if not lines:
            return 1
        clean = sym_name.split('::')[-1].split('#')[0].lstrip('+`').strip()
        if not clean:
            return 1

        pat = re.compile(r'\b' + re.escape(clean) + r'\b')

        candidates = []
        for idx, l in enumerate(lines, 1):
            s = l.strip()
            is_comment = _is_comment_only_line(s)
            if not is_comment and pat.search(l):
                candidates.append((idx, l))

        if candidates:
            if sym_type in ('constant', 'parameter'):
                for idx, l in candidates:
                    if re.search(r'\b(parameter|localparam|const)\b', l):
                        return idx
                for idx, l in candidates:
                    if re.search(r'\b(enum|typedef)\b', l) or '=' in l or ',' in l:
                        return idx
            elif sym_type in ('type', 'enum'):
                for idx, l in candidates:
                    if re.search(r'\btypedef\b', l):
                        return idx
            elif sym_type == 'port':
                for idx, l in candidates:
                    if re.search(r'\b(port|export|imp)\b', l):
                        return idx
            return candidates[0][0]

        # Scan for comment occurrence, then jump to the first code line following it
        comment_line = None
        for idx, l in enumerate(lines, 1):
            if pat.search(l):
                comment_line = idx
                break

        if comment_line:
            in_block_comment = False
            for idx in range(comment_line, min(comment_line + 60, len(lines) + 1)):
                s = lines[idx - 1].strip()
                if '/*' in s:
                    in_block_comment = True
                if '*/' in s:
                    in_block_comment = False
                    continue
                if in_block_comment or s.startswith('//') or s.startswith('*') or not s:
                    continue
                return idx
            return comment_line

        return 1

    configs = [
        ("Constants.html", "constant"),
        ("Types.html", "type"),
        ("Variables.html", "variable"),
        ("Ports.html", "port")
    ]

    extra_count = 0
    for fname, sym_type in configs:
        fpath = docs_index_dir / fname
        if not fpath.exists():
            continue
        try:
            content = fpath.read_text(encoding="latin-1")
        except Exception:
            continue

        # 1. Parse Tooltips
        tooltips = {}
        for m in re.finditer(r'<div class=CToolTip id="?([^">]+)"?>\s*<div class=[^>]+>([\s\S]*?)</div>\s*</div>', content):
            tid = m.group(1).replace('"', '').strip()
            clean_txt = re.sub(r'<[^>]+>', ' ', m.group(2)).strip()
            clean_txt = re.sub(r'\s+', ' ', clean_txt)
            tooltips[tid] = clean_txt

        # 2. Direct entries: <td class=IEntry><a href="..." ... class=ISymbol>NAME</a></td>
        for m in re.finditer(r'<td class=IEntry><a href="([^"]+)"(?:[^>]*onMouseOver="ShowTip\(event,\s*\'([^\']+)\'[^"]*")?[^>]*class=ISymbol>([^<]+)</a></td>', content):
            raw_href = m.group(1).replace('../files/', '')
            doc_file, _, _ = raw_href.partition('#')
            tid = m.group(2)
            name = html.unescape(m.group(3).strip())
            desc = tooltips.get(tid, "")

            if (name, None) in existing_sym_keys:
                continue
            existing_sym_keys.add((name, None))

            sv_rel = doc_file.replace('-svh.html', '.svh').replace('-sv.html', '.sv').replace('-txt.html', '.txt')
            line_no = find_decl_line(sv_rel, name, sym_type, None)
            var_type = ""
            if sym_type in ("variable", "port"):
                flines = get_lines(sv_rel)
                if 1 <= line_no <= len(flines):
                    m_vt = re.match(
                        r'^\s*(?:(?:local|protected|static|const|rand|randc|virtual)\s+)*([A-Za-z_][A-Za-z0-9_:]*)',
                        re.sub(r'//.*$', '', flines[line_no - 1])
                    )
                    if m_vt:
                        var_type = m_vt.group(1).split('::')[-1]

            symbols_index.append({
                "name": name,
                "type": sym_type,
                "class": None,
                "var_type": var_type or None,
                "file": sv_rel,
                "line": line_no,
                "summary": desc
            })
            extra_count += 1

        # 3. Subindex entries: <td class=IEntry><span class=ISymbol>NAME</span><div class=ISubIndex>...</div>
        for m in re.finditer(r'<td class=IEntry><span class=ISymbol>([^<]+)</span>\s*<div class=ISubIndex>([\s\S]*?)</div>', content):
            sname = html.unescape(m.group(1).strip())
            sub_html = m.group(2)
            for lm in re.finditer(r'<a\s+href="([^"]+)"(?:[^>]*onMouseOver="ShowTip\(event,\s*\'([^\']+)\'[^"]*")?[^>]*class=IParent>([^<]+)</a>', sub_html):
                raw_href = lm.group(1).replace('../files/', '')
                doc_file, _, _ = raw_href.partition('#')
                tid = lm.group(2)
                parent_class = html.unescape(lm.group(3).strip())
                desc = tooltips.get(tid, "")

                full_name = f"{parent_class}::{sname}" if parent_class else sname
                if (full_name, parent_class) in existing_sym_keys:
                    continue
                existing_sym_keys.add((full_name, parent_class))

                sv_rel = None
                if parent_class and parent_class in classes_db:
                    sv_rel = classes_db[parent_class]["file"]
                if not sv_rel:
                    sv_rel = doc_file.replace('-svh.html', '.svh').replace('-sv.html', '.sv').replace('-txt.html', '.txt')
                line_no = find_decl_line(sv_rel, sname, sym_type, parent_class)
                var_type = ""
                if sym_type in ("variable", "port"):
                    if parent_class and parent_class in classes_db and sname in classes_db[parent_class].get("fields", {}):
                        var_type = classes_db[parent_class]["fields"][sname].get("var_type", "")
                    if not var_type:
                        flines = get_lines(sv_rel)
                        if 1 <= line_no <= len(flines):
                            m_vt = re.match(
                                r'^\s*(?:(?:local|protected|static|const|rand|randc|virtual)\s+)*([A-Za-z_][A-Za-z0-9_:]*)',
                                re.sub(r'//.*$', '', flines[line_no - 1])
                            )
                            if m_vt:
                                var_type = m_vt.group(1).split('::')[-1]

                symbols_index.append({
                    "name": full_name,
                    "short_name": sname,
                    "type": sym_type,
                    "class": parent_class,
                    "var_type": var_type or None,
                    "file": sv_rel,
                    "line": line_no,
                    "summary": desc
                })
                extra_count += 1

    # 6c. AST fallback enrichment for non-legacy versions (fields, ports, parameters, top-level typedefs & enums)
    if not version_cfg.get("hasLegacyNaturalDocs", True):
        for cname, cinfo in classes_db.items():
            for fname, finfo in cinfo.get("fields", {}).items():
                if finfo.get("visibility") == "local":
                    continue
                full_name = f"{cname}::{fname}"
                if (full_name, cname) in existing_sym_keys:
                    continue
                existing_sym_keys.add((full_name, cname))
                symbols_index.append({
                    "name": full_name,
                    "short_name": fname,
                    "type": finfo.get("kind", "variable"),
                    "class": cname,
                    "var_type": finfo.get("var_type") or None,
                    "file": finfo.get("file", cinfo["file"]),
                    "line": finfo.get("line", cinfo["start_line"]),
                    "summary": ""
                })
                extra_count += 1

        typedef_re = re.compile(r'^\s*typedef\s+(?:enum|struct|class)?[\s\S]*?\b([a-zA-Z_][a-zA-Z0-9_]*)\s*;')
        enum_item_re = re.compile(r'^\s*(UVM_[A-Z0-9_]+)\b')
        for rel_path, finfo in files_db.items():
            if finfo.get("extension") not in (".sv", ".svh"):
                continue
            flines = get_lines(rel_path)
            in_enum = False
            for idx, l in enumerate(flines, 1):
                s = re.sub(r'//.*$', '', l).strip()
                if not s:
                    continue
                if re.match(r'^\s*typedef\s+enum\b', s):
                    in_enum = True
                if in_enum:
                    for em in re.finditer(r'\b(UVM_[A-Z0-9_]+)\b', s):
                        ename = em.group(1)
                        if (ename, None) not in existing_sym_keys:
                            existing_sym_keys.add((ename, None))
                            symbols_index.append({
                                "name": ename,
                                "type": "constant",
                                "class": None,
                                "var_type": None,
                                "file": rel_path,
                                "line": idx,
                                "summary": ""
                            })
                            extra_count += 1
                    if '}' in s and ';' in s:
                        in_enum = False
                m_td = typedef_re.match(s)
                if m_td and 'typedef class ' not in s:
                    tname = m_td.group(1)
                    if tname.startswith('uvm_') and (tname, None) not in existing_sym_keys:
                        existing_sym_keys.add((tname, None))
                        symbols_index.append({
                            "name": tname,
                            "type": "enum" if 'enum' in s else "type",
                            "class": None,
                            "var_type": None,
                            "file": rel_path,
                            "line": idx,
                            "summary": ""
                        })
                        extra_count += 1

    print(f"Enriched symbols_index with {extra_count} additional constants, variables, types, and ports.")

    # 7. DPI Dedicated Database
    # Bind SystemVerilog DPI imports with C implementations
    dpi_bindings = []
    for dpi_imp in dpi_imports:
        c_matches = [cf for cf in dpi_c_functions if cf["name"] == dpi_imp["name"]]
        dpi_bindings.append({
            "sv_import": dpi_imp,
            "c_implementations": c_matches
        })

    dpi_database = {
        "metadata": {
            "title": f"{ver_label} DPI (Direct Programming Interface) Database",
            "version_id": ver_id,
            "total_sv_imports": len(dpi_imports),
            "total_c_functions": len(dpi_c_functions),
            "total_bindings": len(dpi_bindings)
        },
        "sv_imports": dpi_imports,
        "c_functions": dpi_c_functions,
        "bindings": dpi_bindings
    }

    # 8. Main Database Object
    main_database = {
        "metadata": {
            "version_id": ver_id,
            "version": ver_label,
            "standard": version_cfg.get("standard", ver_label),
            "total_files": len(files_db),
            "total_classes": len(classes_db),
            "total_macros": len(macros_db),
            "total_methods": sum(len(c["methods"]) for c in classes_db.values()),
            "total_overrides": total_overrides,
            "total_symbols": len(symbols_index),
            "generated_at": date.today().isoformat()
        },
        "files": files_db,
        "classes": classes_db,
        "macros": macros_db,
        "methods_index": methods_index,
        "overrides_index": overrides_index,
        "symbols_index": symbols_index,
        "dpi": dpi_database
    }

    # Ensure data_dir exists
    data_dir.mkdir(parents=True, exist_ok=True)

    # 9. Write JSON Databases
    json_path = data_dir / "uvm_source_database.json"
    js_path = data_dir / "uvm_source_database.js"
    dpi_json_path = data_dir / "uvm_dpi_database.json"

    print(f"Writing main JSON database to {json_path}...")
    with open(json_path, 'w', encoding='utf-8') as jf:
        if ver_id == "uvm-1.2":
            json.dump(main_database, jf, indent=2, ensure_ascii=False)
        else:
            json.dump(main_database, jf, separators=(',', ':'), ensure_ascii=False)

    print(f"Writing browser JS database to {js_path}...")
    with open(js_path, 'w', encoding='utf-8') as jsf:
        jsf.write("window.UVM_SOURCE_DATABASES = window.UVM_SOURCE_DATABASES || {};\n")
        jsf.write(f"window.UVM_SOURCE_DATABASES[{json.dumps(ver_id)}] = ")
        if ver_id == "uvm-1.2":
            json.dump(main_database, jsf, indent=2, ensure_ascii=False)
        else:
            json.dump(main_database, jsf, separators=(',', ':'), ensure_ascii=False)
        jsf.write(";\n")
        if ver_id == "uvm-1.2":
            jsf.write('window.UVM_SOURCE_DATABASE = window.UVM_SOURCE_DATABASES["uvm-1.2"];\n')

    print(f"Writing DPI JSON database to {dpi_json_path}...")
    with open(dpi_json_path, 'w', encoding='utf-8') as djf:
        json.dump(dpi_database, djf, indent=2, ensure_ascii=False)

    if not build_sqlite:
        print(f"Skipping SQLite generation for {ver_id} (use --sqlite to generate).")
        print(
            f"Summary ({ver_id}): {len(files_db)} files, {len(classes_db)} classes, "
            f"{len(macros_db)} macros, {sum(len(c['methods']) for c in classes_db.values())} methods."
        )
        return main_database

    # 10. Generate SQLite Relational Database
    sqlite_path = data_dir / "uvm_source_database.sqlite"
    print(f"Building normalized SQLite database at {sqlite_path}...")
    if sqlite_path.exists():
        sqlite_path.unlink()

    conn = sqlite3.connect(sqlite_path)
    cur = conn.cursor()

    # Tables DDL
    cur.executescript("""
    PRAGMA foreign_keys = ON;

    CREATE TABLE files (
        path TEXT PRIMARY KEY,
        filename TEXT NOT NULL,
        subsystem TEXT NOT NULL,
        extension TEXT NOT NULL,
        lines_total INTEGER,
        lines_code INTEGER,
        lines_comment INTEGER,
        lines_blank INTEGER,
        is_deprecated INTEGER,
        header_summary TEXT,
        header_full TEXT
    );

    CREATE TABLE file_includes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_file TEXT NOT NULL,
        target_include TEXT NOT NULL,
        resolved_target TEXT,
        line_no INTEGER,
        FOREIGN KEY(source_file) REFERENCES files(path)
    );

    CREATE TABLE classes (
        name TEXT PRIMARY KEY,
        file TEXT NOT NULL,
        start_line INTEGER,
        end_line INTEGER,
        is_virtual INTEGER,
        parameters_raw TEXT,
        extends_raw TEXT,
        extends_base TEXT,
        parent TEXT,
        depth INTEGER,
        is_deprecated INTEGER,
        doc_summary TEXT,
        doc_full TEXT,
        ancestors_json TEXT,
        children_json TEXT,
        descendants_json TEXT,
        FOREIGN KEY(file) REFERENCES files(path)
    );

    CREATE TABLE class_methods (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        class_name TEXT NOT NULL,
        name TEXT NOT NULL,
        kind TEXT NOT NULL,
        return_type TEXT,
        modifiers TEXT,
        visibility TEXT,
        is_virtual INTEGER,
        is_pure_virtual INTEGER,
        is_static INTEGER,
        is_extern INTEGER,
        is_inline INTEGER,
        decl_file TEXT,
        decl_start_line INTEGER,
        decl_end_line INTEGER,
        impl_file TEXT,
        impl_start_line INTEGER,
        impl_end_line INTEGER,
        calls_super INTEGER,
        overrides INTEGER,
        overridden_from TEXT,
        root_ancestor TEXT,
        is_override_of_pure_virtual INTEGER,
        parameters_raw TEXT,
        parameters_json TEXT,
        doc_summary TEXT,
        doc_full TEXT,
        FOREIGN KEY(class_name) REFERENCES classes(name),
        FOREIGN KEY(decl_file) REFERENCES files(path)
    );

    CREATE TABLE method_overrides (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        child_class TEXT NOT NULL,
        ancestor_class TEXT NOT NULL,
        method_name TEXT NOT NULL,
        decl_file TEXT,
        decl_line INTEGER,
        impl_line INTEGER,
        FOREIGN KEY(child_class) REFERENCES classes(name)
    );

    CREATE TABLE macros (
        name TEXT PRIMARY KEY,
        file TEXT NOT NULL,
        start_line INTEGER,
        end_line INTEGER,
        parameters_raw TEXT,
        parameters_json TEXT,
        category TEXT NOT NULL,
        is_deprecated INTEGER,
        body_snippet TEXT,
        doc_summary TEXT,
        doc_full TEXT,
        FOREIGN KEY(file) REFERENCES files(path)
    );

    CREATE TABLE dpi_functions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        source_type TEXT NOT NULL, -- 'sv_import' or 'c_function'
        file TEXT NOT NULL,
        line INTEGER,
        kind TEXT,
        return_type TEXT,
        parameters_raw TEXT,
        doc_summary TEXT
    );

    CREATE TABLE symbols_index (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        short_name TEXT,
        type TEXT NOT NULL,
        class_name TEXT,
        file TEXT NOT NULL,
        line INTEGER,
        summary TEXT
    );

    CREATE INDEX idx_files_subsystem ON files(subsystem);
    CREATE INDEX idx_classes_extends ON classes(extends_base);
    CREATE INDEX idx_classes_depth ON classes(depth);
    CREATE INDEX idx_methods_class ON class_methods(class_name);
    CREATE INDEX idx_methods_name ON class_methods(name);
    CREATE INDEX idx_methods_overrides ON class_methods(overrides);
    CREATE INDEX idx_macros_category ON macros(category);
    CREATE INDEX idx_symbols_name ON symbols_index(name);
    CREATE INDEX idx_symbols_type ON symbols_index(type);
    """)

    # Populate files
    for f in files_db.values():
        cur.execute("""
            INSERT INTO files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            f["path"], f["filename"], f["subsystem"], f["extension"],
            f["lines_total"], f["lines_code"], f["lines_comment"], f["lines_blank"],
            1 if f["is_deprecated"] else 0,
            f["header_doc"]["summary"] if f["header_doc"] else None,
            f["header_doc"]["full_text"] if f["header_doc"] else None
        ))

    # Populate file includes
    for inc in includes_list:
        cur.execute("""
            INSERT INTO file_includes (source_file, target_include, resolved_target, line_no)
            VALUES (?, ?, ?, ?)
        """, (inc["source"], inc["target"], inc["resolved"], inc["line"]))

    # Populate classes
    for c in classes_db.values():
        cur.execute("""
            INSERT INTO classes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            c["name"], c["file"], c["start_line"], c["end_line"],
            1 if c["is_virtual"] else 0,
            c["parameters_raw"], c["extends_raw"], c["extends_base"],
            c["parent"], c["depth"], 1 if c["is_deprecated"] else 0,
            c["doc"]["summary"] if c["doc"] else None,
            c["doc"]["full_text"] if c["doc"] else None,
            json.dumps(c["ancestors"]),
            json.dumps(c["children"]),
            json.dumps(c["descendants"])
        ))

        # Populate class methods
        for m in c["methods"].values():
            cur.execute("""
                INSERT INTO class_methods (
                    class_name, name, kind, return_type, modifiers, visibility,
                    is_virtual, is_pure_virtual, is_static, is_extern, is_inline,
                    decl_file, decl_start_line, decl_end_line,
                    impl_file, impl_start_line, impl_end_line, calls_super,
                    overrides, overridden_from, root_ancestor, is_override_of_pure_virtual,
                    parameters_raw, parameters_json, doc_summary, doc_full
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                c["name"], m["name"], m["kind"], m["return_type"],
                ",".join(m["modifiers"]), m["visibility"],
                1 if m["is_virtual"] else 0, 1 if m["is_pure_virtual"] else 0,
                1 if m["is_static"] else 0, 1 if m["is_extern"] else 0,
                1 if m["is_inline"] else 0,
                m["decl"]["file"], m["decl"]["start_line"], m["decl"]["end_line"],
                m["impl"]["file"] if m["impl"] else None,
                m["impl"]["start_line"] if m["impl"] else None,
                m["impl"]["end_line"] if m["impl"] else None,
                1 if (m["impl"] and m["impl"]["calls_super"]) else 0,
                1 if m["overrides"] else 0,
                m["overridden_from"], m["root_ancestor"],
                1 if m["is_override_of_pure_virtual"] else 0,
                m["parameters_raw"], json.dumps(m["parameters"]),
                m["doc"]["summary"] if m["doc"] else None,
                m["doc"]["full_text"] if m["doc"] else None
            ))

            # Populate method overrides table
            if m["overrides"]:
                cur.execute("""
                    INSERT INTO method_overrides (child_class, ancestor_class, method_name, decl_file, decl_line, impl_line)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    c["name"], m["overridden_from"], m["name"],
                    m["decl"]["file"], m["decl"]["start_line"],
                    m["impl"]["start_line"] if m["impl"] else None
                ))

    # Populate macros
    for m in macros_db.values():
        cur.execute("""
            INSERT INTO macros VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            m["name"], m["file"], m["start_line"], m["end_line"],
            m["parameters_raw"], json.dumps(m["parameters"]),
            m["category"], 1 if m["is_deprecated"] else 0,
            m["body_snippet"],
            m["doc"]["summary"] if m["doc"] else None,
            m["doc"]["full_text"] if m["doc"] else None
        ))

    # Populate DPI functions
    for dpi_sv in dpi_imports:
        cur.execute("""
            INSERT INTO dpi_functions (name, source_type, file, line, kind, return_type, parameters_raw, doc_summary)
            VALUES (?, 'sv_import', ?, ?, ?, ?, ?, ?)
        """, (
            dpi_sv["name"], dpi_sv["file"], dpi_sv["line"], dpi_sv["kind"],
            dpi_sv["return_type"], dpi_sv["parameters_raw"],
            dpi_sv["doc"]["summary"] if dpi_sv["doc"] else None
        ))

    for dpi_c in dpi_c_functions:
        cur.execute("""
            INSERT INTO dpi_functions (name, source_type, file, line, kind, return_type, parameters_raw, doc_summary)
            VALUES (?, 'c_function', ?, ?, 'function', ?, ?, ?)
        """, (
            dpi_c["name"], dpi_c["file"], dpi_c["line"],
            dpi_c["return_type"], dpi_c["parameters"],
            dpi_c["doc"]["summary"] if dpi_c["doc"] else None
        ))

    # Populate symbols index
    for s in symbols_index:
        cur.execute("""
            INSERT INTO symbols_index (name, short_name, type, class_name, file, line, summary)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            s["name"], s.get("short_name"), s["type"], s.get("class"),
            s["file"], s["line"], s.get("summary")
        ))

    conn.commit()
    conn.close()

    print(f"SQLite database built successfully: {sqlite_path}")
    print("\nSummary Statistics:")
    print(f"- Total Files: {len(files_db)}")
    print(f"- Total Classes: {len(classes_db)}")
    print(f"- Total Macros (excluding include guards): {len(macros_db)}")
    print(f"- Total Class Methods: {sum(len(c['methods']) for c in classes_db.values())}")
    print(f"- Total Overridden Methods: {total_overrides}")
    print(f"- Total Indexed Symbols: {len(symbols_index)}")
    print(f"- DPI SV Imports: {len(dpi_imports)}, C Functions: {len(dpi_c_functions)}")

def main():
    parser = argparse.ArgumentParser(description="Build UVM AST & symbol databases for one or all versions.")
    parser.add_argument("--version", help="Specific version ID from config/uvm_versions.json (default: 1.2)")
    parser.add_argument("--all", action="store_true", help="Build databases for all registered versions")
    parser.add_argument("--sqlite", action="store_true", help="Force SQLite database generation for non-1.2 versions")
    args = parser.parse_args()

    reg = load_version_registry()
    versions = reg.get("versions", [])

    if args.all:
        targets = versions
    elif args.version:
        targets = [v for v in versions if v["id"] == args.version]
        if not targets:
            raise SystemExit(f"Unknown version '{args.version}' in {REGISTRY_PATH}")
    else:
        default_id = reg.get("defaultVersion", "uvm-1.2")
        targets = [v for v in versions if v["id"] == default_id] or versions[:1]

    for ver_cfg in targets:
        use_sqlite = True if args.sqlite else (ver_cfg["id"] == "uvm-1.2")
        build_database(ver_cfg, build_sqlite=use_sqlite)


if __name__ == "__main__":
    main()
