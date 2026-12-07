#!/usr/bin/env python3
"""
Unified Multi-Version Overlay Compiler (UVM 1.2 Base + IEEE 1800.2-2017 / 2020).

Computes 10-bit version presence bitmasks (`vm`), lifecycle tags (`since`, `removedIn`),
signature/parent evolution maps, and per-version source file/line mappings across all
10 official Accellera UVM releases, then:
1. Stamps existing UVM 1.2 `docs_view/` pages in place with `data-uvm-vm`, signature
   breakpoints, versioned source maps, and IEEE 1800.2 member/class/macro additions.
2. Generates the ~33 brand-new IEEE 1800.2 `.svh` reference pages directly into the
   unified `docs_view/` directory using the identical shell, TOC, and `doc_page.js` setup.
"""

import html
import json
import re
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import page_builder_common as pbc
import uvm_prose_bridge as prose_bridge
import uvm_release_docs

BASE_DIR = Path(__file__).resolve().parent.parent
REGISTRY_PATH = BASE_DIR / "config" / "uvm_versions.json"
DIFFS_JSON_PATH = BASE_DIR / "data" / "version_diffs.json"

SUBSYSTEM_CATEGORIES = OrderedDict([
    ("base", "Base"),
    ("comps", "Components"),
    ("seq", "Sequences"),
    ("tlm1", "TLM"),
    ("tlm2", "TLM"),
    ("reg", "Registers"),
    ("dap", "Configuration and Resources"),
    ("dpi", "DPI-C Interface"),
    ("macros", "Macros"),
    ("compat", "Compatibility (compat)"),
    ("deprecated", "Deprecated"),
    ("root", "Base"),
])


def _is_internal_symbol(name: str) -> bool:
    return bool(name) and (
        name.startswith("m_")
        or name.startswith("M_")
        or name in ("get_t", "process_container_c", "sev_id_struct")
    )


def _src_rel_to_doc_rel(src_rel: str) -> str:
    if src_rel.endswith(".svh"):
        return src_rel[:-4] + "-svh.html"
    if src_rel.endswith(".sv"):
        return src_rel[:-3] + "-sv.html"
    if src_rel.endswith(".h"):
        return src_rel[:-2] + "-h.html"
    if src_rel.endswith(".c"):
        return src_rel[:-2] + "-c.html"
    return src_rel + ".html"


def _doc_rel_to_src_rel(doc_rel: str) -> str:
    if doc_rel.endswith("-svh.html"):
        return doc_rel[:-9] + ".svh"
    if doc_rel.endswith("-sv.html"):
        return doc_rel[:-8] + ".sv"
    if doc_rel.endswith("-h.html"):
        return doc_rel[:-7] + ".h"
    if doc_rel.endswith("-c.html"):
        return doc_rel[:-7] + ".c"
    return doc_rel


def _normalize_class_name(raw_name: str) -> str:
    return re.sub(r'#\([^)]*\)', '', raw_name or '').strip()


def _render_undocumented_notice(
    root_rel: str,
    src_file: str,
    src_line: int,
    ver_prefix: str = "",
    prefix_text: str = "Refer to IEEE 1800.2 LRM or ",
    link_text: str = "inspect source code",
) -> str:
    src_href = f"{root_rel}{ver_prefix}src_view/{src_file}.html#L{src_line}"
    return (
        f'<span class="undocumented-notice">'
        f'<svg class="undoc-icon" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
        f'<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>'
        f'<span>{prefix_text}'
        f'<a href="{src_href}" class="src-code-link undoc-src-link" data-src-file="{html.escape(src_file)}" data-src-line="{src_line}">{link_text}</a>'
        f'</span></span>'
    )


def _render_internal_collapsible(
    title_label: str,
    inner_html: str,
    vm: Optional[int] = 1023,
    note_html: Optional[str] = None,
    section_id: Optional[str] = None,
) -> str:
    note = note_html or 'Internal UVM implementation symbols (<code>m_*</code> / <code>M_*</code>) extracted from source.'
    id_attr = f' id="{section_id}"' if section_id else ''
    vm_attr = f' data-uvm-vm="{vm}"' if vm is not None else ''
    return f'''<details class="internal-details-section"{id_attr}{vm_attr}>
  <summary class="internal-section-header">
    <span class="internal-header-title">
      <svg class="internal-chevron" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 18 15 12 9 6"/></svg>
      <span>{html.escape(title_label)}</span>
    </span>
    <span class="badge-internal">Internal</span>
  </summary>
  <p class="internal-section-note">{note}</p>
  <div class="internal-section-body">
{inner_html}
  </div>
</details>'''


def format_method_prototype_html(mname: str, minfo: Dict[str, Any]) -> str:
    """Render an AST method prototype table matching UVM 1.2 NaturalDocs structure."""
    mods = []
    if minfo.get("visibility") in ("local", "protected"):
        mods.append(minfo["visibility"])
    if minfo.get("is_static"):
        mods.append("static")
    if minfo.get("is_pure_virtual"):
        mods.append("pure virtual")
    elif minfo.get("is_virtual"):
        mods.append("virtual")
    mod_prefix = (" ".join(mods) + " ") if mods else ""
    m_kind = minfo.get("kind") or "function"
    m_ret = (minfo.get("return_type") or "").strip()
    if not m_ret and m_kind == "function" and mname != "new":
        m_ret = "void"
    m_params = minfo.get("parameters_raw") or "()"
    ret_part = f"{html.escape(m_ret)} " if m_ret else ""
    inner_p = m_params[1:-1].strip() if (m_params.startswith("(") and m_params.endswith(")")) else m_params.strip()
    params_struct = minfo.get("parameters") or []
    if inner_p and (len(m_params) > 72 or inner_p.count(",") >= 2) and len(params_struct) >= 2:
        has_defaults = any(p.get("default") is not None for p in params_struct)
        col_span = 5 if has_defaults else 3
        rows = [
            f'<tr><td class="PBeforeParameters" colspan="{col_span}">{html.escape(mod_prefix)}{html.escape(m_kind)} {ret_part}'
            f'{html.escape(mname)}(</td></tr>'
        ]
        for pi, p in enumerate(params_struct):
            comma = "," if pi < len(params_struct) - 1 else ""
            p_dir = (p.get("direction") or "").strip()
            p_type = (p.get("type") or "").strip()
            p_name = (p.get("name") or "").strip()
            p_def = p.get("default")
            dir_prefix = f"{html.escape(p_dir)} " if p_dir and p_dir != "input" else ""
            type_html = f'{dir_prefix}{html.escape(p_type)}&nbsp;' if (dir_prefix or p_type) else ""
            if has_defaults:
                def_prefix = "&nbsp;=&nbsp;" if p_def is not None else ""
                def_val = html.escape(str(p_def) + comma) if p_def is not None else ""
                name_val = html.escape(p_name) if p_def is not None else html.escape(p_name + comma)
                rows.append(
                    f'<tr><td>&nbsp;&nbsp;&nbsp;</td>'
                    f'<td class="PType" nowrap>{type_html}</td>'
                    f'<td class="PParameter" nowrap>{name_val}</td>'
                    f'<td class="PDefaultValuePrefix">{def_prefix}</td>'
                    f'<td class="PDefaultValue">{def_val}</td></tr>'
                )
            else:
                rows.append(
                    f'<tr><td>&nbsp;&nbsp;&nbsp;</td>'
                    f'<td class="PType" nowrap>{type_html}</td>'
                    f'<td class="PParameter" nowrap>{html.escape(p_name + comma)}</td></tr>'
                )
        rows.append(f'<tr><td class="PAfterParameters" colspan="{col_span}">)</td></tr>')
        return f'<table border="0" cellspacing="0" cellpadding="0" class="Prototype"><tr><td><table border="0" cellspacing="0" cellpadding="0">{"".join(rows)}</table></td></tr></table>'

    return (
        f'<table border="0" cellspacing="0" cellpadding="0" class="Prototype"><tr><td>'
        f'{html.escape(mod_prefix)}{html.escape(m_kind)} {ret_part}'
        f'{html.escape(mname)} {html.escape(m_params)}'
        f'</td></tr></table>'
    )


def format_macro_prototype_html(mname: str, minfo: Dict[str, Any]) -> str:
    """Render a compact AST macro signature prototype."""
    params = (minfo.get("params_raw") or "").strip()
    p_str = f"({html.escape(params)})" if params else ""
    return (
        f'<table border="0" cellspacing="0" cellpadding="0" class="Prototype"><tr><td>'
        f'`define {html.escape(mname)}{p_str}'
        f'</td></tr></table>'
    )


def format_class_prototype_html(cname: str, cinfo: Dict[str, Any]) -> str:
    """Render a class declaration prototype table."""
    virt_kw = "virtual " if cinfo.get("is_virtual") else ""
    c_params = cinfo.get("parameters_raw")
    param_txt = f" #({html.escape(c_params)})" if c_params else ""
    ext_raw = cinfo.get("extends_raw") or ""
    ext_part = f" extends {html.escape(ext_raw)}" if ext_raw else ""
    return (
        f'<table border="0" cellspacing="0" cellpadding="0" class="Prototype"><tr><td>'
        f'{html.escape(virt_kw)}class {html.escape(cname)}{param_txt}{ext_part}'
        f'</td></tr></table>'
    )


def _norm_sig_key(minfo: Dict[str, Any]) -> str:
    mods = []
    if minfo.get("visibility") in ("local", "protected"):
        mods.append(minfo["visibility"])
    if minfo.get("is_static"):
        mods.append("static")
    if minfo.get("is_pure_virtual"):
        mods.append("pure_virtual")
    elif minfo.get("is_virtual"):
        mods.append("virtual")
    ret = re.sub(r'\s+', ' ', (minfo.get("return_type") or "")).strip()
    params = re.sub(r'\s+', ' ', (minfo.get("parameters_raw") or "()")).strip()
    kind = minfo.get("kind") or "function"
    return f"{','.join(mods)}|{kind}|{ret}|{params}"


def _build_attr_str(attrs: Dict[str, str]) -> str:
    parts = []
    for k, v in attrs.items():
        if v is not None and v != "":
            parts.append(f'{k}="{html.escape(str(v), quote=True)}"')
    return (" " + " ".join(parts)) if parts else ""


class OverlayIndex:
    """In-memory multi-version metadata index built from all 10 AST databases."""

    def __init__(self, versions: List[Dict[str, Any]]):
        self.versions = versions
        self.version_order = [v["id"] for v in versions]
        self.version_bits = {v["id"]: (1 << idx) for idx, v in enumerate(versions)}
        self.all_mask = (1 << len(versions)) - 1
        self.ver_cfg_map = {v["id"]: v for v in versions}
        self.dbs: Dict[str, Dict[str, Any]] = {}
        self.classes: Dict[str, Dict[str, Any]] = {}
        self.methods: Dict[str, Dict[str, Any]] = {}
        self.macros: Dict[str, Dict[str, Any]] = {}
        self.files: Dict[str, Dict[str, Any]] = {}
        self.doc_to_file_meta: Dict[str, Dict[str, Any]] = {}
        self.new_doc_files: List[Dict[str, Any]] = []
        self.native_nd_latest: Dict[str, Any] = {"classes": {}, "members": {}, "globals": {}}
        self.uvm12_nd: Dict[str, Any] = {"classes": {}, "members": {}, "globals": {}}
        self.symbol_deviations: Dict[str, Any] = uvm_release_docs.load_all_release_docs(self.version_order).get("symbol_deviations", {})

    def compute_lifecycle(self, vm: int) -> Tuple[str, str]:
        since = ""
        removed_in = ""
        seen_present = False
        for vid in self.version_order:
            bit = self.version_bits[vid]
            present = bool(vm & bit)
            if present:
                if not since and (vm & 1) == 0:
                    since = vid
                seen_present = True
            elif seen_present and not removed_in:
                removed_in = vid
        return since, removed_in

    def get_parent_for_version(self, cname: str, vid: str) -> str:
        cmeta = self.classes.get(cname)
        if not cmeta:
            return ""
        p = cmeta["parentByVer"].get(vid)
        if p is not None:
            return p
        return cmeta.get("defaultParent") or ""

    def get_src_href(self, vid: str, rel_file: str, line_num: int, root_rel: str = "") -> str:
        clean_f = (rel_file or "").lstrip("/")
        if vid == "1.2":
            return f"{root_rel}src_view/{clean_f}.html#L{line_num}"
        return f"{root_rel}versions/{vid}/src_view/{clean_f}.html#L{line_num}"

    def find_symbol_src_by_ver(self, rel_file: str, sym_name: str) -> Dict[str, Tuple[str, int]]:
        """Resolve per-version (file, line) for package/global/non-method symbols via AST symbols_index & source scan."""
        if not rel_file or not sym_name:
            return {}
        clean_sym = sym_name.split(".")[-1].lstrip("`").strip()
        clean_sym = re.sub(r'#\([^)]*\)', '', clean_sym).strip()
        if not clean_sym:
            return {}

        if not hasattr(self, "_sym_idx_cache"):
            self._sym_idx_cache: Dict[str, Dict[Tuple[str, str], int]] = {}
            self._file_lines_cache: Dict[Tuple[str, str], List[str]] = {}
            for vid, db in self.dbs.items():
                fmap: Dict[Tuple[str, str], int] = {}
                for s in db.get("symbols_index", []):
                    sf = s.get("file") or ""
                    ln = s.get("line") or 0
                    if not sf or ln <= 1:
                        continue
                    sn = (s.get("short_name") or s.get("name") or "").lstrip("`").strip()
                    if sn:
                        fmap.setdefault((sf, sn), ln)
                self._sym_idx_cache[vid] = fmap

        out: Dict[str, Tuple[str, int]] = {}
        decl_pat = re.compile(
            r'^\s*(?:(?:virtual|static|protected|local|pure|extern|automatic)\s+)*'
            r'(?:function|task|typedef|enum|struct|class|const|parameter|localparam|`define)\b.*\b'
            + re.escape(clean_sym) + r'\b'
        )
        plusarg_pat = re.compile(re.escape(clean_sym)) if clean_sym.startswith("+") else None

        for vid in self.version_order:
            ln = self._sym_idx_cache.get(vid, {}).get((rel_file, clean_sym))
            if ln:
                out[vid] = (rel_file, ln)
                continue
            cache_k = (vid, rel_file)
            lines = self._file_lines_cache.get(cache_k)
            if lines is None:
                vcfg = self.ver_cfg_map.get(vid)
                src_base = (BASE_DIR / "uvm-versions" / "uvm-1.2" / "src") if vid == "1.2" else (BASE_DIR / vcfg["sourceDir"] / "src" if vcfg else None)
                fp = (src_base / rel_file) if src_base else None
                if fp and fp.is_file():
                    lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
                else:
                    lines = []
                self._file_lines_cache[cache_k] = lines
            if not lines:
                continue
            pat = plusarg_pat or decl_pat
            for idx_l, ltxt in enumerate(lines, 1):
                if pat.search(ltxt):
                    out[vid] = (rel_file, idx_l)
                    break
        return out

    def collect_toplevel_funcs_for_file(self, rel_file: str) -> Dict[str, Dict[str, Any]]:
        """Extract package-level (non-class) functions and tasks across all 10 releases for `rel_file`."""
        if not rel_file:
            return {}
        if not hasattr(self, "_toplevel_func_cache"):
            self._toplevel_func_cache: Dict[str, Dict[str, Dict[str, Any]]] = {}
        if rel_file in self._toplevel_func_cache:
            return self._toplevel_func_cache[rel_file]

        funcs: Dict[str, Dict[str, Any]] = {}
        func_start_re = re.compile(
            r'^\s*(?:(?:automatic|static)\s+)*(function|task)\s+(.+)$'
        )
        ieee_re = re.compile(r'@uvm-ieee\s+(1800\.2-\d{4})(?:\s+auto)?\s+([0-9]+(?:\.[0-9]+)*(?:\.[a-z0-9]+)?)', re.I)

        for vid in self.version_order:
            vbit = self.version_bits[vid]
            vcfg = self.ver_cfg_map.get(vid)
            src_base = (BASE_DIR / "uvm-versions" / "uvm-1.2" / "src") if vid == "1.2" else (BASE_DIR / vcfg["sourceDir"] / "src" if vcfg else None)
            fp = (src_base / rel_file) if src_base else None
            if not fp or not fp.is_file():
                continue
            lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
            class_depth = 0
            in_block_comment = False
            i = 0
            n = len(lines)
            while i < n:
                raw = lines[i]
                st = raw.strip()
                if in_block_comment:
                    if "*/" in st:
                        in_block_comment = False
                    i += 1
                    continue
                if st.startswith("/*"):
                    if "*/" not in st:
                        in_block_comment = True
                    i += 1
                    continue
                if st.startswith("//") or not st:
                    i += 1
                    continue
                if re.match(r'^(?:virtual\s+|interface\s+)?class\b', st):
                    class_depth += 1
                    i += 1
                    continue
                if re.match(r'^endclass\b', st):
                    class_depth = max(0, class_depth - 1)
                    i += 1
                    continue
                if class_depth == 0 and not st.startswith("extern ") and not st.startswith("typedef "):
                    fm = func_start_re.match(raw)
                    if fm:
                        kind = fm.group(1)
                        # Gather full header up to ';' or ')'
                        decl_buf = [st]
                        j = i
                        while ';' not in decl_buf[-1] and j + 1 < n and len(decl_buf) < 12:
                            j += 1
                            decl_buf.append(lines[j].strip())
                        full_decl = re.sub(r'\s+', ' ', " ".join(decl_buf))
                        # Strip leading qualifiers + kind
                        rest = re.sub(r'^(?:(?:automatic|static)\s+)*(?:function|task)\s+', '', full_decl)
                        # Parse: [return_type] name [(params)];
                        pm = re.match(r'^(.*?)\b([A-Za-z_][A-Za-z0-9_]*)\s*(\([^;]*\))?\s*;', rest)
                        if pm:
                            ret_type = (pm.group(1) or "").strip()
                            fname = pm.group(2)
                            params_raw = (pm.group(3) or "()").strip()
                            # Collect doc comments / @uvm tags immediately above line i
                            doc_lines: List[str] = []
                            std_status = ""
                            ieee_clause = ""
                            k = i - 1
                            while k >= 0 and (i - k) <= 35:
                                ks = lines[k].strip()
                                if not ks:
                                    if doc_lines:
                                        break
                                    k -= 1
                                    continue
                                if ks.startswith("//"):
                                    body_c = ks[2:].strip()
                                    im = ieee_re.search(body_c)
                                    if im:
                                        std_status = "ieee"
                                        ieee_clause = f"{im.group(1)} §{im.group(2)}"
                                    elif "@uvm-accellera" in body_c:
                                        std_status = std_status or "accellera"
                                    elif "@uvm-contrib" in body_c:
                                        std_status = std_status or "contrib"
                                    elif "@uvm-compat" in body_c:
                                        std_status = std_status or "compat"
                                    elif not re.match(r'^-+$', body_c):
                                        doc_lines.insert(0, body_c)
                                    k -= 1
                                    continue
                                break
                            minfo = {
                                "kind": kind,
                                "return_type": ret_type,
                                "parameters_raw": params_raw,
                                "ieee_clause": ieee_clause,
                                "standard_status": std_status,
                                "doc": {"full_text": "\n".join(doc_lines)} if doc_lines else None,
                            }
                            fmeta = funcs.setdefault(fname, {
                                "vm": 0,
                                "class": "",
                                "name": fname,
                                "sigKeyByVer": {},
                                "sigHtmlByVer": {},
                                "ieeeByVer": {},
                                "statusByVer": {},
                                "srcByVer": {},
                                "latestVer": vid,
                                "latestInfo": minfo,
                            })
                            fmeta["vm"] |= vbit
                            fmeta["latestVer"] = vid
                            fmeta["latestInfo"] = minfo
                            fmeta["sigKeyByVer"][vid] = _norm_sig_key(minfo)
                            fmeta["sigHtmlByVer"][vid] = format_method_prototype_html(fname, minfo)
                            if ieee_clause:
                                fmeta["ieeeByVer"][vid] = ieee_clause
                            if std_status:
                                fmeta["statusByVer"][vid] = std_status
                            fmeta["srcByVer"][vid] = (rel_file, i + 1)
                i += 1

        for fname, fmeta in funcs.items():
            since_v, rem_v = self.compute_lifecycle(fmeta["vm"])
            fmeta["since"] = since_v
            fmeta["removedIn"] = rem_v
            sig_keys = set(fmeta["sigKeyByVer"].values())
            if len(sig_keys) > 1:
                compact_sig = {}
                base_k = fmeta["sigKeyByVer"].get("1.2")
                for vid in self.version_order:
                    if vid in fmeta["sigKeyByVer"] and fmeta["sigKeyByVer"][vid] != base_k:
                        compact_sig[vid] = fmeta["sigHtmlByVer"][vid]
                if compact_sig:
                    fmeta["compactSigMap"] = compact_sig

        self._toplevel_func_cache[rel_file] = funcs
        return funcs

    def ensure_xref_tables(
        self,
        class_to_doc: Dict[str, str],
        src_to_doc: Optional[Dict[str, str]] = None,
        doc_anchor_maps: Optional[Dict[str, Dict[str, str]]] = None,
    ) -> None:
        """Build fast cross-reference lookup tables for NaturalDocs <symbol> links."""
        if getattr(self, "_xref_tables", None) is not None:
            return
        src_to_doc = src_to_doc or {}
        doc_anchor_maps = doc_anchor_maps or {}

        cls_map: Dict[str, Tuple[str, str]] = {}
        for cname, cmeta in self.classes.items():
            doc_rel = class_to_doc.get(cname)
            if not doc_rel:
                cfile = cmeta["srcByVer"].get(cmeta["latestVer"], ("", 1))[0]
                doc_rel = src_to_doc.get(cfile) or (_src_rel_to_doc_rel(cfile) if cfile else "")
            if doc_rel:
                anchor = doc_anchor_maps.get(doc_rel, {}).get(cname, cname)
                cls_map[cname] = (doc_rel, anchor)
        for cname, doc_rel in class_to_doc.items():
            if cname not in cls_map and doc_rel:
                anchor = doc_anchor_maps.get(doc_rel, {}).get(cname, cname)
                cls_map[cname] = (doc_rel, anchor)

        macro_map: Dict[str, Tuple[str, str]] = {}
        for mname, mmeta in self.macros.items():
            mf = mmeta["srcByVer"].get(mmeta["latestVer"], ("", 1))[0]
            doc_rel = src_to_doc.get(mf) or (_src_rel_to_doc_rel(mf) if mf else "")
            if doc_rel:
                anchor = doc_anchor_maps.get(doc_rel, {}).get(mname, mname)
                macro_map[mname] = (doc_rel, anchor)

        method_map: Dict[str, Tuple[str, str]] = {}
        unique_methods: Dict[str, Optional[Tuple[str, str]]] = {}
        for mkey, mmeta in self.methods.items():
            cname = mmeta["class"]
            mname = mmeta["name"]
            c_target = cls_map.get(cname)
            if c_target:
                doc_rel = c_target[0]
            else:
                mf = mmeta["srcByVer"].get(mmeta["latestVer"], ("", 1))[0]
                doc_rel = src_to_doc.get(mf) or (_src_rel_to_doc_rel(mf) if mf else "")
            if not doc_rel:
                continue
            raw_anchor = f"{cname}.{mname}"
            anchor = doc_anchor_maps.get(doc_rel, {}).get(raw_anchor, raw_anchor)
            target = (doc_rel, anchor)
            method_map[mkey] = target
            method_map[raw_anchor] = target
            if mname not in unique_methods:
                unique_methods[mname] = target
            elif unique_methods[mname] != target:
                unique_methods[mname] = None

        toplevel_map: Dict[str, Tuple[str, str]] = {}
        file_map: Dict[str, Tuple[str, str]] = {}
        for rel_file in self.files:
            doc_rel = src_to_doc.get(rel_file) or _src_rel_to_doc_rel(rel_file)
            if not doc_rel:
                continue
            file_map[rel_file] = (doc_rel, "")
            file_map[Path(rel_file).name] = (doc_rel, "")
            for fname in self.collect_toplevel_funcs_for_file(rel_file):
                anchor = doc_anchor_maps.get(doc_rel, {}).get(fname, fname)
                toplevel_map.setdefault(fname, (doc_rel, anchor))

        # Index non-method AST symbols (type, enum, constant, variable, port, macro) across all releases
        extra_sym_map: Dict[str, Tuple[str, str]] = {}
        for vid in self.version_order:
            db = self.dbs.get(vid)
            if not db:
                continue
            for sym in db.get("symbols_index", []):
                stype = sym.get("type")
                if stype not in ("constant", "variable", "type", "port", "enum", "macro"):
                    continue
                sname = (sym.get("short_name") or sym.get("name") or "").strip()
                if not sname or sname in extra_sym_map:
                    continue
                cname = (sym.get("class") or "").strip()
                sfile = sym.get("file") or ""
                doc_rel = (cls_map[cname][0] if cname in cls_map else "") or src_to_doc.get(sfile) or (_src_rel_to_doc_rel(sfile) if sfile else "")
                if not doc_rel:
                    continue
                anchor_key = f"{cname}.{sname}" if cname else sname
                anchor = doc_anchor_maps.get(doc_rel, {}).get(anchor_key) or doc_anchor_maps.get(doc_rel, {}).get(sname) or sname
                extra_sym_map[sname] = (doc_rel, anchor)
                if cname:
                    method_map.setdefault(f"{cname}::{sname}", (doc_rel, anchor))
                    method_map.setdefault(f"{cname}.{sname}", (doc_rel, anchor))

        # Index all NaturalDocs / overlay anchor keys (e.g. "Field Macros", "UVM_FATAL", "uvm_phase_state")
        anchor_map: Dict[str, Tuple[str, str]] = {}
        for doc_rel, amap in doc_anchor_maps.items():
            for raw_k, target_id in amap.items():
                if not raw_k or raw_k.startswith("doc-nav-"):
                    continue
                anchor_map.setdefault(raw_k, (doc_rel, target_id or raw_k))
                if "." in raw_k:
                    short_k = raw_k.split(".", 1)[1]
                    anchor_map.setdefault(short_k, (doc_rel, target_id or raw_k))
                if "_" in raw_k:
                    anchor_map.setdefault(raw_k.replace("_", " "), (doc_rel, target_id or raw_k))

        self._xref_tables = {
            "classes": cls_map,
            "macros": macro_map,
            "methods": method_map,
            "unique_methods": {k: v for k, v in unique_methods.items() if v is not None},
            "toplevel": toplevel_map,
            "files": file_map,
            "extra": extra_sym_map,
            "anchors": anchor_map,
        }

    def resolve_doc_xref(
        self,
        sym_str: str,
        owner_cls: Optional[str] = None,
    ) -> Optional[Tuple[str, str]]:
        """Resolve a NaturalDocs `<symbol>` cross-reference into `(doc_rel, anchor)`."""
        tables = getattr(self, "_xref_tables", None)
        if not tables or not sym_str:
            return None
        s = re.sub(r'#\([^)]*\)', '', sym_str.strip())
        s = re.sub(r'\(\s*\)$', '', s).strip()
        if not s:
            return None

        if s.startswith("`"):
            m_clean = s.lstrip("`").strip()
            return tables["macros"].get(m_clean) or tables["extra"].get(m_clean) or tables["anchors"].get(m_clean)

        if "::" in s or "." in s:
            sep = "::" if "::" in s else "."
            cpart, mpart = s.split(sep, 1)
            cpart = cpart.strip()
            mpart = mpart.strip()
            res = tables["methods"].get(f"{cpart}::{mpart}")
            if res:
                return res
            if cpart in tables["classes"]:
                doc_rel, _ = tables["classes"][cpart]
                return (doc_rel, f"{cpart}.{mpart}" if mpart else "")

        if owner_cls:
            res = tables["methods"].get(f"{owner_cls}::{s}")
            if res:
                return res

        res = (
            tables["classes"].get(s)
            or tables["macros"].get(s)
            or tables["toplevel"].get(s)
            or tables["unique_methods"].get(s)
            or tables["extra"].get(s)
            or tables["files"].get(s)
            or tables["anchors"].get(s)
        )
        if res:
            return res

        # Plural class/macro references (e.g. <uvm_components>, <uvm_objects>)
        if s.endswith("s") and len(s) > 4:
            sing = s[:-1]
            if sing in tables["classes"]:
                return tables["classes"][sing]

        return None


def load_overlay_index() -> OverlayIndex:
    """Load all 10 AST databases and build the unified OverlayIndex."""
    reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    versions = reg.get("versions", [])
    idx = OverlayIndex(versions)

    for v in versions:
        vid = v["id"]
        out_root = v.get("outputRoot", ".")
        db_path = (BASE_DIR / "data" / "uvm_source_database.json") if out_root in (".", "") else (BASE_DIR / out_root / "data" / "uvm_source_database.json")
        if db_path.is_file():
            idx.dbs[vid] = json.loads(db_path.read_text(encoding="utf-8"))

    idx.uvm12_nd = prose_bridge.get_uvm12_prose_index()
    # Combine native Accellera NaturalDocs prose chronologically across all 1800.2 releases
    for vcfg in versions:
        if vcfg.get("id") == "1.2":
            continue
        src_dir = BASE_DIR / vcfg["sourceDir"]
        if src_dir.is_dir():
            nd = prose_bridge.get_native_nd_prose_index(src_dir)
            for k in ("classes", "members", "globals"):
                for item_key, item_html in nd.get(k, {}).items():
                    if item_html:
                        idx.native_nd_latest[k][item_key] = item_html

    # Populate unified classes, methods, macros, files
    for vid in idx.version_order:
        db = idx.dbs.get(vid)
        if not db:
            continue
        bit = idx.version_bits[vid]

        for rel_path, finfo in db.get("files", {}).items():
            fmeta = idx.files.setdefault(rel_path, {
                "vm": 0,
                "subsystem": finfo.get("subsystem") or "root",
                "classes": list(finfo.get("classes", [])),
                "macros": list(finfo.get("macros", [])),
                "versions": {},
                "extension": finfo.get("extension", ""),
            })
            fmeta["vm"] |= bit
            fmeta["versions"][vid] = finfo
            # Keep union of classes & macros in order of appearance
            for cname in finfo.get("classes", []):
                if cname not in fmeta["classes"]:
                    fmeta["classes"].append(cname)
            for mname in finfo.get("macros", []):
                if mname not in fmeta["macros"]:
                    fmeta["macros"].append(mname)
            if finfo.get("subsystem"):
                fmeta["subsystem"] = finfo["subsystem"]

        for cname, cinfo in db.get("classes", {}).items():
            cmeta = idx.classes.setdefault(cname, {
                "vm": 0,
                "parentByVer": {},
                "defaultParent": "",
                "ieeeByVer": {},
                "statusByVer": {},
                "srcByVer": {},
                "depMask": 0,
                "latestVer": vid,
                "latestInfo": cinfo,
                "bestDoc": None,
            })
            cmeta["vm"] |= bit
            cmeta["latestVer"] = vid
            cmeta["latestInfo"] = cinfo
            cdoc = cinfo.get("doc")
            if vid != "1.2" and isinstance(cdoc, dict) and (cdoc.get("summary") or cdoc.get("full_text") or "").strip():
                cmeta["bestDoc"] = cdoc
            parent = _normalize_class_name(cinfo.get("parent") or "")
            cmeta["parentByVer"][vid] = parent
            if vid == "1.2" or not cmeta["defaultParent"]:
                cmeta["defaultParent"] = parent
            if cinfo.get("ieee_clause"):
                cmeta["ieeeByVer"][vid] = cinfo["ieee_clause"]
            if cinfo.get("standard_status"):
                cmeta["statusByVer"][vid] = cinfo["standard_status"]
            c_file = cinfo.get("file") or ""
            c_line = cinfo.get("start_line") or 1
            cmeta["srcByVer"][vid] = (c_file, c_line)
            if cinfo.get("is_deprecated"):
                cmeta["depMask"] |= bit

            for mname, minfo in cinfo.get("methods", {}).items():
                if minfo.get("visibility") == "local":
                    continue
                mkey = f"{cname}::{mname}"
                mmeta = idx.methods.setdefault(mkey, {
                    "vm": 0,
                    "class": cname,
                    "name": mname,
                    "sigKeyByVer": {},
                    "sigHtmlByVer": {},
                    "ieeeByVer": {},
                    "statusByVer": {},
                    "srcByVer": {},
                    "latestVer": vid,
                    "latestInfo": minfo,
                    "bestDoc": None,
                })
                mmeta["vm"] |= bit
                mmeta["latestVer"] = vid
                mmeta["latestInfo"] = minfo
                mdoc = minfo.get("doc")
                if vid != "1.2" and isinstance(mdoc, dict) and (mdoc.get("summary") or mdoc.get("full_text") or "").strip():
                    mmeta["bestDoc"] = mdoc
                mmeta["sigKeyByVer"][vid] = _norm_sig_key(minfo)
                mmeta["sigHtmlByVer"][vid] = format_method_prototype_html(mname, minfo)
                if minfo.get("ieee_clause"):
                    mmeta["ieeeByVer"][vid] = minfo["ieee_clause"]
                if minfo.get("standard_status"):
                    mmeta["statusByVer"][vid] = minfo["standard_status"]
                decl = minfo.get("decl") or {}
                impl = minfo.get("impl") if isinstance(minfo.get("impl"), dict) else {}
                mf = (impl.get("file") if impl.get("start_line") else None) or decl.get("file") or c_file
                ml = (impl.get("start_line") if impl.get("start_line") else None) or decl.get("start_line") or 1
                mmeta["srcByVer"][vid] = (mf, ml)

        for mname, minfo in db.get("macros", {}).items():
            mac_meta = idx.macros.setdefault(mname, {
                "vm": 0,
                "name": mname,
                "paramsKeyByVer": {},
                "protoHtmlByVer": {},
                "ieeeByVer": {},
                "statusByVer": {},
                "srcByVer": {},
                "depMask": 0,
                "latestVer": vid,
                "latestInfo": minfo,
                "bestDoc": None,
            })
            mac_meta["vm"] |= bit
            mac_meta["latestVer"] = vid
            mac_meta["latestInfo"] = minfo
            mac_doc = minfo.get("doc")
            if vid != "1.2" and isinstance(mac_doc, dict) and (mac_doc.get("summary") or mac_doc.get("full_text") or "").strip():
                mac_meta["bestDoc"] = mac_doc
            pr = re.sub(r'\s+', ' ', (minfo.get("params_raw") or "")).strip()
            mac_meta["paramsKeyByVer"][vid] = pr
            mac_meta["protoHtmlByVer"][vid] = format_macro_prototype_html(mname, minfo)
            if minfo.get("ieee_clause"):
                mac_meta["ieeeByVer"][vid] = minfo["ieee_clause"]
            if minfo.get("standard_status"):
                mac_meta["statusByVer"][vid] = minfo["standard_status"]
            if minfo.get("is_deprecated"):
                mac_meta["depMask"] |= bit
            mac_f = minfo.get("file") or ""
            mac_l = minfo.get("start_line") or minfo.get("line") or 1
            mac_meta["srcByVer"][vid] = (mac_f, mac_l)

    # Finalize lifecycle tags and compact maps
    for cname, cmeta in idx.classes.items():
        since, removed_in = idx.compute_lifecycle(cmeta["vm"])
        cmeta["since"] = since
        cmeta["removedIn"] = removed_in
        distinct_parents = set(cmeta["parentByVer"].values())
        if len(distinct_parents) <= 1:
            cmeta["compactParentMap"] = None
        else:
            cmeta["compactParentMap"] = cmeta["parentByVer"]

    for mkey, mmeta in idx.methods.items():
        since, removed_in = idx.compute_lifecycle(mmeta["vm"])
        mmeta["since"] = since
        mmeta["removedIn"] = removed_in
        distinct_sigs = set(mmeta["sigKeyByVer"].values())
        if len(distinct_sigs) > 1:
            # Build compact run-length / full per-version signature HTML map for JS swapping
            base_key = mmeta["sigKeyByVer"].get("1.2")
            sig_map = {}
            for vid in idx.version_order:
                if vid in mmeta["sigKeyByVer"]:
                    if base_key is not None and mmeta["sigKeyByVer"][vid] == base_key:
                        sig_map[vid] = "__ORIG__"
                    else:
                        sig_map[vid] = mmeta["sigHtmlByVer"][vid]
            # Only emit map if at least one version differs from baseline
            if any(v != "__ORIG__" for v in sig_map.values()):
                mmeta["compactSigMap"] = sig_map
            else:
                mmeta["compactSigMap"] = None
        else:
            mmeta["compactSigMap"] = None

    for mname, mac_meta in idx.macros.items():
        since, removed_in = idx.compute_lifecycle(mac_meta["vm"])
        mac_meta["since"] = since
        mac_meta["removedIn"] = removed_in
        distinct_params = set(mac_meta["paramsKeyByVer"].values())
        if len(distinct_params) > 1:
            base_pr = mac_meta["paramsKeyByVer"].get("1.2")
            pmap = {}
            for vid in idx.version_order:
                if vid in mac_meta["paramsKeyByVer"]:
                    if base_pr is not None and mac_meta["paramsKeyByVer"][vid] == base_pr:
                        pmap[vid] = "__ORIG__"
                    else:
                        pmap[vid] = mac_meta["protoHtmlByVer"][vid]
            mac_meta["compactSigMap"] = pmap if any(v != "__ORIG__" for v in pmap.values()) else None
        else:
            mac_meta["compactSigMap"] = None

    for rel_path, fmeta in idx.files.items():
        since, removed_in = idx.compute_lifecycle(fmeta["vm"])
        fmeta["since"] = since
        fmeta["removedIn"] = removed_in
        doc_rel = _src_rel_to_doc_rel(rel_path)
        fmeta["doc_rel"] = doc_rel
        idx.doc_to_file_meta[doc_rel] = fmeta
        if fmeta["extension"] in (".sv", ".svh") and (fmeta["vm"] & 1) == 0:
            # Brand-new IEEE 1800.2 source file (not in UVM 1.2)
            # Only emit dedicated doc page when it defines public classes, macros, or top-level symbols
            if fmeta["classes"] or fmeta["macros"] or rel_path.startswith("compat/"):
                idx.new_doc_files.append({
                    "src_rel": rel_path,
                    "doc_rel": doc_rel,
                    "fmeta": fmeta,
                })

    return idx


def _compact_src_map(src_by_ver: Dict[str, Tuple[str, int]], version_order: List[str]) -> Optional[Dict[str, str]]:
    """Build compact per-version src_view path#line map (stored relative to site root as 'src_rel#line')."""
    if not src_by_ver:
        return None
    pairs = set(src_by_ver.values())
    if len(pairs) <= 1 and ("1.2" in src_by_ver or len(src_by_ver) == 1):
        # Even if line is unchanged across 1800.2 versions, non-1.2 versions live under versions/<id>/src_view/
        # which doc_page.js builds automatically from data-src-file + data-src-line when no per-ver override differs!
        # Wait: if line differs between 1.2 and 2020-3.2, we MUST emit src_by_ver!
        return None
    out = {}
    for vid in version_order:
        if vid in src_by_ver:
            f, l = src_by_ver[vid]
            out[vid] = f"{f}.html#L{l}"
    return out


def _compact_ieee_map(ieee_by_ver: Dict[str, str], status_by_ver: Dict[str, str], version_order: List[str]) -> Optional[Dict[str, List[str]]]:
    if not ieee_by_ver and not status_by_ver:
        return None
    out = {}
    for vid in version_order:
        if vid == "1.2":
            continue
        st = status_by_ver.get(vid, "")
        cl = ieee_by_ver.get(vid, "")
        if st or cl:
            out[vid] = [st, cl]
    return out or None


def _compact_deviations_map(sym_key: str, symbol_deviations: Dict[str, Any]) -> Optional[Dict[str, List[Dict[str, Any]]]]:
    """Build `{verId: [{n, m, u, c, s, h}]}` for DEVIATIONS.md entries matching `sym_key`."""
    if not sym_key or not symbol_deviations:
        return None
    clean_key = re.sub(r'#\([^)]*\)', '', sym_key).replace(' ', '').strip()
    by_ver = symbol_deviations.get(clean_key)
    if not by_ver:
        return None
    out: Dict[str, List[Dict[str, Any]]] = {}
    for vid, lst in by_ver.items():
        if lst:
            out[vid] = [
                {
                    "n": d.get("num", 1),
                    "m": d.get("mantis", ""),
                    "u": d.get("url", ""),
                    "c": d.get("clause", ""),
                    "s": d.get("summary", ""),
                    "h": d.get("body_html", ""),
                }
                for d in lst
            ]
    return out or None


def _highlight_sig_maps_in_html(html_text: str, highlight_proto_fn) -> str:
    """Syntax-highlight all prototype HTML strings stored inside `data-uvm-sig-map` JSON attributes."""
    if not html_text or not highlight_proto_fn or "data-uvm-sig-map=" not in html_text:
        return html_text

    def _repl(m):
        raw = html.unescape(m.group(1))
        try:
            d = json.loads(raw)
        except Exception:
            return m.group(0)
        changed = False
        for k, v in d.items():
            if v and v != "__ORIG__":
                d[k] = highlight_proto_fn(v)
                changed = True
        if not changed:
            return m.group(0)
        return f'data-uvm-sig-map="{html.escape(json.dumps(d, separators=(",", ":")), quote=True)}"'

    return re.sub(r'data-uvm-sig-map="([^"]+)"', _repl, html_text)


def render_method_block(
    cname: str,
    mname: str,
    minfo: Dict[str, Any],
    src_file: str,
    src_line: int,
    root_rel: str,
    item_id: str,
    desc_html: str,
    is_internal: bool = False,
    ver_prefix: str = "",
    attrs: Optional[Dict[str, str]] = None,
    sig_map: Optional[Dict[str, str]] = None,
    overridden_from: Optional[str] = None,
    overridden_by: Optional[List[str]] = None,
) -> str:
    """Unified .CMethod block renderer shared by UVM 1.2 AST and IEEE 1800.2 overlay generators."""
    attrs = attrs or {}
    proto_html = format_method_prototype_html(mname, minfo)
    sig_attr = ""
    if sig_map:
        sig_attr = f' data-uvm-sig-map="{html.escape(json.dumps(sig_map, separators=(",", ":")), quote=True)}"'

    badges = []
    if is_internal:
        badges.append('<span class="badge-internal" title="Internal UVM implementation member">Internal</span>')
    if overridden_from:
        badges.append(
            f'<span class="badge-override" title="Overrides base method from {html.escape(overridden_from)}">'
            f'Overrides {html.escape(overridden_from)}</span>'
        )
    if overridden_by:
        badges.append(
            f'<span class="badge-subclass" title="Overridden in {len(overridden_by)} derived class(es)">'
            f'Overridden in {len(overridden_by)} subclasses</span>'
        )
    meta_bar = f'<div class="method-meta-bar">{"".join(badges)}</div>' if badges else '<div class="method-meta-bar"></div>'

    anchor = f"{cname}.{mname}" if cname else mname
    src_href = f"{root_rel}{ver_prefix}src_view/{src_file}.html#L{src_line}"
    attr_str = _build_attr_str(attrs)
    src_map_attr = _build_attr_str({"data-uvm-src-map": attrs.get("data-uvm-src-map", "")})

    return f'''<div class="CMethod" id="{item_id}" data-doc-topic="{item_id}" data-anchor="{html.escape(anchor)}"{attr_str}>
<div class="CTopic">
  <h3 class="CTitle"><a name="{html.escape(anchor)}" id="{html.escape(anchor)}" href="{src_href}" class="src-code-link" data-src-file="{html.escape(src_file)}" data-src-line="{src_line}"{src_map_attr}>{html.escape(mname)}</a></h3>
  {meta_bar}
  <blockquote{sig_attr}>{proto_html}</blockquote>
  <div class="CBody">{desc_html}</div>
</div>
</div>'''


def render_class_summary_box(
    cname: str,
    cls_summary_desc: str,
    hierarchy_widget: str,
    decl_proto: str,
    method_rows: List[Tuple[str, str, str, Optional[Dict[str, str]]]],
) -> str:
    """
    Unified .Summary.ClassSummary table builder shared by UVM 1.2 AST and 1800.2 generators.
    Each item in `method_rows` is `(item_id, mname, summary_desc_html, optional_row_attrs)`.
    """
    sum_id = f"doc-nav-summary-{cname}"
    parts = [
        f'<div class="Summary ClassSummary" id="{sum_id}" data-anchor="{html.escape(cname)}.Summary">'
        f'<div class="STitle">Summary</div>'
        f'<div class="SBorder"><table border="0" cellspacing="0" cellpadding="0" class="STable">'
        f'<tr class="SClass"><td colspan="2" class="SEntry"><a href="#{html.escape(cname)}" data-target-id="{html.escape(cname)}">{html.escape(cname)}</a></td></tr>'
    ]
    if cls_summary_desc:
        parts.append(f'<tr class="SMain"><td colspan="2" class="SWideDescription">{cls_summary_desc}</td></tr>')
    if hierarchy_widget:
        parts.append(
            '<tr class="SHierarchy SIndent1"><td colspan="2" class="SEntry SIndent1">Class Hierarchy</td></tr>'
            f'<tr class="SPrototype SIndent1"><td colspan="2" class="SDescription">{hierarchy_widget}</td></tr>'
        )
    if decl_proto:
        parts.append(
            '<tr class="SPrototype SIndent1"><td colspan="2" class="SEntry SIndent1">Class Declaration</td></tr>'
            f'<tr class="SPrototype SIndent1"><td colspan="2" class="SDescription">{decl_proto}</td></tr>'
        )
    for m_idx, (mid, mname, m_sum_desc, r_attrs) in enumerate(method_rows):
        row_attrs = _build_attr_str(r_attrs or {})
        marked_cls = " SMarked" if (m_idx % 2 == 1) else ""
        parts.append(
            f'<tr class="SMethod SIndent1{marked_cls}"{row_attrs}>'
            f'<td class="SEntry"><a href="#{mid}" data-target-id="{mid}">{html.escape(mname)}</a></td>'
            f'<td class="SDescription">{m_sum_desc}</td>'
            f'</tr>'
        )
    parts.append("</table></div></div>")
    return "\n".join(parts)


def _render_added_method_block(
    cname: str,
    mname: str,
    mmeta: Dict[str, Any],
    overlay_idx: OverlayIndex,
    item_id: str,
    root_rel: str,
    is_internal: bool = False,
) -> str:
    minfo = mmeta["latestInfo"]
    latest_ver = mmeta["latestVer"]
    mf, ml = mmeta["srcByVer"][latest_ver]

    ieee_map = _compact_ieee_map(mmeta["ieeeByVer"], mmeta["statusByVer"], overlay_idx.version_order)
    src_map = _compact_src_map(mmeta["srcByVer"], overlay_idx.version_order)

    attrs: Dict[str, str] = {
        "data-uvm-vm": str(mmeta["vm"]),
        "data-uvm-since": mmeta["since"],
        "data-uvm-removed": mmeta["removedIn"],
    }
    if ieee_map:
        attrs["data-uvm-ieee-map"] = json.dumps(ieee_map, separators=(",", ":"))
    if src_map:
        attrs["data-uvm-src-map"] = json.dumps(src_map, separators=(",", ":"))
    dev_key = f"{cname}::{mname}" if cname else mname
    dev_map = _compact_deviations_map(dev_key, overlay_idx.symbol_deviations)
    if dev_map:
        attrs["data-uvm-dev-map"] = json.dumps(dev_map, separators=(",", ":"))

    desc_html, _ = prose_bridge.resolve_hybrid_description(
        "method" if cname else "function",
        mname,
        cname or None,
        minfo.get("doc") or mmeta.get("bestDoc"),
        overlay_idx.native_nd_latest,
        overlay_idx.uvm12_nd,
        ieee_clause=minfo.get("ieee_clause"),
        std_status=minfo.get("standard_status"),
        xref_resolver=overlay_idx.resolve_doc_xref,
        root_rel=root_rel,
    )
    ver_prefix = "" if latest_ver == "1.2" else f"versions/{latest_ver}/"
    if not desc_html:
        desc_html = f"<p>{_render_undocumented_notice(root_rel, mf, ml, ver_prefix=ver_prefix)}</p>"

    return render_method_block(
        cname=cname,
        mname=mname,
        minfo=minfo,
        src_file=mf,
        src_line=ml,
        root_rel=root_rel,
        item_id=item_id,
        desc_html=desc_html,
        is_internal=is_internal,
        ver_prefix=ver_prefix,
        attrs=attrs,
        sig_map=mmeta.get("compactSigMap"),
    )


def _render_added_macro_block(
    mname: str,
    mac_meta: Dict[str, Any],
    overlay_idx: OverlayIndex,
    item_id: str,
    root_rel: str,
    is_internal: bool = False,
) -> str:
    minfo = mac_meta["latestInfo"]
    latest_ver = mac_meta["latestVer"]
    mf, ml = mac_meta["srcByVer"][latest_ver]
    vm = mac_meta["vm"]
    since = mac_meta["since"]
    removed_in = mac_meta["removedIn"]

    ieee_map = _compact_ieee_map(mac_meta["ieeeByVer"], mac_meta["statusByVer"], overlay_idx.version_order)
    src_map = _compact_src_map(mac_meta["srcByVer"], overlay_idx.version_order)
    sig_map = mac_meta.get("compactSigMap")

    attrs: Dict[str, str] = {
        "data-uvm-vm": str(vm),
        "data-uvm-since": since,
        "data-uvm-removed": removed_in,
    }
    if ieee_map:
        attrs["data-uvm-ieee-map"] = json.dumps(ieee_map, separators=(",", ":"))
    if src_map:
        attrs["data-uvm-src-map"] = json.dumps(src_map, separators=(",", ":"))

    proto_html = format_macro_prototype_html(mname, minfo)
    sig_attr = ""
    if sig_map:
        sig_attr = f' data-uvm-sig-map="{html.escape(json.dumps(sig_map, separators=(",", ":")), quote=True)}"'

    desc_html, _ = prose_bridge.resolve_hybrid_description(
        "macro",
        mname,
        None,
        minfo.get("doc") or mac_meta.get("bestDoc"),
        overlay_idx.native_nd_latest,
        overlay_idx.uvm12_nd,
        ieee_clause=minfo.get("ieee_clause"),
        std_status=minfo.get("standard_status"),
        xref_resolver=overlay_idx.resolve_doc_xref,
        root_rel=root_rel,
    )
    ver_prefix = "" if latest_ver == "1.2" else f"versions/{latest_ver}/"
    if not desc_html:
        desc_html = f"<p>{_render_undocumented_notice(root_rel, mf, ml, ver_prefix=ver_prefix)}</p>"

    src_href = f"{root_rel}{ver_prefix}src_view/{mf}.html#L{ml}"
    attr_str = _build_attr_str(attrs)
    int_badge = '<span class="badge-internal">Internal</span>' if is_internal else ""
    meta_bar = f'<div class="method-meta-bar">{int_badge}</div>'

    return f'''<div class="CMacro" id="{item_id}" data-doc-topic="{item_id}" data-anchor="{html.escape(mname)}"{attr_str}>
<div class="CTopic">
  <h3 class="CTitle"><a name="{html.escape(mname)}" id="{html.escape(mname)}" href="{src_href}" class="src-code-link" data-src-file="{html.escape(mf)}" data-src-line="{ml}"{_build_attr_str({"data-uvm-src-map": attrs.get("data-uvm-src-map", "")})}>{html.escape(mname)}</a></h3>
  {meta_bar}
  <blockquote{sig_attr}>{proto_html}</blockquote>
  <div class="CBody">{desc_html}</div>
</div>
</div>'''


def _render_class_block_unified(
    cname: str,
    src_rel: str,
    root_rel: str,
    seq_counter: List[int],
    a_map: Dict[str, str],
    overlay_idx: OverlayIndex,
    class_to_doc: Dict[str, str],
    global_anchor_maps: Dict[str, Dict[str, str]],
    is_main: bool = False,
    is_internal: bool = False,
    page_vm_override: Optional[int] = None,
) -> str:
    """Render a unified .CClass block + summary + IEEE-stamped methods for added/new classes."""
    cmeta = overlay_idx.classes.get(cname, {})
    cinfo = cmeta.get("latestInfo", {})
    latest_ver = cmeta.get("latestVer", "2020-3.2")
    vm = page_vm_override if page_vm_override is not None else cmeta.get("vm", 1022)
    since = cmeta.get("since", "")
    removed_in = cmeta.get("removedIn", "")
    c_file, c_line = cmeta.get("srcByVer", {}).get(latest_ver, (src_rel, cinfo.get("start_line", 1)))

    seq_counter[0] += 1
    topic_id = "doc-nav-main" if is_main else f"doc-nav-item-v1800-{seq_counter[0]}"
    a_map[cname] = topic_id
    if is_main:
        a_map["MainTopic"] = topic_id

    latest_db = overlay_idx.dbs.get(latest_ver) or overlay_idx.dbs.get("2020-3.2") or {}
    hierarchy_widget = pbc.render_class_hierarchy_card(
        cname, root_rel, class_to_doc, latest_db, global_anchor_maps
    )
    if cmeta.get("compactParentMap") and 'class="class-hierarchy-widget"' in hierarchy_widget:
        pm_json = html.escape(json.dumps(cmeta["compactParentMap"], separators=(",", ":")), quote=True)
        hierarchy_widget = hierarchy_widget.replace(
            'class="class-hierarchy-widget"',
            f'class="class-hierarchy-widget" data-uvm-parent-map="{pm_json}"',
            1,
        )

    ieee_map = _compact_ieee_map(cmeta.get("ieeeByVer", {}), cmeta.get("statusByVer", {}), overlay_idx.version_order)
    src_map = _compact_src_map(cmeta.get("srcByVer", {}), overlay_idx.version_order)
    attrs: Dict[str, str] = {
        "data-uvm-vm": str(cmeta.get("vm", vm)),
        "data-uvm-since": since,
        "data-uvm-removed": removed_in,
    }
    if is_main:
        attrs["data-page-vm"] = str(vm)
    if ieee_map:
        attrs["data-uvm-ieee-map"] = json.dumps(ieee_map, separators=(",", ":"))
    if src_map:
        attrs["data-uvm-src-map"] = json.dumps(src_map, separators=(",", ":"))
    dev_map = _compact_deviations_map(cname, overlay_idx.symbol_deviations)
    if dev_map:
        attrs["data-uvm-dev-map"] = json.dumps(dev_map, separators=(",", ":"))

    badges = []
    if cinfo.get("is_virtual"):
        badges.append('<span class="badge-subclass" title="Abstract / virtual SystemVerilog class (cannot be instantiated directly)">virtual class</span>')
    if is_internal:
        badges.append('<span class="badge-internal" title="Internal UVM implementation class (not part of the public API)">Internal</span>')
    meta_bar = f'<div class="method-meta-bar">{"".join(badges)}</div>'

    desc_html, _ = prose_bridge.resolve_hybrid_description(
        "class",
        cname,
        None,
        cinfo.get("doc") or cmeta.get("bestDoc"),
        overlay_idx.native_nd_latest,
        overlay_idx.uvm12_nd,
        ieee_clause=cinfo.get("ieee_clause"),
        std_status=cinfo.get("standard_status"),
        xref_resolver=overlay_idx.resolve_doc_xref,
        root_rel=root_rel,
    )
    ver_prefix = "" if latest_ver == "1.2" else f"versions/{latest_ver}/"
    if not desc_html:
        desc_html = f"<p>{_render_undocumented_notice(root_rel, c_file, c_line, ver_prefix=ver_prefix)}</p>"

    decl_proto = f"<blockquote>{format_class_prototype_html(cname, cinfo)}</blockquote>"
    title_tag = "h1" if is_main else "h2"
    main_id_attr = ' id="MainTopic"' if is_main else ""
    css_cls = "CSection" if is_main and not cinfo else "CClass"
    src_href = f"{root_rel}{ver_prefix}src_view/{c_file}.html#L{c_line}"
    attr_str = _build_attr_str(attrs)

    parts = [f'''<div class="{css_cls}" id="{topic_id}" data-doc-topic="{topic_id}" data-anchor="{html.escape(cname)}"{attr_str}>
<div class="CTopic"{main_id_attr}>
  <{title_tag} class="CTitle"><a name="{html.escape(cname)}" id="{html.escape(cname)}" href="{src_href}" class="src-code-link" data-src-file="{html.escape(c_file)}" data-src-line="{c_line}"{_build_attr_str({"data-uvm-src-map": attrs.get("data-uvm-src-map", "")})}>{html.escape(cname)}</a></{title_tag}>
  {meta_bar}
  <div class="CBody">{desc_html}</div>''']

    # Collect union of all non-local methods belonging to this class across versions
    cls_methods = []
    prefix = f"{cname}::"
    for mkey, mmeta in overlay_idx.methods.items():
        if mkey.startswith(prefix):
            cls_methods.append((mmeta["name"], mmeta))
    cls_methods.sort(key=lambda pair: (pair[1]["latestInfo"].get("decl") or {}).get("start_line", 1))

    pub_methods = [(mn, mm) for mn, mm in cls_methods if not _is_internal_symbol(mn)]
    int_methods = [(mn, mm) for mn, mm in cls_methods if _is_internal_symbol(mn)]

    cls_summary_desc = prose_bridge.extract_first_sentence_html(desc_html)
    m_ids = {}
    summary_rows = []
    for mname, mmeta in pub_methods:
        seq_counter[0] += 1
        mid = f"doc-nav-item-v1800-{seq_counter[0]}"
        m_ids[mname] = mid
        a_map[f"{cname}.{mname}"] = mid
        minfo = mmeta["latestInfo"]
        m_ret = minfo.get("return_type") or ""
        m_params = minfo.get("parameters_raw") or "()"
        m_desc_html, _ = prose_bridge.resolve_hybrid_description(
            "method",
            mname,
            cname,
            minfo.get("doc") or mmeta.get("bestDoc"),
            overlay_idx.native_nd_latest,
            overlay_idx.uvm12_nd,
            ieee_clause=minfo.get("ieee_clause"),
            std_status=minfo.get("standard_status"),
            xref_resolver=overlay_idx.resolve_doc_xref,
            root_rel=root_rel,
        )
        m_sum_desc = prose_bridge.extract_first_sentence_html(m_desc_html)
        summary_rows.append((
            mid,
            mname,
            m_sum_desc,
            {
                "data-uvm-vm": str(mmeta["vm"]),
                "data-uvm-since": mmeta["since"],
                "data-uvm-removed": mmeta["removedIn"],
            },
        ))
    parts.append(render_class_summary_box(cname, cls_summary_desc, hierarchy_widget, decl_proto, summary_rows))
    parts.append("</div>\n</div>")

    if pub_methods:
        for mname, mmeta in pub_methods:
            parts.append(_render_added_method_block(cname, mname, mmeta, overlay_idx, m_ids[mname], root_rel, is_internal=False))

    if int_methods:
        int_union_vm = 0
        int_parts = []
        for mname, mmeta in int_methods:
            int_union_vm |= mmeta["vm"]
            seq_counter[0] += 1
            mid = f"doc-nav-item-v1800-{seq_counter[0]}"
            a_map[f"{cname}.{mname}"] = mid
            int_parts.append(_render_added_method_block(cname, mname, mmeta, overlay_idx, mid, root_rel, is_internal=True))
        parts.append(_render_internal_collapsible(
            f"Internal Methods: {cname} ({len(int_methods)})",
            "\n".join(int_parts),
            vm=int_union_vm or vm,
        ))

    block_html = "\n".join(parts)
    if is_internal and not is_main:
        return _render_internal_collapsible(f"Internal Class: {cname}", block_html, vm=vm)
    return block_html


def stamp_existing_page_versions(
    body_content: str,
    rel_path: str,
    associated_src: Optional[str],
    root_rel: str,
    local_map: Dict[str, str],
    overlay_idx: OverlayIndex,
    class_to_doc: Dict[str, str],
    global_anchor_maps: Dict[str, Dict[str, str]],
    inject_summary_fn,
    highlight_code_fn=None,
    highlight_proto_fn=None,
    page_title: str = "",
) -> str:
    """
    Stamp UVM 1.2 page DOM nodes with multi-version bitmasks, signature swap maps,
    versioned source maps, and inject IEEE 1800.2 additions on existing files.
    """
    if not overlay_idx:
        return body_content
    overlay_idx.ensure_xref_tables(class_to_doc, doc_anchor_maps=global_anchor_maps)

    def _hl_fragment(frag: str) -> str:
        if not frag:
            return frag
        if highlight_code_fn:
            frag = highlight_code_fn(frag)
        if highlight_proto_fn:
            frag = highlight_proto_fn(frag)
        return frag

    file_meta = overlay_idx.files.get(associated_src) if associated_src else None
    page_vm = file_meta["vm"] if file_meta else overlay_idx.all_mask
    doc_primary_class = None

    # Find highest numerical suffix in existing doc-nav-item-v1800-* to avoid ID collisions
    seq_counter = [5000]
    for m in re.finditer(r'doc-nav-(?:item-v1800|group-v1800|item-ast)-(\d+)', body_content):
        val = int(m.group(1))
        if val >= seq_counter[0]:
            seq_counter[0] = val + 1

    # Track topic IDs -> version attrs so summary rows can inherit exact bitmasks
    topic_meta_by_id: Dict[str, Dict[str, Any]] = {}
    existing_anchors = set()
    for m in re.finditer(r'(?:data-anchor|name)=["\']([^"\']+)["\']', body_content):
        a = m.group(1)
        existing_anchors.add(a)
        existing_anchors.add(_normalize_class_name(a))

    def _resolve_symbol_meta(div_cls: str, anchor: str, fallback_cls: Optional[str]) -> Optional[Dict[str, Any]]:
        if not anchor:
            return None
        clean_a = _normalize_class_name(anchor).lstrip("`")
        if div_cls == "CClass" or clean_a in overlay_idx.classes:
            return ("class", overlay_idx.classes[clean_a]) if clean_a in overlay_idx.classes else None

        if "." in clean_a:
            cpart, mpart = clean_a.split(".", 1)
            cpart = _normalize_class_name(cpart)
            mkey = f"{cpart}::{mpart}"
            if mkey in overlay_idx.methods:
                return ("method", overlay_idx.methods[mkey])
        if fallback_cls:
            mkey = f"{fallback_cls}::{clean_a}"
            if mkey in overlay_idx.methods:
                return ("method", overlay_idx.methods[mkey])

        if clean_a in overlay_idx.macros or div_cls == "CMacro":
            if clean_a in overlay_idx.macros:
                return ("macro", overlay_idx.macros[clean_a])
            # Check backtick or stripped
            for cand in (anchor.lstrip("`"), clean_a):
                if cand in overlay_idx.macros:
                    return ("macro", overlay_idx.macros[cand])
        return None

    # 1. Stamp topic wrappers (<div class="CClass|CMethod|CFunction|CMacro|..." id="..." data-anchor="...">)
    topic_open_re = re.compile(
        r'<div\s+class=["\'](C[A-Za-z0-9_]+)["\']([^>]*)>',
        re.IGNORECASE,
    )
    current_cls_ctx = None
    last_pos = 0
    stamped_chunks = []

    # First pass collects class context & stamps topic openings
    for tm in topic_open_re.finditer(body_content):
        div_cls = tm.group(1)
        attrs_raw = tm.group(2)
        if "data-uvm-vm=" in attrs_raw:
            continue

        id_m = re.search(r'\bid=["\']([^"\']+)["\']', attrs_raw)
        anc_m = re.search(r'\bdata-anchor=["\']([^"\']+)["\']', attrs_raw)
        tid = id_m.group(1) if id_m else ""
        anchor = anc_m.group(1) if anc_m else ""

        if div_cls == "CClass" and anchor:
            clean_c = _normalize_class_name(anchor)
            if clean_c in overlay_idx.classes:
                current_cls_ctx = clean_c
                if doc_primary_class is None:
                    doc_primary_class = clean_c

        resolved = _resolve_symbol_meta(div_cls, anchor, current_cls_ctx)
        extra_attrs: Dict[str, str] = {}
        if tid == "doc-nav-main":
            extra_attrs["data-page-vm"] = str(page_vm)
            if file_meta:
                if file_meta.get("since"):
                    extra_attrs["data-uvm-since"] = file_meta["since"]
                if file_meta.get("removedIn"):
                    extra_attrs["data-uvm-removed"] = file_meta["removedIn"]

        if resolved:
            kind, meta = resolved
            vm = meta["vm"]
            since = meta.get("since", "")
            removed_in = meta.get("removedIn", "")
            extra_attrs["data-uvm-vm"] = str(vm)
            if since:
                extra_attrs["data-uvm-since"] = since
            if removed_in:
                extra_attrs["data-uvm-removed"] = removed_in
            ieee_map = _compact_ieee_map(meta.get("ieeeByVer", {}), meta.get("statusByVer", {}), overlay_idx.version_order)
            if ieee_map:
                extra_attrs["data-uvm-ieee-map"] = json.dumps(ieee_map, separators=(",", ":"))
            src_map = _compact_src_map(meta.get("srcByVer", {}), overlay_idx.version_order)
            if src_map:
                extra_attrs["data-uvm-src-map"] = json.dumps(src_map, separators=(",", ":"))
            dev_key = ""
            if kind == "class":
                dev_key = meta.get("name") or _normalize_class_name(anchor)
            elif kind == "method":
                dev_key = f"{meta.get('class')}::{meta.get('name')}" if meta.get("class") else meta.get("name", "")
            dev_map = _compact_deviations_map(dev_key, overlay_idx.symbol_deviations)
            if dev_map:
                extra_attrs["data-uvm-dev-map"] = json.dumps(dev_map, separators=(",", ":"))
            if tid:
                topic_meta_by_id[tid] = {
                    "kind": kind,
                    "vm": vm,
                    "since": since,
                    "removedIn": removed_in,
                    "sigMap": meta.get("compactSigMap"),
                    "srcMap": src_map,
                }
        elif div_cls in ("CMethod", "CFunction", "CMacro", "CVariable", "CPort", "CType", "CEnum", "CEnumeration", "CConstant"):
            # Fallback to owning class or file vm, and resolve per-version source line if present in source
            fallback_vm = overlay_idx.classes[current_cls_ctx]["vm"] if (current_cls_ctx and current_cls_ctx in overlay_idx.classes) else page_vm
            since_f = ""
            rem_f = ""
            src_map = None
            if anchor:
                # Prefer explicit data-src-file on the topic's src-code-link if available
                look_slice = body_content[tm.end():tm.end() + 500]
                sf_m = re.search(r'data-src-file=["\']([^"\']+)["\']', look_slice)
                target_sf = sf_m.group(1) if sf_m else file_rel
                if target_sf:
                    sbv = overlay_idx.find_symbol_src_by_ver(target_sf, anchor)
                    if sbv and not current_cls_ctx:
                        sym_vm = 0
                        for v_found in sbv:
                            sym_vm |= overlay_idx.version_bits.get(v_found, 0)
                        if sym_vm:
                            fallback_vm = sym_vm
                            since_f, rem_f = overlay_idx.compute_lifecycle(sym_vm)
                    src_map = _compact_src_map(sbv, overlay_idx.version_order)
                    if src_map:
                        extra_attrs["data-uvm-src-map"] = json.dumps(src_map, separators=(",", ":"))
            extra_attrs["data-uvm-vm"] = str(fallback_vm)
            if since_f:
                extra_attrs["data-uvm-since"] = since_f
            if rem_f:
                extra_attrs["data-uvm-removed"] = rem_f
            if tid:
                topic_meta_by_id[tid] = {"kind": "other", "vm": fallback_vm, "since": since_f, "removedIn": rem_f, "srcMap": src_map}

        if extra_attrs:
            stamped_chunks.append(body_content[last_pos:tm.end() - 1])
            stamped_chunks.append(_build_attr_str(extra_attrs) + ">")
            last_pos = tm.end()

    stamped_chunks.append(body_content[last_pos:])
    body_content = "".join(stamped_chunks)

    # 2. Stamp data-uvm-sig-map onto <blockquote> inside topics that have signature changes
    sig_targets = {tid: tmeta for tid, tmeta in topic_meta_by_id.items() if tmeta.get("sigMap")}
    if sig_targets:
        for tid, tmeta in sig_targets.items():
            # Find opening div for tid and the first <blockquote> within the same topic
            pos = body_content.find(f' id="{tid}"')
            if pos == -1:
                continue
            tag_end = body_content.find('>', pos)
            search_from = tag_end + 1 if tag_end != -1 else pos + len(tid) + 30
            next_topic = body_content.find('data-doc-topic=', search_from)
            limit = min(pos + 10000, next_topic) if next_topic != -1 else pos + 10000
            bq_idx = body_content.find("<blockquote>", pos, limit)
            if bq_idx != -1:
                sig_json = html.escape(json.dumps(tmeta["sigMap"], separators=(",", ":")), quote=True)
                body_content = (
                    body_content[:bq_idx]
                    + f'<blockquote data-uvm-sig-map="{sig_json}">'
                    + body_content[bq_idx + len("<blockquote>"):]
                )

    # 3. Stamp matching src-code-link elements inside topics with data-uvm-src-map
    src_targets = {tid: tmeta for tid, tmeta in topic_meta_by_id.items() if tmeta.get("srcMap")}
    if src_targets:
        for tid, tmeta in src_targets.items():
            pos = body_content.find(f' id="{tid}"')
            if pos == -1:
                continue
            tag_end = body_content.find('>', pos)
            search_from = tag_end + 1 if tag_end != -1 else pos + len(tid) + 30
            next_topic = body_content.find('data-doc-topic=', search_from)
            limit = next_topic if next_topic != -1 else min(len(body_content), pos + 3000)
            sub_slice = body_content[pos:limit]
            sm_json = html.escape(json.dumps(tmeta["srcMap"], separators=(",", ":")), quote=True)
            patched_slice = re.sub(
                r'(<a\b[^>]*class=["\'][^"\']*src-code-link[^"\']*["\'])(?![^>]*data-uvm-src-map)',
                rf'\1 data-uvm-src-map="{sm_json}"',
                sub_slice,
                count=2,
            )
            if patched_slice != sub_slice:
                body_content = body_content[:pos] + patched_slice + body_content[limit:]

    # 4. Stamp data-uvm-parent-map onto .class-hierarchy-widget[data-cname="..."]
    def _stamp_hier_widget(wm):
        tag_full = wm.group(0)
        cname = wm.group(1)
        cmeta = overlay_idx.classes.get(cname)
        if cmeta and cmeta.get("compactParentMap") and "data-uvm-parent-map=" not in tag_full:
            pm_json = html.escape(json.dumps(cmeta["compactParentMap"], separators=(",", ":")), quote=True)
            return tag_full[:-1] + f' data-uvm-parent-map="{pm_json}">'
        return tag_full

    body_content = re.sub(
        r'<div\s+class=["\']class-hierarchy-widget["\'][^>]*data-cname=["\']([^"\']+)["\'][^>]*>',
        _stamp_hier_widget,
        body_content,
    )

    # 5. Stamp Summary table rows (<tr class="SMethod ..."><td class=SEntry><a href="#doc-nav-item-...">)
    def _stamp_summary_row(rm):
        row_html = rm.group(0)
        if "data-uvm-vm=" in row_html:
            return row_html
        tm = re.search(r'(?:data-target-id|href)=["\']#?(doc-nav-[^"\']+)["\']', row_html)
        if not tm:
            return row_html
        tid = tm.group(1)
        tmeta = topic_meta_by_id.get(tid)
        if not tmeta:
            return row_html
        attrs = {"data-uvm-vm": str(tmeta["vm"])}
        if tmeta.get("since"):
            attrs["data-uvm-since"] = tmeta["since"]
        if tmeta.get("removedIn"):
            attrs["data-uvm-removed"] = tmeta["removedIn"]
        return row_html.replace("<tr", f"<tr{_build_attr_str(attrs)}", 1)

    body_content = re.sub(
        r'<tr\b[^>]*class=["\'][^"\']*\bS(?:Method|Function|Macro|Variable|Property|Port|Type|Class)\b[^"\']*["\'][^>]*>[\s\S]*?</tr>',
        _stamp_summary_row,
        body_content,
    )

    # 6. Inject IEEE 1800.2 additions on existing UVM 1.2 classes (methods added in 2017/2020)
    class_blocks = list(re.finditer(r'<div\s+class=["\']CClass["\'][^>]*data-anchor=["\']([^"\']+)["\']', body_content))
    documented_classes = []
    for cb_m in class_blocks:
        clean_c = _normalize_class_name(cb_m.group(1))
        if clean_c in overlay_idx.classes:
            documented_classes.append((cb_m.start(), clean_c))

    for idx_pos in range(len(documented_classes) - 1, -1, -1):
        cb_start, cname = documented_classes[idx_pos]
        cb_end = documented_classes[idx_pos + 1][0] if (idx_pos + 1 < len(documented_classes)) else len(body_content)
        slice_html = body_content[cb_start:cb_end]

        prefix = f"{cname}::"
        pub_added = []
        int_added = []
        for mkey, mmeta in overlay_idx.methods.items():
            if not mkey.startswith(prefix):
                continue
            if (mmeta["vm"] & 1) != 0:
                continue  # Already in UVM 1.2 (handled above or by AST injector)
            mname = mmeta["name"]
            if f"{cname}.{mname}" in existing_anchors or mname in existing_anchors:
                continue
            if _is_internal_symbol(mname):
                int_added.append((mname, mmeta))
            else:
                pub_added.append((mname, mmeta))

        if not pub_added and not int_added:
            continue

        pub_added.sort(key=lambda pair: (pair[1]["latestInfo"].get("decl") or {}).get("start_line", 1))
        int_added.sort(key=lambda pair: (pair[1]["latestInfo"].get("decl") or {}).get("start_line", 1))

        sum_rows = []
        detail_blocks = []
        if pub_added:
            union_vm = 0
            for _, mm in pub_added:
                union_vm |= mm["vm"]
            seq_counter[0] += 1
            grp_id = f"doc-nav-group-v1800-{seq_counter[0]}"
            grp_anchor = f"{cname}.IEEE_1800_2_Additions"
            local_map[grp_anchor] = grp_id
            sum_rows.append(
                f'<tr class="SGroup SIndent1" data-uvm-vm="{union_vm}">'
                f'<td class="SEntry"><a href="#{grp_id}" data-target-id="{grp_id}">IEEE 1800.2 Additions</a></td>'
                f'<td class="SDescription"></td></tr>'
            )
            detail_blocks.append(
                f'<div class="CGroup" id="{grp_id}" data-doc-topic="{grp_id}" data-anchor="{html.escape(grp_anchor)}" data-uvm-vm="{union_vm}">'
                f'<div class="CTopic"><h3 class="CTitle"><a name="{html.escape(grp_anchor)}" id="{html.escape(grp_anchor)}">IEEE 1800.2 Additions</a></h3></div></div>'
            )
            for mname, mmeta in pub_added:
                seq_counter[0] += 1
                mid = f"doc-nav-item-v1800-{seq_counter[0]}"
                local_map[f"{cname}.{mname}"] = mid
                existing_anchors.add(f"{cname}.{mname}")
                minfo = mmeta["latestInfo"]
                m_ret = minfo.get("return_type") or ""
                m_params = minfo.get("parameters_raw") or "()"
                m_desc_html, _ = prose_bridge.resolve_hybrid_description(
                    "method",
                    mname,
                    cname,
                    minfo.get("doc") or mmeta.get("bestDoc"),
                    overlay_idx.native_nd_latest,
                    overlay_idx.uvm12_nd,
                    ieee_clause=minfo.get("ieee_clause"),
                    std_status=minfo.get("standard_status"),
                    xref_resolver=overlay_idx.resolve_doc_xref,
                    root_rel=root_rel,
                )
                m_sum_desc = prose_bridge.extract_first_sentence_html(m_desc_html)
                row_attrs = _build_attr_str({
                    "data-uvm-vm": str(mmeta["vm"]),
                    "data-uvm-since": mmeta["since"],
                    "data-uvm-removed": mmeta["removedIn"],
                })
                sum_rows.append(
                    f'<tr class="SMethod SIndent2"{row_attrs}>'
                    f'<td class="SEntry"><a href="#{mid}" data-target-id="{mid}">{html.escape(mname)}</a></td>'
                    f'<td class="SDescription">{m_sum_desc}</td>'
                    f'</tr>'
                )
                detail_blocks.append(_render_added_method_block(cname, mname, mmeta, overlay_idx, mid, root_rel, is_internal=False))

        if sum_rows:
            slice_html = inject_summary_fn(slice_html, sum_rows, cname, seq_counter)

        int_block_html = ""
        if int_added:
            int_vm = 0
            int_parts = []
            for mname, mmeta in int_added:
                int_vm |= mmeta["vm"]
                seq_counter[0] += 1
                mid = f"doc-nav-item-v1800-{seq_counter[0]}"
                local_map[f"{cname}.{mname}"] = mid
                existing_anchors.add(f"{cname}.{mname}")
                int_parts.append(_render_added_method_block(cname, mname, mmeta, overlay_idx, mid, root_rel, is_internal=True))
            int_block_html = _render_internal_collapsible(
                f"IEEE 1800.2 Internal Additions: {cname} ({len(int_added)})",
                "\n".join(int_parts),
                vm=int_vm,
            )

        appended = _hl_fragment("\n".join(detail_blocks) + ("\n" + int_block_html if int_block_html else ""))
        if appended.strip():
            end_marker = "</div><!--Content-->"
            if idx_pos == len(documented_classes) - 1 and end_marker in slice_html:
                slice_html = slice_html.replace(end_marker, "\n" + appended + "\n" + end_marker, 1)
            else:
                slice_html = slice_html + "\n" + appended

        body_content = body_content[:cb_start] + slice_html + body_content[cb_end:]

    # 7. Inject classes & macros added in IEEE 1800.2 onto this existing UVM 1.2 file
    if file_meta:
        extra_tail = []
        for cname in file_meta.get("classes", []):
            cmeta = overlay_idx.classes.get(cname)
            if not cmeta or (cmeta["vm"] & 1) != 0:
                continue
            if cname in existing_anchors or re.match(r'^uvm_.*_(port|export|imp)$', cname):
                continue
            existing_anchors.add(cname)
            is_int = _is_internal_symbol(cname)
            extra_tail.append(
                _render_class_block_unified(
                    cname,
                    associated_src or "",
                    root_rel,
                    seq_counter,
                    local_map,
                    overlay_idx,
                    class_to_doc,
                    global_anchor_maps,
                    is_main=False,
                    is_internal=is_int,
                )
            )

        pub_macs = []
        int_macs = []
        for mname in file_meta.get("macros", []):
            mac_meta = overlay_idx.macros.get(mname)
            if not mac_meta or (mac_meta["vm"] & 1) != 0:
                continue
            if mname in existing_anchors or f"`{mname}" in existing_anchors:
                continue
            existing_anchors.add(mname)
            seq_counter[0] += 1
            mid = f"doc-nav-item-v1800-{seq_counter[0]}"
            local_map[mname] = mid
            is_int = _is_internal_symbol(mname)
            blk = _render_added_macro_block(mname, mac_meta, overlay_idx, mid, root_rel, is_internal=is_int)
            if is_int:
                int_macs.append((blk, mac_meta["vm"]))
            else:
                pub_macs.append((blk, mac_meta["vm"]))

        if pub_macs:
            mac_vm = 0
            for _, v in pub_macs:
                mac_vm |= v
            seq_counter[0] += 1
            grp_id = f"doc-nav-group-v1800-{seq_counter[0]}"
            extra_tail.append(
                f'<div class="CGroup" id="{grp_id}" data-doc-topic="{grp_id}" data-anchor="IEEE_1800_2_Added_Macros" data-uvm-vm="{mac_vm}">'
                f'<div class="CTopic"><h3 class="CTitle"><a name="IEEE_1800_2_Added_Macros" id="IEEE_1800_2_Added_Macros">IEEE 1800.2 Added Macros</a></h3></div></div>'
            )
            extra_tail.extend(b for b, _ in pub_macs)

        if int_macs:
            int_vm = 0
            for _, v in int_macs:
                int_vm |= v
            extra_tail.append(_render_internal_collapsible(
                f"IEEE 1800.2 Internal Macros ({len(int_macs)})",
                "\n".join(b for b, _ in int_macs),
                vm=int_vm,
            ))

        # 7b. Inject package-level (non-class) functions/tasks added in IEEE 1800.2 (e.g. uvm_init, get_core_state)
        if associated_src:
            tl_funcs = overlay_idx.collect_toplevel_funcs_for_file(associated_src)
            pub_tl = []
            int_tl = []
            for fname, fmeta in tl_funcs.items():
                if (fmeta["vm"] & 1) != 0:
                    continue
                if fname in existing_anchors:
                    continue
                existing_anchors.add(fname)
                seq_counter[0] += 1
                mid = f"doc-nav-item-v1800-{seq_counter[0]}"
                local_map[fname] = mid
                is_int = _is_internal_symbol(fname)
                blk = _render_added_method_block("", fname, fmeta, overlay_idx, mid, root_rel, is_internal=is_int)
                if is_int:
                    int_tl.append((blk, fmeta["vm"]))
                else:
                    pub_tl.append((blk, fmeta["vm"]))
            if pub_tl:
                tl_vm = 0
                for _, v in pub_tl:
                    tl_vm |= v
                seq_counter[0] += 1
                grp_id = f"doc-nav-group-v1800-{seq_counter[0]}"
                extra_tail.append(
                    f'<div class="CGroup" id="{grp_id}" data-doc-topic="{grp_id}" data-anchor="IEEE_1800_2_Added_Functions" data-uvm-vm="{tl_vm}">'
                    f'<div class="CTopic"><h3 class="CTitle"><a name="IEEE_1800_2_Added_Functions" id="IEEE_1800_2_Added_Functions">IEEE 1800.2 Added Functions</a></h3></div></div>'
                )
                extra_tail.extend(b for b, _ in pub_tl)
            if int_tl:
                int_vm = 0
                for _, v in int_tl:
                    int_vm |= v
                extra_tail.append(_render_internal_collapsible(
                    f"IEEE 1800.2 Internal Functions ({len(int_tl)})",
                    "\n".join(b for b, _ in int_tl),
                    vm=int_vm,
                ))

        if extra_tail:
            tail_html = _hl_fragment("\n".join(extra_tail))
            if "</div><!--Content-->" in body_content:
                body_content = body_content.replace("</div><!--Content-->", "\n" + tail_html + "\n</div><!--Content-->", 1)
            else:
                body_content = body_content + "\n" + tail_html

    body_content = ensure_multi_class_contents_summary(body_content, page_title=page_title)
    body_content = _highlight_sig_maps_in_html(body_content, highlight_proto_fn)
    return body_content


def _norm_contents_key(s: str) -> str:
    return re.sub(r'\s+', '', html.unescape(s or '')).strip().lower()


def ensure_multi_class_contents_summary(body_html: str, page_title: str = "") -> str:
    """
    Ensure every page with >= 2 classes has an up-to-date .Summary.ContentsSummary
    listing all classes on the page with their version masks and first-sentence descriptions.
    """
    if not body_html:
        return body_html

    cclass_matches = list(re.finditer(r'<div\s+class=["\']CClass["\']([^>]*)>', body_html))
    if not cclass_matches:
        return body_html

    classes_info: List[Dict[str, str]] = []
    for idx_m, m in enumerate(cclass_matches):
        attrs = m.group(1) or ""
        id_m = re.search(r'\bid=["\']([^"\']+)["\']', attrs)
        anc_m = re.search(r'\bdata-anchor=["\']([^"\']+)["\']', attrs)
        vm_m = re.search(r'\bdata-uvm-vm=["\'](\d+)["\']', attrs)
        since_m = re.search(r'\bdata-uvm-since=["\']([^"\']+)["\']', attrs)
        rem_m = re.search(r'\bdata-uvm-removed=["\']([^"\']+)["\']', attrs)

        cid = id_m.group(1) if id_m else ""
        cname = anc_m.group(1) if anc_m else cid
        if not cname:
            continue

        next_start = cclass_matches[idx_m + 1].start() if (idx_m + 1 < len(cclass_matches)) else len(body_html)
        slice_cls = body_html[m.end():min(next_start, m.end() + 4000)]
        sum_pos = slice_cls.find('<div class="Summary')
        if sum_pos != -1:
            slice_cls = slice_cls[:sum_pos]
        cb_m = re.search(r'<div\s+class=["\']?CBody["\']?[^>]*>([\s\S]*?)</div>', slice_cls)
        first_sent = ""
        if cb_m:
            first_sent = prose_bridge.extract_first_sentence_html(cb_m.group(1))

        classes_info.append({
            "id": cid or cname,
            "name": cname,
            "vm": vm_m.group(1) if vm_m else "",
            "since": since_m.group(1) if since_m else "",
            "removed": rem_m.group(1) if rem_m else "",
            "desc": first_sent,
        })

    has_contents = 'ContentsSummary' in body_html
    if not has_contents and len(classes_info) < 2:
        return body_html

    info_by_key: Dict[str, Dict[str, str]] = {}
    for ci in classes_info:
        info_by_key[ci["id"]] = ci
        info_by_key[ci["name"]] = ci

    main_anchor = "doc-nav-main"
    main_desc = ""
    main_wrap_m = re.search(r'<div\s+class=["\'][^"\']+["\']\s+id=["\']doc-nav-main["\']([^>]*)>', body_html)
    if main_wrap_m:
        anc_m = re.search(r'\bdata-anchor=["\']([^"\']+)["\']', main_wrap_m.group(1) or "")
        if anc_m:
            main_anchor = anc_m.group(1)
        slice_main = body_html[main_wrap_m.end():main_wrap_m.end() + 6000]
        sum_pos = slice_main.find('<div class="Summary')
        if sum_pos != -1:
            slice_main = slice_main[:sum_pos]
        cb_main = re.search(r'<div\s+class=["\']?CBody["\']?[^>]*>([\s\S]*?)</div>', slice_main)
        if cb_main:
            main_desc = prose_bridge.extract_first_sentence_html(cb_main.group(1))

    if has_contents:
        cs_m = re.search(r'(<div\s+class=["\']Summary ContentsSummary["\'][^>]*>[\s\S]*?<table[^>]*class=["\']?STable["\']?[^>]*>)([\s\S]*?)(</table>\s*</div>\s*</div>)', body_html)
        if not cs_m:
            return body_html
        head, rows_html, tail = cs_m.group(1), cs_m.group(2), cs_m.group(3)
        existing_targets = set(re.findall(r'(?:data-target-id|href)=["\']#?([^"\']+)["\']', rows_html))
        existing_labels = {
            _norm_contents_key(lbl)
            for lbl in re.findall(r'<td[^>]*class=["\']?SEntry["\']?[^>]*><a[^>]*>([^<]+)</a>', rows_html)
        }

        def _stamp_existing_tr(trm):
            tr_txt = trm.group(0)
            if 'data-uvm-vm=' in tr_txt:
                return tr_txt
            tm = re.search(r'(?:data-target-id|href)=["\']#?([^"\']+)["\']', tr_txt)
            if not tm:
                return tr_txt
            ci = info_by_key.get(tm.group(1))
            if not ci or not ci["vm"]:
                return tr_txt
            extra = _build_attr_str({
                "data-uvm-vm": ci["vm"],
                "data-uvm-since": ci["since"],
                "data-uvm-removed": ci["removed"],
            })
            return tr_txt.replace("<tr ", f"<tr{extra} ", 1)

        rows_html = re.sub(r'<tr\b[^>]*>[\s\S]*?</tr>', _stamp_existing_tr, rows_html)

        added_rows = []
        row_count = len(re.findall(r'<tr\b', rows_html))
        for ci in classes_info:
            if ci["id"] in existing_targets or ci["name"] in existing_targets:
                continue
            row_attrs = _build_attr_str({
                "data-uvm-vm": ci["vm"],
                "data-uvm-since": ci["since"],
                "data-uvm-removed": ci["removed"],
            })
            marked = " SMarked" if (row_count % 2 == 1) else ""
            row_count += 1
            added_rows.append(
                f'<tr class="SSMethod{marked}"{row_attrs}>'
                f'<td class="SEntry"><a href="#{html.escape(ci["id"])}" data-target-id="{html.escape(ci["id"])}">{html.escape(ci["name"])}</a></td>'
                f'<td class="SDescription">{ci["desc"]}</td></tr>'
            )
        if added_rows:
            rows_html = rows_html + "\n" + "\n".join(added_rows)
        if page_title and _norm_contents_key(page_title) not in existing_labels:
            smain_row = (
                f'<tr class="SMain">'
                f'<td class="SEntry"><a href="#{html.escape(main_anchor)}" data-target-id="{html.escape(main_anchor)}">{html.escape(page_title)}</a></td>'
                f'<td class="SDescription">{main_desc}</td></tr>'
            )
            rows_html = "\n" + smain_row + "\n" + rows_html.lstrip("\n")
        return body_html[:cs_m.start()] + head + rows_html + tail + body_html[cs_m.end():]

    rows = []
    need_smain = bool(
        page_title and _norm_contents_key(page_title) not in {_norm_contents_key(ci["name"]) for ci in classes_info}
    )
    if need_smain:
        rows.append(
            f'<tr class="SMain">'
            f'<td class="SEntry"><a href="#{html.escape(main_anchor)}" data-target-id="{html.escape(main_anchor)}">{html.escape(page_title)}</a></td>'
            f'<td class="SDescription">{main_desc}</td></tr>'
        )
    for r_idx, ci in enumerate(classes_info):
        row_attrs = _build_attr_str({
            "data-uvm-vm": ci["vm"],
            "data-uvm-since": ci["since"],
            "data-uvm-removed": ci["removed"],
        })
        eff_idx = r_idx + (1 if need_smain else 0)
        marked = " SMarked" if (eff_idx % 2 == 1) else ""
        rows.append(
            f'<tr class="SSMethod{marked}"{row_attrs}>'
            f'<td class="SEntry"><a href="#{html.escape(ci["id"])}" data-target-id="{html.escape(ci["id"])}">{html.escape(ci["name"])}</a></td>'
            f'<td class="SDescription">{ci["desc"]}</td></tr>'
        )
    contents_box = (
        '<div class="Summary ContentsSummary" id="doc-nav-contents" data-anchor="Contents" data-uvm-min-classes="2">'
        '<div class="STitle">Contents</div>'
        '<div class="SBorder"><table border="0" cellspacing="0" cellpadding="0" class="STable">'
        + "\n".join(rows)
        + '</table></div></div>'
    )
    # Place ContentsSummary right after the main topic's title & description (.CBody)
    main_pos = body_html.find('id="MainTopic"')
    if main_pos == -1:
        main_pos = body_html.find("id='MainTopic'")
    search_start = main_pos if main_pos != -1 else cclass_matches[0].start()
    cbody_m = re.search(r'<div\s+class=["\']?CBody["\']?[^>]*>[\s\S]*?</div>', body_html[search_start:search_start + 6000])
    if cbody_m:
        insert_pos = search_start + cbody_m.end()
        return body_html[:insert_pos] + "\n" + contents_box + body_html[insert_pos:]

    first_cclass_pos = cclass_matches[0].start()
    return body_html[:first_cclass_pos] + contents_box + "\n" + body_html[first_cclass_pos:]


def generate_new_1800_2_doc_pages(
    output_docs_view: Path,
    overlay_idx: OverlayIndex,
    global_doc_anchor_maps: Dict[str, Dict[str, str]],
    doc_headings_map: Dict[str, List[Dict[str, str]]],
    class_to_doc_map: Dict[str, str],
    doc_to_src_map: Dict[str, str],
    src_to_doc_map: Dict[str, str],
    get_rel_root_fn,
    breadcrumbs_fn,
    banner_fn,
    extract_headings_fn,
    highlight_code_fn,
    highlight_proto_fn,
) -> int:
    """
    Generate documentation pages directly into unified `docs_view/` for all brand-new
    IEEE 1800.2 `.svh` files (~33 files not present in UVM 1.2).
    """
    overlay_idx.ensure_xref_tables(class_to_doc_map, src_to_doc=src_to_doc_map, doc_anchor_maps=global_doc_anchor_maps)
    count = 0
    for item in overlay_idx.new_doc_files:
        src_rel = item["src_rel"]
        doc_rel = item["doc_rel"]
        fmeta = item["fmeta"]
        file_vm = fmeta["vm"]
        since = fmeta["since"]
        removed_in = fmeta["removedIn"]
        classes_in_file = [c for c in fmeta.get("classes", []) if c in overlay_idx.classes]
        macros_in_file = [m for m in fmeta.get("macros", []) if m in overlay_idx.macros]

        pub_cls = [c for c in classes_in_file if not _is_internal_symbol(c)]
        int_cls = [c for c in classes_in_file if _is_internal_symbol(c)]
        ordered_cls = pub_cls + int_cls
        primary_title = ordered_cls[0] if ordered_cls else Path(src_rel).stem
        out_file = output_docs_view / doc_rel
        out_file.parent.mkdir(parents=True, exist_ok=True)
        depth = len(doc_rel.split("/"))
        root_rel = get_rel_root_fn(depth)

        doc_to_src_map[doc_rel] = src_rel
        src_to_doc_map[src_rel] = doc_rel
        for c in classes_in_file:
            class_to_doc_map[c] = doc_rel

        # Determine latest version & starting line + full version source map
        file_src_by_ver: Dict[str, Tuple[str, int]] = {}
        latest_ver = "2020-3.2"
        first_line = 1
        if ordered_cls:
            c0 = overlay_idx.classes[ordered_cls[0]]
            file_src_by_ver = c0["srcByVer"]
            latest_ver = c0["latestVer"]
            _, first_line = file_src_by_ver.get(latest_ver, (src_rel, 1))
        elif macros_in_file:
            m0 = overlay_idx.macros[macros_in_file[0]]
            file_src_by_ver = m0["srcByVer"]
            latest_ver = m0["latestVer"]
            _, first_line = file_src_by_ver.get(latest_ver, (src_rel, 1))
        else:
            for vid in overlay_idx.version_order:
                if vid in fmeta["versions"]:
                    file_src_by_ver[vid] = (src_rel, 1)
                    latest_ver = vid

        seq_counter = [100]
        a_map: Dict[str, str] = {}
        body_parts = ['<div id="Content">']

        if ordered_cls:
            for idx_c, cname in enumerate(ordered_cls):
                body_parts.append(
                    _render_class_block_unified(
                        cname,
                        src_rel,
                        root_rel,
                        seq_counter,
                        a_map,
                        overlay_idx,
                        class_to_doc_map,
                        global_doc_anchor_maps,
                        is_main=(idx_c == 0),
                        is_internal=(cname in int_cls),
                        page_vm_override=file_vm,
                    )
                )
        elif macros_in_file:
            ver_prefix = "" if latest_ver == "1.2" else f"versions/{latest_ver}/"
            src_href = f"{root_rel}{ver_prefix}src_view/{src_rel}.html#L{first_line}"
            src_map = _compact_src_map(file_src_by_ver, overlay_idx.version_order)
            main_attrs = _build_attr_str({
                "data-uvm-vm": str(file_vm),
                "data-page-vm": str(file_vm),
                "data-uvm-since": since,
                "data-uvm-removed": removed_in,
                "data-uvm-src-map": json.dumps(src_map, separators=(",", ":")) if src_map else "",
            })
            body_parts.append(
                f'<div class="CSection" id="doc-nav-main" data-doc-topic="doc-nav-main" data-anchor="{html.escape(primary_title)}"{main_attrs}>'
                f'<div class="CTopic" id="MainTopic">'
                f'<h1 class="CTitle"><a name="{html.escape(primary_title)}" id="{html.escape(primary_title)}" href="{src_href}" class="src-code-link" data-src-file="{html.escape(src_rel)}" data-src-line="{first_line}">{html.escape(primary_title)}</a></h1>'
                f'<div class="method-meta-bar"></div>'
                f'<div class="CBody"><p>IEEE 1800.2 macros &amp; defines declared in <code>{html.escape(src_rel)}</code>.</p></div>'
                f'</div></div>'
            )
            a_map[primary_title] = "doc-nav-main"
            a_map["MainTopic"] = "doc-nav-main"
            pub_macs = []
            int_macs = []
            for mname in macros_in_file:
                mac_meta = overlay_idx.macros[mname]
                seq_counter[0] += 1
                mid = f"doc-nav-item-v1800-{seq_counter[0]}"
                a_map[mname] = mid
                is_int = _is_internal_symbol(mname)
                blk = _render_added_macro_block(mname, mac_meta, overlay_idx, mid, root_rel, is_internal=is_int)
                if is_int:
                    int_macs.append((blk, mac_meta["vm"]))
                else:
                    pub_macs.append(blk)
            body_parts.extend(pub_macs)
            if int_macs:
                int_vm = 0
                for _, v in int_macs:
                    int_vm |= v
                body_parts.append(_render_internal_collapsible(
                    f"Internal Macros ({len(int_macs)})",
                    "\n".join(b for b, _ in int_macs),
                    vm=int_vm or file_vm,
                ))
        else:
            ver_prefix = "" if latest_ver == "1.2" else f"versions/{latest_ver}/"
            src_href = f"{root_rel}{ver_prefix}src_view/{src_rel}.html#L1"
            main_attrs = _build_attr_str({
                "data-uvm-vm": str(file_vm),
                "data-page-vm": str(file_vm),
                "data-uvm-since": since,
                "data-uvm-removed": removed_in,
            })
            body_parts.append(
                f'<div class="CSection" id="doc-nav-main" data-doc-topic="doc-nav-main" data-anchor="{html.escape(primary_title)}"{main_attrs}>'
                f'<div class="CTopic" id="MainTopic">'
                f'<h1 class="CTitle"><a name="{html.escape(primary_title)}" id="{html.escape(primary_title)}" href="{src_href}" class="src-code-link" data-src-file="{html.escape(src_rel)}" data-src-line="1">{html.escape(primary_title)}</a></h1>'
                f'<div class="method-meta-bar"></div>'
                f'<div class="CBody"><p>IEEE 1800.2 reference module <code>{html.escape(src_rel)}</code>.</p></div>'
                f'</div></div>'
            )
            a_map[primary_title] = "doc-nav-main"
            a_map["MainTopic"] = "doc-nav-main"

        body_parts.append("</div>")
        body_html = "\n".join(body_parts)
        body_html = highlight_code_fn(body_html)
        body_html = highlight_proto_fn(body_html)
        body_html = _highlight_sig_maps_in_html(body_html, highlight_proto_fn)
        body_html = ensure_multi_class_contents_summary(body_html, page_title=primary_title)

        global_doc_anchor_maps[doc_rel] = a_map
        doc_key = f"docs_view/{doc_rel}"
        doc_headings_map[doc_key] = extract_headings_fn(body_html, doc_rel)

        src_map = _compact_src_map(file_src_by_ver, overlay_idx.version_order)
        banner_html = banner_fn(src_rel, first_line, root_rel, src_map=src_map, default_ver=latest_ver)
        breadcrumbs_html = breadcrumbs_fn(doc_rel, primary_title, root_rel)

        full_html = pbc.render_html_shell(
            title=f"{primary_title} | UVM Documentation",
            body_content=body_html,
            root_rel=root_rel,
            breadcrumbs_html=breadcrumbs_html,
            banner_html=banner_html,
            extra_scripts=[f"{root_rel}js/doc_page.js"],
            include_toc=True,
        )
        out_file.write_text(full_html, encoding="utf-8", newline="\n")
        count += 1

    print(f"Generated {count} IEEE 1800.2 documentation pages directly in {output_docs_view}.")
    return count
