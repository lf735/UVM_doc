#!/usr/bin/env python3
"""
Release Notes & IEEE 1800.2 Deviations Page Generator (`release_notes.html`).

Builds a unified, filterable page from Accellera's `uvm-versions/*/README.md`,
`DEVIATIONS.md`, and upstream `CONTRIBUTING.md` / `DEVELOPMENT.md` references.
"""

import html
import re
from pathlib import Path
from typing import Any, Dict, List

import page_builder_common as pbc
import uvm_release_docs

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_PATH = BASE_DIR / "release_notes.html"


def _symbol_link_pills(symbols: List[str], class_to_doc: Dict[str, str], anchor_maps: Dict[str, Dict[str, str]]) -> str:
    if not symbols:
        return ""
    pills = []
    for sym in symbols:
        if "::" in sym:
            cls_name, meth_name = sym.split("::", 1)
        else:
            cls_name, meth_name = sym, ""
        doc_rel = class_to_doc.get(cls_name)
        if doc_rel:
            amap = anchor_maps.get(doc_rel, {})
            if meth_name:
                cand = f"{cls_name}.{meth_name}"
                resolved = amap.get(cand) or amap.get(meth_name) or amap.get(cls_name) or cand
                target_id = cand if (not resolved or resolved.startswith("doc-nav-item-")) else resolved
            else:
                resolved = amap.get(cls_name) or cls_name
                target_id = cls_name if (not resolved or resolved.startswith("doc-nav-item-")) else resolved
            href = f"docs_view/{doc_rel}#{html.escape(target_id, quote=True)}"
            pills.append(
                f'<a href="{href}" class="rn-sym-pill" data-doc-href="docs_view/{html.escape(doc_rel, quote=True)}#{html.escape(target_id, quote=True)}">'
                f'<code>{html.escape(sym)}</code></a>'
            )
        else:
            pills.append(f'<span class="rn-sym-pill is-static"><code>{html.escape(sym)}</code></span>')
    return f'<div class="rn-sym-list">{"".join(pills)}</div>'


def generate_release_notes(
    class_to_doc: Dict[str, str] = None,
    anchor_maps: Dict[str, Dict[str, str]] = None,
) -> Path:
    class_to_doc = class_to_doc or {}
    anchor_maps = anchor_maps or {}
    data = uvm_release_docs.load_all_release_docs()
    versions = data.get("versions", [])

    total_fixes = sum(len(v["bug_fixes"]) for v in versions)
    total_devs = sum(len(v["deviations"]) for v in versions)

    ver_pills = ['<button type="button" class="rn-ver-pill active" data-ver="all">All Versions</button>']
    for v in versions:
        vid = html.escape(v["version"])
        ver_pills.append(f'<button type="button" class="rn-ver-pill" data-ver="{vid}">{vid}</button>')

    sections_html: List[str] = []
    for v in versions:
        vid = v["version"]
        vid_esc = html.escape(vid)
        anchor_id = f"ver-{re.sub(r'[^a-zA-Z0-9_-]', '-', vid)}"

        # Deviations block
        dev_items_html = []
        for dev in v["deviations"]:
            clause_badge = f'<span class="badge-ieee">IEEE §{html.escape(dev["clause"])}</span>' if dev["clause"] else ""
            mantis_badge = (
                f'<a class="rn-mantis-link" href="{html.escape(dev["mantis_url"], quote=True)}" target="_blank" rel="noopener noreferrer">'
                f'Mantis #{html.escape(dev["mantis_id"])}</a>'
                if dev["mantis_id"] else ""
            )
            sym_pills = _symbol_link_pills(dev["symbols"], class_to_doc, anchor_maps)
            search_blob = html.escape(f'{vid} mantis {dev["mantis_id"]} {dev["clause"]} {" ".join(dev["symbols"])} {dev["summary"]}'.lower(), quote=True)
            dev_anchor = f'{anchor_id}-dev-{dev["num"]}'
            dev_items_html.append(f'''<div class="rn-dev-card" id="{dev_anchor}" data-search="{search_blob}">
  <div class="rn-dev-head">
    <span class="badge-deviation">Deviation #{dev["num"]}</span>
    {clause_badge}
    {mantis_badge}
  </div>
  <div class="rn-dev-body">{dev["body_html"]}</div>
  {sym_pills}
</div>''')

        devs_section = ""
        if dev_items_html:
            devs_section = f'''<div class="rn-subsection">
  <h3 class="rn-subtitle">Deviations from IEEE 1800.2 ({len(dev_items_html)})</h3>
  {"".join(dev_items_html)}
</div>'''

        # Specific notes
        notes_section = ""
        if v["specific_notes_html"]:
            lis = "".join(f"<li>{n}</li>" for n in v["specific_notes_html"])
            notes_section = f'''<div class="rn-subsection">
  <h3 class="rn-subtitle">Release-Specific Notes</h3>
  <ul class="rn-notes-list">{lis}</ul>
</div>'''

        # Bug fixes table
        fixes_section = ""
        if v["bug_fixes"]:
            rows = []
            for bf in v["bug_fixes"]:
                search_blob = html.escape(f'{vid} mantis {bf["mantis_id"]} {bf["desc_html"]}'.lower(), quote=True)
                rows.append(
                    f'<tr class="rn-fix-row" data-search="{search_blob}">'
                    f'<td class="rn-fix-id">{bf["id_html"]}</td>'
                    f'<td class="rn-fix-desc">{bf["desc_html"]}</td>'
                    f'</tr>'
                )
            fixes_section = f'''<div class="rn-subsection">
  <h3 class="rn-subtitle">Bug Fixes &amp; Errata ({len(v["bug_fixes"])})</h3>
  <div class="SBorder"><table class="STable rn-fix-table" border="0" cellspacing="0" cellpadding="0">
    <thead><tr><th>Identifier</th><th>Description</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table></div>
</div>'''

        compat_pill = '<span class="badge-compat" title="Includes uvm_compat_pkg compatibility layer">uvm_compat_pkg</span>' if v["has_compat"] else ""

        sections_html.append(f'''<div class="CGroup rn-ver-section" id="doc-nav-{anchor_id}" data-doc-topic="doc-nav-{anchor_id}" data-anchor="{anchor_id}" data-ver="{vid_esc}">
  <div class="CTopic">
    <h2 class="CTitle"><a name="{anchor_id}" id="{anchor_id}">UVM {vid_esc}</a></h2>
    <div class="method-meta-bar">
      <span class="uvm-ver-badge-inline is-added">Kit {html.escape(v["kit_version"])}</span>
      <span class="badge-subclass">{len(v["bug_fixes"])} fixes</span>
      <span class="badge-deviation">{len(v["deviations"])} IEEE deviations</span>
      {compat_pill}
    </div>
    <div class="CBody">
      {v["scope_html"]}
      {devs_section}
      {notes_section}
      {fixes_section}
    </div>
  </div>
</div>''')

    body = f'''<div id="Content">
  <div class="CSection" id="doc-nav-main" data-doc-topic="doc-nav-main" data-anchor="Release_Notes_and_Deviations">
    <div class="CTopic" id="MainTopic">
      <h1 class="CTitle"><a name="Release_Notes_and_Deviations" id="Release_Notes_and_Deviations">UVM Release Notes &amp; IEEE 1800.2 Deviations</a></h1>
      <div class="CBody">
        <p>
          Consolidated release notes, Mantis errata tables (<strong>{total_fixes}</strong> fixes), and official
          Accellera implementation deviations from the IEEE 1800.2 standard (<strong>{total_devs}</strong> entries)
          extracted directly from <code>uvm-versions/*/README.md</code> and <code>DEVIATIONS.md</code>.
        </p>
        <div class="rn-toolbar">
          <div class="rn-ver-pills">{"".join(ver_pills)}</div>
          <div class="mig-filter-input-wrap">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
            <input type="search" id="rn-filter-input" class="mig-filter-input" placeholder="Filter by Mantis ID, IEEE section, symbol (e.g. uvm_packer, 4009)..." aria-label="Filter release notes">
          </div>
          <span class="mig-filter-count" id="rn-filter-count">Showing all {len(versions)} releases</span>
        </div>
      </div>
    </div>
  </div>
  {"".join(sections_html)}
  <div class="CGroup" id="doc-nav-upstream" data-doc-topic="doc-nav-upstream" data-anchor="Upstream_Resources">
    <div class="CTopic">
      <h2 class="CTitle"><a name="Upstream_Resources" id="Upstream_Resources">Upstream Bug Reporting &amp; Accellera Resources</a></h2>
      <div class="CBody">
        <p>
          From Accellera's <code>CONTRIBUTING.md</code> and <code>DEVELOPMENT.md</code>: functional bugs (behavior
          deviating from IEEE 1800.2 not already listed in <code>DEVIATIONS.md</code>) and efficiency bugs can be
          reported to the Accellera UVM Working Group by specifying: <strong>UVM Version</strong>,
          <strong>Platform / Compiler / Simulator / Flags</strong>, <strong>Description</strong>,
          <strong>Minimal Reproducer</strong>, and <strong>Compile/Runtime Messages</strong>.
        </p>
        <ul>
          <li><a href="https://forums.accellera.org/forum/43-uvm-ieee-18002-methodology-and-bcl-forum/" target="_blank" rel="noopener noreferrer">Accellera UVM (IEEE 1800.2) Community Forum</a></li>
          <li><a href="https://github.com/accellera-official/uvm-core/blob/main/CONTRIBUTING.md" target="_blank" rel="noopener noreferrer">CONTRIBUTING.md (accellera-official/uvm-core)</a></li>
          <li><a href="https://github.com/accellera-official/uvm-core/blob/main/DEVELOPMENT.md" target="_blank" rel="noopener noreferrer">DEVELOPMENT.md (accellera-official/uvm-core)</a></li>
        </ul>
      </div>
    </div>
  </div>
</div>
<script>
(function () {{
  const pills = document.querySelectorAll('.rn-ver-pill');
  const input = document.getElementById('rn-filter-input');
  const countEl = document.getElementById('rn-filter-count');
  const sections = document.querySelectorAll('.rn-ver-section');
  let activeVer = 'all';

  function applyFilter() {{
    const q = (input && input.value ? input.value : '').trim().toLowerCase();
    let visSections = 0;
    sections.forEach(function (sec) {{
      const sVer = sec.getAttribute('data-ver') || '';
      const verMatch = (activeVer === 'all' || sVer === activeVer);
      if (!verMatch) {{
        sec.style.display = 'none';
        return;
      }}
      let anyChildMatch = !q;
      sec.querySelectorAll('.rn-dev-card, .rn-fix-row').forEach(function (item) {{
        const hay = item.getAttribute('data-search') || item.textContent.toLowerCase();
        const ok = !q || hay.indexOf(q) !== -1;
        item.style.display = ok ? '' : 'none';
        if (ok) anyChildMatch = true;
      }});
      sec.style.display = anyChildMatch ? '' : 'none';
      if (anyChildMatch) visSections++;
    }});
    if (countEl) {{
      countEl.textContent = q
        ? ('Matching releases: ' + visSections + ' / ' + sections.length)
        : (activeVer === 'all' ? ('Showing all ' + sections.length + ' releases') : ('Showing UVM ' + activeVer));
    }}
  }}

  pills.forEach(function (p) {{
    p.addEventListener('click', function () {{
      pills.forEach(function (x) {{ x.classList.remove('active'); }});
      p.classList.add('active');
      activeVer = p.getAttribute('data-ver') || 'all';
      applyFilter();
    }});
  }});

  if (input) input.addEventListener('input', applyFilter);

  function selectFromHash() {{
    const h = (window.location.hash || '').replace(/^#/, '');
    if (h.startsWith('ver-')) {{
      const verPart = h.split('-dev-')[0].slice(4);
      const match = Array.from(pills).find(function (p) {{ return (p.getAttribute('data-ver') || '').replace(/[^a-zA-Z0-9_-]/g, '-') === verPart; }});
      if (input && input.value) input.value = '';
      if (match) match.click();
      const targetEl = document.getElementById(h);
      if (targetEl) {{
        const scrollTarget = function () {{
          targetEl.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
          targetEl.classList.add('doc-target-highlight');
          setTimeout(function () {{ targetEl.classList.remove('doc-target-highlight'); }}, 2400);
        }};
        requestAnimationFrame(function () {{ setTimeout(scrollTarget, 80); }});
      }}
    }}
  }}
  if (document.readyState === 'loading') {{
    document.addEventListener('DOMContentLoaded', selectFromHash);
  }} else {{
    selectFromHash();
  }}
  window.addEventListener('load', selectFromHash);
  window.addEventListener('hashchange', selectFromHash);
}})();
</script>'''

    breadcrumbs = (
        '<nav class="doc-breadcrumbs" aria-label="Breadcrumb navigation">'
        '<a href="index.html#/v/uvm-1.2/doc/overviews/intro-txt.html" class="doc-breadcrumb-item doc-breadcrumb-link doc-breadcrumb-home" data-doc-href="docs_view/overviews/intro-txt.html">Home</a>'
        '<span class="doc-breadcrumb-sep">/</span>'
        '<span class="doc-breadcrumb-item active">Release Notes &amp; Deviations</span>'
        '</nav>'
    )
    banner = (
        '<div class="doc-source-banner">'
        '<div class="banner-info">'
        '<svg class="banner-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>'
        '<span class="file-label">Release Docs</span>'
        '<span class="banner-desc">Accellera <code>README.md</code> &amp; <code>DEVIATIONS.md</code> (2017-0.9 &ndash; 2020-3.2)</span>'
        '</div>'
        '<a href="migration_guide.html" class="btn-view-source" data-doc-href="migration_guide.html">Migration Guide &rarr;</a>'
        '</div>'
    )
    html_doc = pbc.render_html_shell(
        title="UVM Release Notes & IEEE 1800.2 Deviations",
        body_content=body,
        root_rel="./",
        site_root_rel="./",
        version_root_rel="./",
        version_id="uvm-1.2",
        breadcrumbs_html=breadcrumbs,
        banner_html=banner,
        include_toc=True,
    )
    OUT_PATH.write_text(html_doc, encoding="utf-8", newline="\n")
    print(f"Generated {OUT_PATH} ({len(versions)} releases, {total_fixes} fixes, {total_devs} deviations).")
    return OUT_PATH


if __name__ == "__main__":
    generate_release_notes()
