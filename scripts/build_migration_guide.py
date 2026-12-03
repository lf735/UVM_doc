#!/usr/bin/env python3
"""
Generate migration_guide.html — UVM 1.2 -> IEEE 1800.2-2017 / 2020 Migration Guide.
Combines curated architectural guidance with live AST diff tables from data/version_diffs.json.
"""

import html
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "scripts"))

import page_builder_common as pbc
import syntax_highlighter as sh

DIFFS_JSON = BASE_DIR / "data" / "version_diffs.json"
OUT_HTML = BASE_DIR / "migration_guide.html"


def _code_block(sv_code: str, lang: str = "SystemVerilog") -> str:
    return pbc.render_code_block(sv_code.strip("\n"), lang=lang)


def _load_diffs() -> Dict[str, Any]:
    if not DIFFS_JSON.is_file():
        return {}
    with open(DIFFS_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def _render_class_table(rows: List[Dict[str, Any]], empty_msg: str) -> str:
    if not rows:
        return f"<p class=\"mig-empty\">{html.escape(empty_msg)}</p>"
    tr_html = []
    for r in rows:
        cname = html.escape(r["name"])
        sub = html.escape(r.get("sub", "-"))
        status = html.escape(r.get("clause") or r.get("status") or "IEEE 1800.2")
        link_ver = r.get("linkVer", "2020-3.2")
        doc_rel = r.get("docRel", "")
        if doc_rel:
            name_cell = (
                f'<a href="#/v/{link_ver}/doc/{doc_rel}" class="mig-sym-link" '
                f'data-switch-ver="{html.escape(link_ver)}" data-target-doc="docs_view/{html.escape(doc_rel)}">'
                f'<code>{cname}</code></a>'
            )
        else:
            name_cell = f'<code>{cname}</code>'
        tr_html.append(
            f'<tr><td>{name_cell}</td><td><span class="mig-sub-pill">{sub}</span></td>'
            f'<td><span class="badge-ieee">{status}</span></td></tr>'
        )
    return (
        '<div class="mig-table-wrap"><table class="mig-table">'
        '<thead><tr><th>Class</th><th>Subsystem</th><th>Standard / Tag</th></tr></thead>'
        f'<tbody>{"".join(tr_html)}</tbody></table></div>'
    )


def _render_sig_diff_table(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "<p>No method signature differences detected.</p>"
    tr_html = []
    for r in rows:
        mkey = html.escape(r["key"])
        sig_a = html.escape(r["sigA"])
        sig_b = html.escape(r["sigB"])
        doc_rel = r.get("docRel", "")
        if doc_rel:
            sym_cell = (
                f'<a href="#/v/2020-3.2/doc/{doc_rel}" class="mig-sym-link" '
                f'data-switch-ver="2020-3.2" data-target-doc="docs_view/{html.escape(doc_rel)}">'
                f'<code>{mkey}</code></a>'
            )
        else:
            sym_cell = f'<code>{mkey}</code>'
        tr_html.append(
            f'<tr>'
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


def generate_migration_guide() -> Path:
    sh.configure_symbol_catalog(BASE_DIR / "data" / "uvm_source_database.json")
    diffs = _load_diffs()
    snaps = diffs.get("snapshots", {})
    s12 = snaps.get("1.2", {})
    s17 = snaps.get("2017-1.1", {})
    s20 = snaps.get("2020-3.2", {})

    cls12 = s12.get("classes", {})
    cls20 = s20.get("classes", {})
    mth12 = s12.get("methods", {})
    mth20 = s20.get("methods", {})
    mac12 = s12.get("macros", {})
    mac20 = s20.get("macros", {})

    added_classes = []
    for cname in sorted(set(cls20) - set(cls12)):
        cinfo = cls20[cname]
        f = cinfo.get("f", "")
        doc_rel = f.replace(".svh", "-svh.html").replace(".sv", "-sv.html") if f else ""
        added_classes.append({
            "name": cname,
            "sub": cinfo.get("sub", "base"),
            "status": cinfo.get("st") or "ieee",
            "clause": cinfo.get("cl") or ("Accellera Ext" if cinfo.get("st") == "accellera" else "IEEE 1800.2"),
            "linkVer": "2020-3.2",
            "docRel": f"{doc_rel}#doc-nav-main" if doc_rel else "",
        })

    removed_classes = []
    for cname in sorted(set(cls12) - set(cls20)):
        cinfo = cls12[cname]
        removed_classes.append({
            "name": cname,
            "sub": cinfo.get("sub", "base"),
            "status": "removed",
            "clause": "Removed post-1.2",
            "linkVer": "1.2",
            "docRel": "",
        })

    sig_changes = []
    for mkey in sorted(set(mth12) & set(mth20)):
        if mth12[mkey]["sig"] != mth20[mkey]["sig"]:
            f = mth20[mkey].get("f", "")
            doc_rel = f.replace(".svh", "-svh.html").replace(".sv", "-sv.html") if f else ""
            sig_changes.append({
                "key": mkey,
                "sigA": mth12[mkey]["sig"],
                "sigB": mth20[mkey]["sig"],
                "docRel": doc_rel,
            })

    stats_12_17 = diffs.get("highlights", {}).get("1.2->2017-1.1", {})
    stats_17_20 = diffs.get("highlights", {}).get("2017-1.1->2020-3.2", {})
    stats_12_20 = diffs.get("highlights", {}).get("1.2->2020-3.2", {})

    c20_add = len(added_classes)
    c20_rem = len(removed_classes)
    m20_add = len(set(mth20) - set(mth12))
    m20_rem = len(set(mth12) - set(mth20))
    m20_chg = len(sig_changes)
    mac20_add = len(set(mac20) - set(mac12))
    mac20_rem = len(set(mac12) - set(mac20))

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
            '<a href="compare_versions.html?from=1.2&amp;to=2020-3.2" '
            'class="btn btn-sm btn-primary mig-compare-btn" data-compare-from="1.2" data-compare-to="2020-3.2">'
            'Open Interactive API Diff (1.2 &rarr; 2020-3.2)</a>'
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
        <div class="mig-kpi-grid">
          <div class="mig-kpi-card">
            <div class="mig-kpi-title">Classes (1.2 &rarr; 2020-3.2)</div>
            <div class="mig-kpi-val"><span class="mig-plus">+{c20_add}</span> / <span class="mig-minus">-{c20_rem}</span></div>
          </div>
          <div class="mig-kpi-card">
            <div class="mig-kpi-title">Methods (1.2 &rarr; 2020-3.2)</div>
            <div class="mig-kpi-val"><span class="mig-plus">+{m20_add}</span> / <span class="mig-minus">-{m20_rem}</span> / <span class="mig-mod">~{m20_chg} sig</span></div>
          </div>
          <div class="mig-kpi-card">
            <div class="mig-kpi-title">Macros (1.2 &rarr; 2020-3.2)</div>
            <div class="mig-kpi-val"><span class="mig-plus">+{mac20_add}</span> / <span class="mig-minus">-{mac20_rem}</span></div>
          </div>
          <div class="mig-kpi-card">
            <div class="mig-kpi-title">2017-1.1 &rarr; 2020-3.2 Delta</div>
            <div class="mig-kpi-val"><span class="mig-plus">+{stats_17_20.get("classes", {}).get("added", 33)} classes</span>, <span class="mig-mod">~{stats_17_20.get("methods", {}).get("changed", 46)} sig</span></div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-policies" data-doc-topic="doc-nav-policies" data-anchor="Policy_Classes">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Policy_Classes" id="Policy_Classes">1. Policy Classes Overhaul (uvm_policy, Copier, Comparer, Packer, Printer)</a></h2>
      <div class="CBody">
        <p>
          One of the largest structural shifts in IEEE 1800.2 is the introduction of <code>uvm_policy</code>
          and the active-object stack (<code>push_active_object</code> / <code>pop_active_object</code> /
          <code>get_active_object</code>), along with standardized policy configuration methods on
          <code>uvm_copier</code>, <code>uvm_comparer</code>, <code>uvm_packer</code>, <code>uvm_printer</code>,
          and <code>uvm_recorder</code>.
        </p>
        <h4>UVM 1.2 Pattern vs. IEEE 1800.2 Pattern</h4>
        {_code_block('''// UVM 1.2: direct field manipulation on legacy policy globals
uvm_default_printer.knobs.depth = 2;
uvm_default_comparer.show_max = 10;

// IEEE 1800.2: explicit policy APIs & uvm_policy base
uvm_table_printer my_printer = new("my_printer");
my_printer.set_max_depth(2);
txn.print(my_printer);

// Custom do_copy / do_compare with active object stack awareness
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
    <div class="CBody">
      <div class="CTopic">
        <h2 class="CTitle"><a name="Initialization" id="Initialization">2. Initialization, uvm_init() &amp; Coreservice Changes</a></h2>
        <p>
          IEEE 1800.2 introduces <code>uvm_init()</code> (defined in <code>uvm_globals.svh</code>) to explicitly
          initialize the UVM core before <code>run_test()</code> if needed (for instance when custom
          <code>uvm_coreservice_t</code> implementations or early callbacks are registered). Calling
          <code>run_test()</code> directly continues to invoke <code>uvm_init()</code> automatically.
        </p>
        {_code_block('''// IEEE 1800.2 explicit initialization when registering a custom coreservice
initial begin
  uvm_coreservice_t cs = my_custom_coreservice::get();
  uvm_init(cs);
  run_test();
end''')}
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-compat" data-doc-topic="doc-nav-compat" data-anchor="Compatibility_Layer">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Compatibility_Layer" id="Compatibility_Layer">3. Deprecated APIs, UVM_NO_DEPRECATED &amp; compat/ Layer</a></h2>
      <div class="CBody">
        <p>
          IEEE 1800.2 removed legacy OVM/UVM 1.0/1.1 deprecated classes (such as <code>uvm_sequence_library_cfg</code>
          or old <code>uvm_sequencer_param_base</code> helpers, plus deprecated <code>set_config_*</code> macros/APIs).
          Starting with <strong>UVM 2020-2.0</strong>, Accellera ships a dedicated <code>compat/</code> package
          (<code>uvm_compat_pkg.sv</code>) providing backward-compatibility shims for legacy 1.2 codebases:
        </p>
        <ul>
          <li><code>compat/uvm_compat_macros.svh</code> &amp; <code>uvm_compat_message_defines.svh</code> — legacy reporting/utility macro shims.</li>
          <li><code>compat/uvm_compat_packer.svh</code> — UVM 1.2 packer compatibility helpers.</li>
          <li><code>compat/uvm_compat_proxy_sequence.svh</code> &amp; <code>uvm_compat_typedefs.svh</code> — sequence and typedef shims.</li>
          <li>Use <code>+define+UVM_NO_DEPRECATED</code> already under UVM 1.2 to catch deprecated calls before upgrading.</li>
        </ul>
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-extensions" data-doc-topic="doc-nav-extensions" data-anchor="Accellera_Extensions">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Accellera_Extensions" id="Accellera_Extensions">4. Reading @uvm-ieee, @uvm-accellera &amp; @uvm-contrib Badges</a></h2>
      <div class="CBody">
        <p>
          Accellera's IEEE 1800.2 reference implementation annotates every public symbol to clarify what is normative
          in the IEEE LRM versus what is an Accellera extension:
        </p>
        <ul>
          <li><span class="badge-ieee">IEEE 1800.2 §X.Y</span> — Normative API defined in the specified IEEE 1800.2 clause.</li>
          <li><span class="badge-contrib">Contrib</span> — Extension proposed for a future IEEE 1800.2 revision (<code>@uvm-contrib</code>).</li>
          <li><span class="badge-accellera">Accellera Ext</span> — Accellera reference-implementation helper/debug utility (<code>@uvm-accellera</code>, e.g. <code>+UVM_PHASE_TRACE</code>, <code>uvm_spell_chkr</code>).</li>
          <li><span class="badge-compat">Compat</span> — Backward-compatibility adapter in <code>compat/</code> (<code>@uvm-compat</code>).</li>
        </ul>
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-added-classes" data-doc-topic="doc-nav-added-classes" data-anchor="Added_Classes">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Added_Classes" id="Added_Classes">5. New Classes in IEEE 1800.2-2020 (vs UVM 1.2) — {c20_add} classes</a></h2>
      <div class="CBody">
        <p>Classes present in <code>UVM 2020-3.2</code> that did not exist in <code>UVM 1.2</code> (extracted directly from the AST database):</p>
        {_render_class_table(added_classes, "No added classes detected.")}
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-removed-classes" data-doc-topic="doc-nav-removed-classes" data-anchor="Removed_Classes">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Removed_Classes" id="Removed_Classes">6. Removed Classes Since UVM 1.2 — {c20_rem} classes</a></h2>
      <div class="CBody">
        <p>Classes present in <code>UVM 1.2</code> that are no longer part of <code>UVM 2020-3.2</code>:</p>
        {_render_class_table(removed_classes, "No removed classes detected.")}
      </div>
    </div>
  </div>

  <div class="CGroup" id="doc-nav-sig-changes" data-doc-topic="doc-nav-sig-changes" data-anchor="Signature_Changes">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Signature_Changes" id="Signature_Changes">7. Changed Method Signatures (1.2 &rarr; 2020-3.2) — {m20_chg} methods</a></h2>
      <div class="CBody">
        <p>Methods present in both versions whose normalized return type, modifiers, or parameter list changed:</p>
        {_render_sig_diff_table(sig_changes)}
      </div>
    </div>
  </div>
</div>
'''

    inline_js = '''<script>
(function () {
  document.addEventListener('click', function (e) {
    var compLink = e.target.closest('[data-compare-from]');
    if (compLink && window.parent && window.parent !== window) {
      e.preventDefault();
      window.parent.postMessage({
        type: 'openCompareView',
        from: compLink.getAttribute('data-compare-from') || '1.2',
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
        version_id="1.2",
        breadcrumbs_html=breadcrumbs,
        banner_html=banner,
        include_toc=True,
        is_full_page=False,
    )

    OUT_HTML.write_text(html_doc, encoding="utf-8", newline="\n")
    print(f"Generated {OUT_HTML} ({len(added_classes)} added classes, {len(removed_classes)} removed classes, {len(sig_changes)} changed signatures).")
    return OUT_HTML


if __name__ == "__main__":
    generate_migration_guide()
