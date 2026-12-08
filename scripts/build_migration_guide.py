#!/usr/bin/env python3
"""
Generate migration_guide.html — Comprehensive UVM 1.2 -> IEEE 1800.2-2017 / 2020 Migration Guide.
Combines curated architectural before/after patterns, an interactive persisted checklist,
migration roadmap, live searchable/filterable AST diff inventories (classes, inheritance,
methods, signatures, macros), and direct links into the unified versioned portal.
"""

import html
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "scripts"))

import page_builder_common as pbc
import syntax_highlighter as sh
import uvm_release_docs

DIFFS_JSON = BASE_DIR / "data" / "version_diffs.json"
VERSIONS_JSON = BASE_DIR / "config" / "uvm_versions.json"
OUT_HTML = BASE_DIR / "migration_guide.html"


def _code_block(sv_code: str, lang: str = "SystemVerilog") -> str:
    return pbc.render_code_block(sv_code.strip("\n"), lang=lang)


def _load_diffs() -> Dict[str, Any]:
    if not DIFFS_JSON.is_file():
        return {}
    with open(DIFFS_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def _load_version_order() -> List[str]:
    if not VERSIONS_JSON.is_file():
        return ["uvm-1.2", "2017-0.9", "2017-1.0", "2017-1.1", "2020-1.0", "2020-1.1", "2020-2.0", "2020-3.0", "2020-3.1", "2020-3.2"]
    with open(VERSIONS_JSON, "r", encoding="utf-8") as f:
        reg = json.load(f)
    return [v["id"] for v in reg.get("versions", [])]


def _is_internal_name(name: str) -> bool:
    if not name:
        return False
    parts = name.split("::")
    return any(p.startswith("m_uvm_") or p.startswith("_") or p.startswith("uvm_int_") for p in parts)


def _doc_rel_from_file(f: str, anchor: str = "") -> str:
    if not f:
        return ""
    doc = f.replace(".svh", "-svh.html").replace(".sv", "-sv.html")
    return f"{doc}#{anchor}" if anchor else doc


def _find_lifecycle(key: str, bucket: str, snaps: Dict[str, Any], ver_order: List[str]) -> Tuple[str, str]:
    since = ""
    removed_in = ""
    seen = False
    for vid in ver_order:
        present = key in snaps.get(vid, {}).get(bucket, {})
        if present:
            if not since and vid != "uvm-1.2":
                since = vid
            seen = True
        elif seen and not removed_in:
            removed_in = vid
    return since, removed_in


def _format_status_badge(status: str, clause: str) -> str:
    st = (status or "").lower()
    if st == "removed":
        return f'<span class="mig-badge-removed" title="Removed in this UVM version">{html.escape(clause or "Removed")}</span>'
    if st == "accellera":
        return '<span class="badge-accellera" title="Accellera extension: reference-implementation helper or debug utility (not part of the normative IEEE 1800.2 LRM)">@uvm-accellera</span>'
    if st == "contrib":
        return '<span class="badge-contrib" title="Contributed extension proposed for a future IEEE 1800.2 revision (not yet normative)">@uvm-contrib</span>'
    if st == "compat":
        return '<span class="badge-compat" title="Backward-compatibility adapter for migrating from earlier UVM versions">@uvm-compat</span>'
    label = clause or "IEEE 1800.2"
    return f'<span class="badge-ieee" title="Normative API defined in {html.escape(label)}">{html.escape(label)}</span>'


def _render_compat_and_deviations_sections() -> str:
    """Render the `uvm_compat_pkg` guide (compat/README.md) and IEEE Deviations summary."""
    rdocs = uvm_release_docs.load_all_release_docs()
    compat = rdocs.get("compat") or {}
    versions = rdocs.get("versions") or []
    latest_devs = []
    for v in versions:
        if v["version"] == "2020-3.2" and v.get("deviations"):
            latest_devs = v["deviations"]
            break

    compat_html = ""
    if compat:
        compat_html = f'''
  <div class="CGroup" id="doc-nav-compat-pkg" data-doc-topic="doc-nav-compat-pkg" data-anchor="Compat_Package">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Compat_Package" id="Compat_Package">5a. Using the <code>uvm_compat_pkg</code> Compatibility Layer</a></h2>
      <div class="CBody">
        {compat.get("purpose_html", "")}
        <h3>Compiling with <code>uvm_compat_pkg</code></h3>
        {compat.get("compiling_html", "")}
        <h3>Packer Compatibility (<code>uvm_compat_packer</code>)</h3>
        {compat.get("packer_html", "")}
        <h3>Sequence Base Compatibility (<code>uvm_compat_proxy_sequence</code>)</h3>
        {compat.get("sequence_base_html", "")}
      </div>
    </div>
  </div>'''

    dev_cards = []
    for d in latest_devs:
        cl = f'<span class="badge-ieee">IEEE §{html.escape(d["clause"])}</span> ' if d.get("clause") else ""
        mt = f'<a class="rn-mantis-link" href="{html.escape(d["mantis_url"], quote=True)}" target="_blank" rel="noopener noreferrer">Mantis #{html.escape(d["mantis_id"])}</a>' if d.get("mantis_id") else ""
        rn_anc = f'ver-2020-3-2-dev-{d["num"]}'
        rn_lnk = f'<a class="uvm-badge-rn-link" href="#/v/2020-3.2/release-notes#{rn_anc}" data-rn-anchor="{rn_anc}">Release Notes &rarr;</a>'
        dev_cards.append(f'<div class="rn-dev-card"><div class="rn-dev-head"><span class="badge-deviation">Deviation #{d["num"]}</span>{cl}{mt}{rn_lnk}</div><div class="rn-dev-body">{d["body_html"]}</div></div>')

    devs_html = ""
    if dev_cards:
        devs_html = f'''
  <div class="CGroup" id="doc-nav-deviations" data-doc-topic="doc-nav-deviations" data-anchor="IEEE_Deviations">
    <div class="CTopic">
      <h2 class="CTitle"><a name="IEEE_Deviations" id="IEEE_Deviations">5b. Known IEEE 1800.2-2020 Deviations (UVM 2020-3.2)</a></h2>
      <div class="CBody">
        <p>
          Official deviations documented in <code>DEVIATIONS.md</code> for UVM 2020-3.2.
          <a href="release_notes.html" data-doc-href="release_notes.html">View all versions &amp; Mantis errata in Release Notes &rarr;</a>
        </p>
        {"".join(dev_cards)}
      </div>
    </div>
  </div>'''
    return compat_html + devs_html


def _render_class_table(rows: List[Dict[str, Any]], empty_msg: str) -> str:
    if not rows:
        return f'<p class="mig-empty">{html.escape(empty_msg)}</p>'
    tr_html = []
    for r in rows:
        cname = r["name"]
        cname_esc = html.escape(cname)
        sub = html.escape(r.get("sub") or "-")
        ver_tag = html.escape(r.get("verTag") or "-")
        badge = _format_status_badge(r.get("status", ""), r.get("clause", ""))
        link_ver = r.get("linkVer", "2020-3.2")
        doc_rel = r.get("docRel", "")
        is_int = "1" if _is_internal_name(cname) else "0"
        if doc_rel:
            name_cell = (
                f'<a href="#/v/{link_ver}/doc/{doc_rel}" class="mig-sym-link" '
                f'data-switch-ver="{html.escape(link_ver)}" data-target-doc="docs_view/{html.escape(doc_rel)}">'
                f'<code>{cname_esc}</code></a>'
            )
        else:
            name_cell = f'<code>{cname_esc}</code>'
        tr_html.append(
            f'<tr data-mig-row="1" data-internal="{is_int}">'
            f'<td>{name_cell}</td>'
            f'<td><span class="mig-sub-pill">{sub}</span></td>'
            f'<td><span class="mig-badge-ver">{ver_tag}</span></td>'
            f'<td>{badge}</td></tr>'
        )
    return (
        '<div class="mig-table-wrap"><table class="mig-table">'
        '<thead><tr><th>Class</th><th>Subsystem</th><th>Release</th><th>Standard / Tag</th></tr></thead>'
        f'<tbody>{"".join(tr_html)}</tbody></table></div>'
    )


def _render_inheritance_table(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return '<p class="mig-empty">No parent class changes detected.</p>'
    tr_html = []
    for r in rows:
        cname = r["name"]
        doc_rel = r.get("docRel", "")
        is_int = "1" if _is_internal_name(cname) else "0"
        if doc_rel:
            name_cell = (
                f'<a href="#/v/2020-3.2/doc/{doc_rel}" class="mig-sym-link" '
                f'data-switch-ver="2020-3.2" data-target-doc="docs_view/{html.escape(doc_rel)}">'
                f'<code>{html.escape(cname)}</code></a>'
            )
        else:
            name_cell = f'<code>{html.escape(cname)}</code>'
        old_p = html.escape(r["oldParent"] or "(none)")
        new_p = html.escape(r["newParent"] or "(none)")
        note = html.escape(r.get("note", ""))
        tr_html.append(
            f'<tr data-mig-row="1" data-internal="{is_int}">'
            f'<td>{name_cell}</td>'
            f'<td><code class="mig-sig-old">{old_p}</code></td>'
            f'<td><code class="mig-sig-new">{new_p}</code></td>'
            f'<td>{note}</td></tr>'
        )
    return (
        '<div class="mig-table-wrap"><table class="mig-table">'
        '<thead><tr><th>Class</th><th>UVM 1.2 Parent</th><th>IEEE 1800.2-2020 Parent</th><th>Impact</th></tr></thead>'
        f'<tbody>{"".join(tr_html)}</tbody></table></div>'
    )


def _render_sig_diff_table(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "<p>No method signature differences detected.</p>"
    tr_html = []
    for r in rows:
        mkey = r["key"]
        mkey_esc = html.escape(mkey)
        sig_a = html.escape(r["sigA"])
        sig_b = html.escape(r["sigB"])
        doc_rel = r.get("docRel", "")
        is_int = "1" if _is_internal_name(mkey) else "0"
        if doc_rel:
            sym_cell = (
                f'<a href="#/v/2020-3.2/doc/{doc_rel}" class="mig-sym-link" '
                f'data-switch-ver="2020-3.2" data-target-doc="docs_view/{html.escape(doc_rel)}">'
                f'<code>{mkey_esc}</code></a>'
            )
        else:
            sym_cell = f'<code>{mkey_esc}</code>'
        tr_html.append(
            f'<tr data-mig-row="1" data-internal="{is_int}">'
            f'<td>{sym_cell}</td>'
            f'<td><code class="mig-sig-old">{sig_a}</code></td>'
            f'<td><code class="mig-sig-new">{sig_b}</code></td>'
            f'</tr>'
        )
    return (
        '<div class="mig-table-wrap"><table class="mig-table mig-sig-table">'
        '<thead><tr><th>Method</th><th>UVM 1.2 Signature</th><th>IEEE 1800.2-2020 (3.2) Signature</th></tr></thead>'
        f'<tbody>{"".join(tr_html)}</tbody></table></div>'
    )


def _render_member_diff_table(rows: List[Dict[str, Any]], kind_label: str, is_removed: bool = False) -> str:
    if not rows:
        return f'<p class="mig-empty">No {html.escape(kind_label.lower())} changes detected.</p>'
    tr_html = []
    for r in rows:
        key = r["key"]
        is_int = "1" if _is_internal_name(key) else "0"
        doc_rel = r.get("docRel", "")
        ver = r.get("linkVer", "uvm-1.2" if is_removed else "2020-3.2")
        if doc_rel:
            name_cell = (
                f'<a href="#/v/{ver}/doc/{doc_rel}" class="mig-sym-link" '
                f'data-switch-ver="{html.escape(ver)}" data-target-doc="docs_view/{html.escape(doc_rel)}">'
                f'<code>{html.escape(key)}</code></a>'
            )
        else:
            name_cell = f'<code>{html.escape(key)}</code>'
        sig = html.escape(r.get("sig", ""))
        ver_tag = html.escape(r.get("verTag", "-"))
        sub = html.escape(r.get("sub", "-"))
        tr_html.append(
            f'<tr data-mig-row="1" data-internal="{is_int}">'
            f'<td>{name_cell}</td>'
            f'<td><span class="mig-sub-pill">{sub}</span></td>'
            f'<td><span class="mig-badge-ver">{ver_tag}</span></td>'
            f'<td><code class="{"mig-sig-old" if is_removed else "mig-sig-new"}">{sig}</code></td>'
            f'</tr>'
        )
    sig_col = "Previous Signature (UVM 1.2)" if is_removed else "Signature / Parameters"
    ver_col = "Removed In" if is_removed else "Added In"
    return (
        '<div class="mig-table-wrap"><table class="mig-table mig-sig-table">'
        f'<thead><tr><th>{html.escape(kind_label)}</th><th>Subsystem</th><th>{ver_col}</th><th>{sig_col}</th></tr></thead>'
        f'<tbody>{"".join(tr_html)}</tbody></table></div>'
    )


def generate_migration_guide() -> Path:
    sh.configure_symbol_catalog(BASE_DIR / "versions" / "uvm-1.2" / "data" / "uvm_source_database.json")
    diffs = _load_diffs()
    ver_order = _load_version_order()
    snaps = diffs.get("snapshots", {})
    s12 = snaps.get("uvm-1.2", {})
    s17 = snaps.get("2017-1.1", {})
    s20 = snaps.get("2020-3.2", {})

    cls12 = s12.get("classes", {})
    cls20 = s20.get("classes", {})
    mth12 = s12.get("methods", {})
    mth20 = s20.get("methods", {})
    mac12 = s12.get("macros", {})
    mac20 = s20.get("macros", {})

    # 1. Added & Removed Classes
    added_classes = []
    for cname in sorted(set(cls20) - set(cls12)):
        cinfo = cls20[cname]
        since, _ = _find_lifecycle(cname, "classes", snaps, ver_order)
        added_classes.append({
            "name": cname,
            "sub": cinfo.get("sub", "base"),
            "status": cinfo.get("st") or "ieee",
            "clause": cinfo.get("cl") or ("Accellera Ext" if cinfo.get("st") == "accellera" else "IEEE 1800.2"),
            "verTag": since or "2020-3.2",
            "linkVer": "2020-3.2",
            "docRel": _doc_rel_from_file(cinfo.get("f", ""), "doc-nav-main"),
        })

    removed_classes = []
    for cname in sorted(set(cls12) - set(cls20)):
        cinfo = cls12[cname]
        _, rem_in = _find_lifecycle(cname, "classes", snaps, ver_order)
        removed_classes.append({
            "name": cname,
            "sub": cinfo.get("sub", "base"),
            "status": "removed",
            "clause": "Removed",
            "verTag": rem_in or "2017-0.9",
            "linkVer": "uvm-1.2",
            "docRel": _doc_rel_from_file(cinfo.get("f", ""), "doc-nav-main"),
        })

    # 2. Inheritance Changes
    inheritance_changes = []
    for cname in sorted(set(cls12) & set(cls20)):
        p12 = cls12[cname].get("p", "")
        p20 = cls20[cname].get("p", "")
        if p12 != p20:
            if p20 == "uvm_policy":
                note = "Unified policy base class (IEEE 1800.2)"
            elif p20 == "uvm_callback":
                note = "Typed callback base alignment"
            elif p20 == "uvm_void" and not p12:
                note = "Explicit uvm_void root alignment"
            else:
                note = "Class hierarchy refactor"
            inheritance_changes.append({
                "name": cname,
                "oldParent": p12,
                "newParent": p20,
                "note": note,
                "docRel": _doc_rel_from_file(cls20[cname].get("f", ""), "doc-nav-main"),
            })

    # 3. Changed Method Signatures
    sig_changes = []
    for mkey in sorted(set(mth12) & set(mth20)):
        if mth12[mkey]["sig"] != mth20[mkey]["sig"]:
            sig_changes.append({
                "key": mkey,
                "sigA": mth12[mkey]["sig"],
                "sigB": mth20[mkey]["sig"],
                "docRel": _doc_rel_from_file(mth20[mkey].get("f", ""), mkey.replace("::", ".")),
            })

    # 4. Removed & Added Methods
    removed_methods = []
    for mkey in sorted(set(mth12) - set(mth20)):
        minfo = mth12[mkey]
        _, rem_in = _find_lifecycle(mkey, "methods", snaps, ver_order)
        removed_methods.append({
            "key": mkey,
            "sub": minfo.get("sub", "base"),
            "verTag": rem_in or "2017-0.9",
            "sig": minfo.get("sig", ""),
            "linkVer": "uvm-1.2",
            "docRel": _doc_rel_from_file(minfo.get("f", ""), mkey.replace("::", ".")),
        })

    added_methods = []
    for mkey in sorted(set(mth20) - set(mth12)):
        minfo = mth20[mkey]
        since, _ = _find_lifecycle(mkey, "methods", snaps, ver_order)
        added_methods.append({
            "key": mkey,
            "sub": minfo.get("sub", "base"),
            "verTag": since or "2020-3.2",
            "sig": minfo.get("sig", ""),
            "linkVer": "2020-3.2",
            "docRel": _doc_rel_from_file(minfo.get("f", ""), mkey.replace("::", ".")),
        })

    # 5. Added & Removed Macros
    removed_macros = []
    for mname in sorted(set(mac12) - set(mac20)):
        minfo = mac12[mname]
        _, rem_in = _find_lifecycle(mname, "macros", snaps, ver_order)
        pr = minfo.get("pr", "")
        removed_macros.append({
            "key": mname,
            "sub": minfo.get("sub", "macros"),
            "verTag": rem_in or "2017-0.9",
            "sig": f"`define {mname}{pr}",
            "linkVer": "uvm-1.2",
            "docRel": _doc_rel_from_file(minfo.get("f", ""), mname),
        })

    added_macros = []
    for mname in sorted(set(mac20) - set(mac12)):
        minfo = mac20[mname]
        since, _ = _find_lifecycle(mname, "macros", snaps, ver_order)
        pr = minfo.get("pr", "")
        added_macros.append({
            "key": mname,
            "sub": minfo.get("sub", "macros"),
            "verTag": since or "2020-3.2",
            "sig": f"`define {mname}{pr}",
            "linkVer": "2020-3.2",
            "docRel": _doc_rel_from_file(minfo.get("f", ""), mname),
        })

    stats_12_17 = diffs.get("highlights", {}).get("uvm-1.2->2017-1.1", {})
    stats_17_20 = diffs.get("highlights", {}).get("2017-1.1->2020-3.2", {})

    c20_add = len(added_classes)
    c20_rem = len(removed_classes)
    inh_chg = len(inheritance_changes)
    m20_add = len(added_methods)
    m20_rem = len(removed_methods)
    m20_chg = len(sig_changes)
    mac20_add = len(added_macros)
    mac20_rem = len(removed_macros)
    pub_m20_rem = sum(1 for r in removed_methods if not _is_internal_name(r["key"]))
    pub_mac20_rem = sum(1 for r in removed_macros if not _is_internal_name(r["key"]))

    breadcrumbs = pbc.render_breadcrumbs(
        [
            {"title": "Home", "href": "home.html", "data_href": "home.html", "is_home": True},
            {"title": "Migration Guide (UVM 1.2 → IEEE 1800.2)"},
        ],
        "./",
    )

    banner = pbc.render_banner(
        info_html=(
            '<span class="banner-label">Guide:</span> '
            '<code>UVM 1.2 &rarr; IEEE 1800.2-2017 / 2020-3.2</code> '
            '<span class="badge-ieee">AST-Verified</span>'
        ),
        actions_html=(
            '<a href="compare_versions.html?from=uvm-1.2&amp;to=2020-3.2" '
            'class="btn btn-sm btn-primary mig-compare-btn" data-compare-from="uvm-1.2" data-compare-to="2020-3.2">'
            'Open Interactive API Diff (UVM-1.2 &rarr; 2020-3.2)</a>'
        ),
    )

    body = f'''
<div id="Content">
  <div class="CSection" id="doc-nav-overview" data-doc-topic="doc-nav-overview" data-anchor="Overview">
    <div class="CTopic" id="MainTopic">
      <h1 class="CTitle"><a name="Overview" id="Overview">UVM 1.2 &rarr; IEEE 1800.2 Migration Guide</a></h1>
      <div class="CBody">
        <p>
          Moving a verification environment from <strong>Accellera UVM 1.2</strong> to
          <strong>IEEE Std 1800.2-2017</strong> and <strong>IEEE Std 1800.2-2020</strong> preserves the core
          testbench topology (<code>uvm_component</code>, phases, sequences, TLM, RAL) while standardizing
          object policies, initialization hooks, and removing long-deprecated 1.0/1.1 compatibility APIs.
        </p>

        <div class="mig-roadmap" aria-label="Recommended migration path">
          <div class="mig-step-card">
            <span class="mig-step-num">1</span>
            <div class="mig-step-title">Clean under UVM 1.2</div>
            <div class="mig-step-desc">Compile with <code>+define+UVM_NO_DEPRECATED</code> and replace <code>set_config_*</code> &amp; legacy OVM calls.</div>
          </div>
          <div class="mig-step-card">
            <span class="mig-step-num">2</span>
            <div class="mig-step-title">Target 2017-1.1</div>
            <div class="mig-step-desc">Adopt <code>uvm_init()</code>, policy setters, and updated method signatures (<code>+{stats_12_17.get("methods", {}).get("added", 117)}</code> methods).</div>
          </div>
          <div class="mig-step-card">
            <span class="mig-step-num">3</span>
            <div class="mig-step-title">Upgrade to 2020-3.2</div>
            <div class="mig-step-desc">Adopt <code>uvm_policy</code>, <code>uvm_test_runner</code>, and optionally link <code>compat/</code> during transition.</div>
          </div>
          <div class="mig-step-card">
            <span class="mig-step-num">4</span>
            <div class="mig-step-title">Native 1800.2</div>
            <div class="mig-step-desc">Drop <code>uvm_compat_pkg.sv</code> and audit <code>@uvm-ieee</code> vs <code>@uvm-accellera</code> APIs.</div>
          </div>
        </div>

        <div class="mig-kpi-grid">
          <div class="mig-kpi-card">
            <div class="mig-kpi-title">Classes (UVM-1.2 &rarr; 2020-3.2)</div>
            <div class="mig-kpi-val"><span class="mig-plus">+{c20_add}</span> / <span class="mig-minus">-{c20_rem}</span> / <span class="mig-mod">{inh_chg} parent</span></div>
          </div>
          <div class="mig-kpi-card">
            <div class="mig-kpi-title">Methods (UVM-1.2 &rarr; 2020-3.2)</div>
            <div class="mig-kpi-val"><span class="mig-plus">+{m20_add}</span> / <span class="mig-minus">-{m20_rem}</span> <span style="font-weight:400;font-size:0.78rem;color:var(--text-muted)">({pub_m20_rem} pub)</span> / <span class="mig-mod">~{m20_chg} sig</span></div>
          </div>
          <div class="mig-kpi-card">
            <div class="mig-kpi-title">Macros (UVM-1.2 &rarr; 2020-3.2)</div>
            <div class="mig-kpi-val"><span class="mig-plus">+{mac20_add}</span> / <span class="mig-minus">-{mac20_rem}</span> <span style="font-weight:400;font-size:0.78rem;color:var(--text-muted)">({pub_mac20_rem} pub)</span></div>
          </div>
          <div class="mig-kpi-card">
            <div class="mig-kpi-title">UVM-1.2 &rarr; 2017-1.1 / 2017 &rarr; 2020</div>
            <div class="mig-kpi-val"><span class="mig-plus">+{stats_12_17.get("methods", {}).get("added", 117)}m</span> &rarr; <span class="mig-plus">+{stats_17_20.get("classes", {}).get("added", 33)}c</span>, <span class="mig-mod">~{stats_17_20.get("methods", {}).get("changed", 46)} sig</span></div>
          </div>
        </div>

        <div class="mig-checklist-card" id="mig-checklist">
          <div class="mig-checklist-head">
            <div>
              <strong>Interactive Migration Checklist</strong>
              <span class="mig-checklist-count" id="mig-checklist-count">0 / 8 completed</span>
            </div>
            <button type="button" class="btn btn-sm btn-outline" id="mig-checklist-reset">Reset</button>
          </div>
          <div class="mig-progress-track"><div class="mig-progress-fill" id="mig-progress-fill" style="width:0%"></div></div>
          <div class="mig-checklist-grid">
            <label class="mig-check-item"><input type="checkbox" data-mig-chk="no-dep"><span>Compile UVM 1.2 with <code>+define+UVM_NO_DEPRECATED</code> and fix all compiler warnings/errors.</span></label>
            <label class="mig-check-item"><input type="checkbox" data-mig-chk="cfg-db"><span>Replace removed <code>set_config_int</code> / <code>set_config_string</code> / <code>set_config_object</code> with <code>uvm_config_db::set()</code>.</span></label>
            <label class="mig-check-item"><input type="checkbox" data-mig-chk="policies"><span>Replace direct <code>.knobs</code> field tweaks with <code>uvm_policy</code> / printer / comparer / packer setter APIs.</span></label>
            <label class="mig-check-item"><input type="checkbox" data-mig-chk="parents"><span>Check the <strong>{inh_chg} classes</strong> with changed base classes (e.g. policies &rarr; <code>uvm_policy</code>, <code>uvm_event_callback</code> &rarr; <code>uvm_callback</code>).</span></label>
            <label class="mig-check-item"><input type="checkbox" data-mig-chk="sigs"><span>Update overrides matching the <strong>{m20_chg} changed method signatures</strong> (e.g. <code>do_copy</code>, <code>do_compare</code>, <code>uvm_reg</code>).</span></label>
            <label class="mig-check-item"><input type="checkbox" data-mig-chk="init"><span>Adapt custom startup/coreservice code to <code>uvm_init()</code>, <code>uvm_test_runner</code>, or <code>`uvm_post_init_decl</code>.</span></label>
            <label class="mig-check-item"><input type="checkbox" data-mig-chk="compat"><span>Use <code>compat/uvm_compat_pkg.sv</code> temporarily if legacy UVM-1.2 macros or packer helpers are still required.</span></label>
            <label class="mig-check-item"><input type="checkbox" data-mig-chk="badges"><span>Audit dependencies on <code>@uvm-accellera</code> / <code>@uvm-contrib</code> helpers vs normative <code>@uvm-ieee</code> APIs.</span></label>
          </div>
        </div>
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-policies" data-doc-topic="doc-nav-policies" data-anchor="Policy_Classes">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Policy_Classes" id="Policy_Classes">1. Policy Classes Overhaul (uvm_policy, Copier, Comparer, Packer, Printer, Recorder)</a></h2>
      <div class="CBody">
        <p>
          One of the largest structural shifts in IEEE 1800.2 is the introduction of <code>uvm_policy</code>
          as a common base class for <code>uvm_copier</code>, <code>uvm_comparer</code>, <code>uvm_packer</code>,
          <code>uvm_printer</code>, and <code>uvm_recorder</code>, together with the active-object recursion stack
          (<code>push_active_object</code> / <code>pop_active_object</code> / <code>get_active_object</code>).
        </p>
        <h4>UVM 1.2 Pattern vs. IEEE 1800.2 Pattern</h4>
        {_code_block('''// UVM 1.2: direct field manipulation on legacy policy globals
uvm_default_printer.knobs.depth = 2;
uvm_default_comparer.show_max = 10;

// IEEE 1800.2: explicit policy APIs & uvm_policy base
uvm_table_printer my_printer = new("my_printer");
my_printer.set_max_depth(2);
txn.print(my_printer);

// Custom do_copy with standard uvm_copier argument
virtual function void do_copy(uvm_object rhs);
  my_txn rhs_;
  if (!$cast(rhs_, rhs)) `uvm_fatal("CAST", "Type mismatch")
  super.do_copy(rhs);
  this.addr = rhs_.addr;
endfunction''')}
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-init" data-doc-topic="doc-nav-init" data-anchor="Initialization">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Initialization" id="Initialization">2. Initialization, uvm_init(), uvm_test_runner &amp; Phasing</a></h2>
      <div class="CBody">
        <p>
          IEEE 1800.2 introduces <code>uvm_init()</code> (in <code>uvm_globals.svh</code>), formalizes test execution
          through <code>uvm_test_runner</code> and <code>uvm_phase_hopper</code> (added in 2020-2.0+), and exposes
          lifecycle hooks such as <code>`uvm_post_init_decl</code> / <code>`uvm_pre_run_decl</code> and
          <code>uvm_core_state</code> callbacks. Calling <code>run_test()</code> directly continues to invoke
          <code>uvm_init()</code> automatically.
        </p>
        {_code_block('''// IEEE 1800.2 explicit initialization when registering a custom coreservice
initial begin
  uvm_coreservice_t cs = my_custom_coreservice::get();
  uvm_init(cs);
  run_test();
end

// UVM 2020-3.2: declarative post-init hook without static-init races
`uvm_post_init_decl(my_pkg::register_extensions())''')}
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-config-ral" data-doc-topic="doc-nav-config-ral" data-anchor="Config_Sequences_RAL">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Config_Sequences_RAL" id="Config_Sequences_RAL">3. Configuration DB, Sequences &amp; Register Layer (UVM_REG)</a></h2>
      <div class="CBody">
        <p>
          Legacy <code>uvm_component::set_config_int</code> / <code>set_config_string</code> / <code>set_config_object</code>
          helpers and deprecated sequence-library helpers (such as <code>uvm_sequence_library_cfg</code>) were removed
          after UVM 1.2. All configuration now flows uniformly through <code>uvm_config_db#(T)</code> and
          <code>uvm_resource_db#(T)</code>. In <code>UVM_REG</code>, register models preserve backward compatibility
          for standard read/write flows while tightening <code>uvm_reg_field</code>, <code>uvm_reg_map</code>, and
          <code>uvm_reg_adapter</code> signatures.
        </p>
        {_code_block('''// UVM 1.2 (removed in IEEE 1800.2)
set_config_int("env.agent*", "is_active", UVM_PASSIVE);
set_config_object("env.agent.drv", "cfg", my_cfg, 0);

// IEEE 1800.2 (recommended already in UVM 1.2)
uvm_config_db#(uvm_active_passive_enum)::set(this, "env.agent*", "is_active", UVM_PASSIVE);
uvm_config_db#(my_agent_cfg)::set(this, "env.agent.drv", "cfg", my_cfg);''')}
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-compat" data-doc-topic="doc-nav-compat" data-anchor="Compatibility_Layer">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Compatibility_Layer" id="Compatibility_Layer">4. Deprecated APIs, UVM_NO_DEPRECATED &amp; compat/ Layer</a></h2>
      <div class="CBody">
        <p>
          Starting with <strong>UVM 2020-2.0</strong>, Accellera ships a dedicated <code>compat/</code> package
          (<code>uvm_compat_pkg.sv</code>) providing backward-compatibility shims for legacy UVM-1.2 codebases during
          incremental migration:
        </p>
        <ul>
          <li><code>compat/uvm_compat_macros.svh</code> &amp; <code>uvm_compat_message_defines.svh</code> — legacy reporting/utility macro shims.</li>
          <li><code>compat/uvm_compat_packer.svh</code> — UVM 1.2 packer compatibility helpers.</li>
          <li><code>compat/uvm_compat_proxy_sequence.svh</code> &amp; <code>uvm_compat_typedefs.svh</code> — sequence and typedef shims.</li>
          <li>Use <code>+define+UVM_NO_DEPRECATED</code> under UVM 1.2 first so the compiler flags every deprecated symbol before switching libraries.</li>
        </ul>
        {_code_block('''# Step 1: Audit legacy UVM-1.2 codebase
vlog +incdir+$UVM_12_HOME/src +define+UVM_NO_DEPRECATED $UVM_12_HOME/src/uvm_pkg.sv my_tb.sv

# Step 2 (optional transition): Compile with 2020-3.2 compat package
vlog +incdir+$UVM_2020_HOME/src +incdir+$UVM_2020_HOME/compat $UVM_2020_HOME/src/uvm_pkg.sv $UVM_2020_HOME/compat/uvm_compat_pkg.sv my_tb.sv''', lang="bash")}
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-extensions" data-doc-topic="doc-nav-extensions" data-anchor="Accellera_Extensions">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Accellera_Extensions" id="Accellera_Extensions">5. Reading @uvm-ieee, @uvm-accellera &amp; @uvm-contrib Badges</a></h2>
      <div class="CBody">
        <p>
          Accellera's IEEE 1800.2 reference implementation annotates every public symbol to clarify what is normative
          in the IEEE LRM versus what is an Accellera extension:
        </p>
        <ul>
          <li><span class="badge-ieee" title="Normative API defined in IEEE 1800.2">IEEE 1800.2 §X.Y</span> — Normative API defined in the specified IEEE 1800.2 clause.</li>
          <li><span class="badge-contrib" title="Contributed extension proposed for a future IEEE 1800.2 revision (not yet normative)">Contrib</span> — Extension proposed for a future IEEE 1800.2 revision (<code>@uvm-contrib</code>).</li>
          <li><span class="badge-accellera" title="Accellera extension: reference-implementation helper or debug utility (not part of the normative IEEE 1800.2 LRM)">Accellera Ext</span> — Accellera reference-implementation helper/debug utility (<code>@uvm-accellera</code>, e.g. <code>+UVM_PHASE_TRACE</code>, <code>uvm_spell_chkr</code>).</li>
          <li><span class="badge-compat" title="Backward-compatibility adapter for migrating from earlier UVM versions">Compat</span> — Backward-compatibility adapter in <code>compat/</code> (<code>@uvm-compat</code>).</li>
        </ul>
      </div>
    </div>
  </div>

  {_render_compat_and_deviations_sections()}

  <div class="mig-filter-bar" id="mig-filter-bar">
    <div class="mig-filter-input-wrap">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
      <input type="search" id="mig-filter-input" class="mig-filter-input" placeholder="Filter all AST tables below (class, method, macro, subsystem, version...)" aria-label="Filter migration AST tables">
    </div>
    <label class="mig-filter-toggle">
      <input type="checkbox" id="mig-public-only" checked>
      <span>Public APIs only (hide internal <code>m_uvm_*</code> / <code>_*</code>)</span>
    </label>
    <span class="mig-filter-status" id="mig-filter-status"></span>
  </div>

  <div class="CGroup" id="doc-nav-inheritance-changes" data-doc-topic="doc-nav-inheritance-changes" data-anchor="Inheritance_Changes">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Inheritance_Changes" id="Inheritance_Changes">6. Base Class &amp; Inheritance Changes (UVM-1.2 &rarr; 2020-3.2) — {inh_chg} classes</a></h2>
      <div class="CBody">
        <p>Classes present in both UVM 1.2 and IEEE 1800.2-2020 whose direct parent class changed:</p>
        {_render_inheritance_table(inheritance_changes)}
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-added-classes" data-doc-topic="doc-nav-added-classes" data-anchor="Added_Classes">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Added_Classes" id="Added_Classes">7. New Classes in IEEE 1800.2-2020 (vs UVM 1.2) — {c20_add} classes</a></h2>
      <div class="CBody">
        <p>Classes introduced between <code>2017-0.9</code> and <code>2020-3.2</code> that did not exist in <code>UVM 1.2</code>:</p>
        {_render_class_table(added_classes, "No added classes detected.")}
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-removed-classes" data-doc-topic="doc-nav-removed-classes" data-anchor="Removed_Classes">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Removed_Classes" id="Removed_Classes">8. Removed Classes Since UVM 1.2 — {c20_rem} classes</a></h2>
      <div class="CBody">
        <p>Classes present in <code>UVM 1.2</code> that are no longer part of <code>UVM 2020-3.2</code>:</p>
        {_render_class_table(removed_classes, "No removed classes detected.")}
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-sig-changes" data-doc-topic="doc-nav-sig-changes" data-anchor="Signature_Changes">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Signature_Changes" id="Signature_Changes">9. Changed Method Signatures (UVM-1.2 &rarr; 2020-3.2) — {m20_chg} methods</a></h2>
      <div class="CBody">
        <p>Methods present in both versions whose normalized return type, modifiers, or parameter list changed:</p>
        <details class="mig-details" open>
          <summary>Show / collapse {m20_chg} changed signatures</summary>
          {_render_sig_diff_table(sig_changes)}
        </details>
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-removed-methods" data-doc-topic="doc-nav-removed-methods" data-anchor="Removed_Methods">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Removed_Methods" id="Removed_Methods">10. Removed Methods (UVM-1.2 &rarr; 2020-3.2) — {m20_rem} methods ({pub_m20_rem} public)</a></h2>
      <div class="CBody">
        <p>Methods present in <code>UVM 1.2</code> that were removed or replaced in <code>UVM 2020-3.2</code>:</p>
        <details class="mig-details" open>
          <summary>Show / collapse {m20_rem} removed methods</summary>
          {_render_member_diff_table(removed_methods, "Method", is_removed=True)}
        </details>
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-added-methods" data-doc-topic="doc-nav-added-methods" data-anchor="Added_Methods">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Added_Methods" id="Added_Methods">11. Added Methods (UVM-1.2 &rarr; 2020-3.2) — {m20_add} methods</a></h2>
      <div class="CBody">
        <p>New methods introduced in IEEE 1800.2 releases (expand or use the filter bar above to search):</p>
        <details class="mig-details">
          <summary>Expand {m20_add} added methods</summary>
          {_render_member_diff_table(added_methods, "Method", is_removed=False)}
        </details>
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-macro-changes" data-doc-topic="doc-nav-macro-changes" data-anchor="Macro_Changes">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Macro_Changes" id="Macro_Changes">12. Macro Additions &amp; Removals (UVM-1.2 &rarr; 2020-3.2) — +{mac20_add} / -{mac20_rem}</a></h2>
      <div class="CBody">
        <p>Macros removed since <code>UVM 1.2</code> ({mac20_rem}) and macros added up to <code>2020-3.2</code> ({mac20_add}):</p>
        <details class="mig-details" open>
          <summary>Removed macros ({mac20_rem} total, {pub_mac20_rem} public)</summary>
          {_render_member_diff_table(removed_macros, "Macro", is_removed=True)}
        </details>
        <details class="mig-details">
          <summary>Added macros ({mac20_add} total)</summary>
          {_render_member_diff_table(added_macros, "Macro", is_removed=False)}
        </details>
      </div>
    </div>
  </div>
</div>
'''

    inline_js = '''<script>
(function () {
  var STORAGE_KEY = 'uvm_migration_checklist_v1';
  var checkboxes = Array.prototype.slice.call(document.querySelectorAll('input[data-mig-chk]'));
  var countEl = document.getElementById('mig-checklist-count');
  var fillEl = document.getElementById('mig-progress-fill');
  var resetBtn = document.getElementById('mig-checklist-reset');

  function loadChecklistState() {
    try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}') || {}; } catch (e) { return {}; }
  }

  function saveChecklistState(state) {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); } catch (e) { }
  }

  function refreshChecklistUi() {
    var done = 0;
    checkboxes.forEach(function (cb) {
      var lbl = cb.closest('.mig-check-item');
      if (cb.checked) done++;
      if (lbl) lbl.classList.toggle('is-checked', cb.checked);
    });
    var total = checkboxes.length;
    if (countEl) countEl.textContent = done + ' / ' + total + ' completed';
    if (fillEl) fillEl.style.width = (total ? Math.round((done * 100) / total) : 0) + '%';
  }

  if (checkboxes.length) {
    var saved = loadChecklistState();
    checkboxes.forEach(function (cb) {
      var k = cb.getAttribute('data-mig-chk');
      cb.checked = !!saved[k];
      cb.addEventListener('change', function () {
        var st = loadChecklistState();
        st[k] = cb.checked;
        saveChecklistState(st);
        refreshChecklistUi();
      });
    });
    if (resetBtn) {
      resetBtn.addEventListener('click', function () {
        checkboxes.forEach(function (cb) { cb.checked = false; });
        saveChecklistState({});
        refreshChecklistUi();
      });
    }
    refreshChecklistUi();
  }

  var filterInput = document.getElementById('mig-filter-input');
  var publicOnlyCb = document.getElementById('mig-public-only');
  var filterStatusEl = document.getElementById('mig-filter-status');
  var allRows = Array.prototype.slice.call(document.querySelectorAll('tr[data-mig-row]'));

  function applyTableFilter() {
    var q = (filterInput ? filterInput.value : '').trim().toLowerCase();
    var pubOnly = publicOnlyCb ? publicOnlyCb.checked : false;
    var visibleCount = 0;
    allRows.forEach(function (tr) {
      var isInt = tr.getAttribute('data-internal') === '1';
      var show = true;
      if (pubOnly && isInt) show = false;
      if (show && q) {
        var txt = (tr.textContent || '').toLowerCase();
        if (txt.indexOf(q) === -1) show = false;
      }
      tr.style.display = show ? '' : 'none';
      if (show) visibleCount++;
    });
    if (q) {
      document.querySelectorAll('.mig-details').forEach(function (det) {
        if (det.querySelector('tr[data-mig-row]:not([style*="display: none"])')) {
          det.open = true;
        }
      });
    }
    if (filterStatusEl) {
      filterStatusEl.textContent = visibleCount + ' / ' + allRows.length + ' rows';
    }
  }

  if (filterInput) filterInput.addEventListener('input', applyTableFilter);
  if (publicOnlyCb) publicOnlyCb.addEventListener('change', applyTableFilter);
  applyTableFilter();

  document.addEventListener('click', function (e) {
    var compLink = e.target.closest('[data-compare-from]');
    if (compLink && window.parent && window.parent !== window) {
      e.preventDefault();
      window.parent.postMessage({
        type: 'openCompareView',
        from: compLink.getAttribute('data-compare-from') || 'uvm-1.2',
        to: compLink.getAttribute('data-compare-to') || '2020-3.2'
      }, '*');
      return;
    }
    var symLink = e.target.closest('[data-switch-ver]');
    if (symLink && window.parent && window.parent !== window) {
      e.preventDefault();
      window.parent.postMessage({
        type: 'switchVersion',
        versionId: symLink.getAttribute('data-switch-ver'),
        targetUrl: symLink.getAttribute('data-target-doc')
      }, '*');
    }
  });
})();
</script>'''

    html_doc = pbc.render_html_shell(
        title="UVM 1.2 to IEEE 1800.2 Migration Guide",
        body_content=body + "\n" + inline_js,
        root_rel="./",
        site_root_rel="./",
        version_root_rel="./",
        version_id="uvm-1.2",
        breadcrumbs_html=breadcrumbs,
        banner_html=banner,
        include_toc=True,
        is_full_page=False,
    )

    OUT_HTML.write_text(html_doc, encoding="utf-8", newline="\n")
    print(
        f"Generated {OUT_HTML} ({c20_add} added classes, {c20_rem} removed classes, "
        f"{inh_chg} parent changes, {m20_chg} changed signatures, "
        f"{m20_rem} removed methods, {m20_add} added methods, "
        f"+{mac20_add}/-{mac20_rem} macros)."
    )
    return OUT_HTML


if __name__ == "__main__":
    generate_migration_guide()
