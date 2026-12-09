#!/usr/bin/env python3
"""
verify_inherited_members.py
Automated verification for the Inherited Methods & Elements collapsible category:
- Ensures js/doc_topics/*.js bundles are extracted faithfully from parent docs_view/ HTML
- Ensures js/uvm_symbol_quick.js contains classParents & classDocMembers
- Validates MRO non-overridden resolution & oldest-to-newest ordering
- Validates coverage of both methods and non-method elements (variables, ports, types, params)
- Verifies js/page_common.js & css/style.css local (file://) compatibility and click routing
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
QUICK_JS = BASE_DIR / "js" / "uvm_symbol_quick.js"
TOPICS_DIR = BASE_DIR / "js" / "doc_topics"
PAGE_COMMON = BASE_DIR / "js" / "page_common.js"
DOC_PAGE = BASE_DIR / "js" / "doc_page.js"
CSS_PATH = BASE_DIR / "css" / "style.css"


def load_quick_symbols() -> dict:
    raw = QUICK_JS.read_text(encoding="utf-8")
    marker = "window.UVM_SYMBOLS = "
    assert marker in raw, "window.UVM_SYMBOLS missing in uvm_symbol_quick.js"
    return json.loads(raw.split(marker, 1)[1].rstrip().rstrip(";"))


def load_topic_bundle(cls_name: str) -> list:
    safe_name = re.sub(r"[^A-Za-z0-9_]", "_", cls_name)
    bundle_path = TOPICS_DIR / f"{safe_name}.js"
    assert bundle_path.exists(), f"Missing doc topic bundle: {bundle_path}"
    txt = bundle_path.read_text(encoding="utf-8")
    prefix = f"window.__registerUvmDocTopics({json.dumps(cls_name)},"
    assert prefix in txt, f"Bundle {bundle_path.name} missing JSONP registration call"
    json_part = txt.split(prefix, 1)[1].rsplit(");", 1)[0]
    return json.loads(json_part)


def compute_inherited_oldest_to_newest(cname: str, class_parents: dict, class_doc_members: dict):
    """Mirrors JS MRO deduplication + oldest-to-newest display ordering."""
    node = class_parents.get(cname)
    assert node and node.get("parent"), f"{cname} missing parent in classParents"

    ancestors_nearest = []
    curr = node["parent"]
    visited = {cname}
    while curr and curr not in visited:
        visited.add(curr)
        ancestors_nearest.append(curr)
        curr = (class_parents.get(curr) or {}).get("parent", "")

    own = {"new"} | {m["n"] for m in class_doc_members.get(cname, [])}
    seen = set(own)
    retained_by_anc = {}
    for anc in ancestors_nearest:
        kept = []
        for m in class_doc_members.get(anc, []):
            if m["n"] in seen:
                continue
            seen.add(m["n"])
            kept.append(m)
        if kept:
            retained_by_anc[anc] = kept

    oldest_first = [anc for anc in reversed(ancestors_nearest) if anc in retained_by_anc]
    ordered_items = []
    for anc in oldest_first:
        for m in retained_by_anc[anc]:
            ordered_items.append((anc, m["n"], m["k"]))
    return oldest_first, ordered_items


def test_bundles_and_quick_index():
    print("[1/4] Testing classParents, classDocMembers & js/doc_topics/ bundles...")
    data = load_quick_symbols()
    class_parents = data.get("classParents", {})
    class_doc_members = data.get("classDocMembers", {})

    assert len(class_parents) >= 300, f"Expected >=300 classes in classParents, got {len(class_parents)}"
    assert len(class_doc_members) >= 180, f"Expected >=180 documented classes in classDocMembers, got {len(class_doc_members)}"

    bundle_files = list(TOPICS_DIR.glob("*.js"))
    assert len(bundle_files) == len(class_doc_members), (
        f"Bundle count ({len(bundle_files)}) must match classDocMembers ({len(class_doc_members)})"
    )

    # Verify non-method elements + authentic HTML blocks in parent bundles
    obj_items = load_topic_bundle("uvm_object")
    obj_by_name = {it["n"]: it for it in obj_items}
    assert "use_uvm_seeding" in obj_by_name and obj_by_name["use_uvm_seeding"]["k"] == "variable"
    assert '<div class="CVariable"' in obj_by_name["use_uvm_seeding"]["h"]
    assert "__ROOT_REL__src_view/base/uvm_object.svh.html#L" in obj_by_name["use_uvm_seeding"]["h"]
    assert obj_by_name["use_uvm_seeding"]["s"].startswith("src_view/base/uvm_object.svh.html#L")

    comp_items = load_topic_bundle("uvm_component")
    comp_names = {it["n"]: it for it in comp_items}
    for req in ("build_phase", "run_phase", "print_config_matches", "print_enabled", "tr_database"):
        assert req in comp_names, f"uvm_component bundle missing {req}"
        assert 'class="src-code-link"' in comp_names[req]["h"], f"uvm_component.{req} missing src-code-link"

    drv_items = load_topic_bundle("uvm_driver")
    drv_names = {it["n"]: it for it in drv_items}
    assert "seq_item_port" in drv_names and drv_names["seq_item_port"]["k"] == "port"
    assert "rsp_port" in drv_names and drv_names["rsp_port"]["k"] == "port"

    # Zero fallback links pointing only to #L1 or parent class header line
    with open(BASE_DIR / "versions" / "uvm-1.2" / "data" / "uvm_source_database.json", encoding="utf-8") as df:
        classes_db = json.load(df).get("classes", {})
    fallback_src = []
    missing_doc = []
    for cname in class_doc_members:
        c_line = classes_db.get(cname, {}).get("start_line")
        for it in load_topic_bundle(cname):
            s = it.get("s", "")
            d = it.get("d", "")
            if not d or "#doc-nav-item-" not in d:
                missing_doc.append((cname, it["n"], d))
            if not s or s.endswith("#L1") or (c_line and s.endswith(f"#L{c_line}")):
                fallback_src.append((cname, it["n"], s, c_line))
    assert not missing_doc, f"Missing exact doc anchors: {missing_doc[:5]}"
    assert not fallback_src, f"Source links falling back to class header/#L1: {fallback_src[:5]}"
    print(f"  OK: {len(bundle_files)} bundles verified with exact source & doc links (0 class-only fallbacks).")
    return class_parents, class_doc_members


def test_mro_and_ordering(class_parents, class_doc_members):
    print("[2/4] Testing MRO deduplication & oldest-to-newest ordering...")
    # uvm_monitor inherits uvm_object -> uvm_report_object -> uvm_component
    ancestors_mon, items_mon = compute_inherited_oldest_to_newest("uvm_monitor", class_parents, class_doc_members)
    assert ancestors_mon == ["uvm_object", "uvm_report_object", "uvm_component"], f"Unexpected order: {ancestors_mon}"
    names_mon = [n for _, n, _ in items_mon]
    assert len(names_mon) == len(set(names_mon)), "Duplicate inherited members detected on uvm_monitor!"
    assert "new" not in names_mon, "Overridden new() must not appear in uvm_monitor inherited list"
    for expected in ("use_uvm_seeding", "print", "uvm_report_info", "build_phase", "print_enabled", "tr_database"):
        assert expected in names_mon, f"uvm_monitor missing inherited member {expected}"
    assert names_mon.index("use_uvm_seeding") < names_mon.index("uvm_report_info") < names_mon.index("build_phase"), (
        "Oldest ancestor items (uvm_object) must appear before uvm_report_object and uvm_component!"
    )

    # uvm_sequence inherits uvm_object -> uvm_transaction -> uvm_sequence_item -> uvm_sequence_base
    anc_seq, items_seq = compute_inherited_oldest_to_newest("uvm_sequence", class_parents, class_doc_members)
    assert anc_seq == ["uvm_object", "uvm_transaction", "uvm_sequence_item", "uvm_sequence_base"], (
        f"Unexpected sequence ancestors: {anc_seq}"
    )
    seq_names = [n for _, n, _ in items_seq]
    assert "do_not_randomize" in seq_names, "uvm_sequence missing inherited variable do_not_randomize"
    assert "start" in seq_names and "print" in seq_names
    assert seq_names.index("print") < seq_names.index("do_not_randomize"), (
        "uvm_object members must appear before uvm_sequence_base members!"
    )

    # uvm_driver inherits uvm_object -> uvm_report_object -> uvm_component (and excludes its own new)
    anc_drv, items_drv = compute_inherited_oldest_to_newest("uvm_driver", class_parents, class_doc_members)
    assert anc_drv == ["uvm_object", "uvm_report_object", "uvm_component"]
    drv_names = [n for _, n, _ in items_drv]
    assert "new" not in drv_names
    assert "build_phase" in drv_names and "use_uvm_seeding" in drv_names

    print(f"  OK: uvm_monitor resolves {len(items_mon)} unique inherited items cleanly ({' -> '.join(ancestors_mon)}).")


def test_client_controller():
    print("[3/4] Testing js/doc_page.js & js/page_common.js dropdown category & file:// support...")
    js = DOC_PAGE.read_text(encoding="utf-8") + "\n" + PAGE_COMMON.read_text(encoding="utf-8")
    assert "querySelectorAll('.class-hierarchy-widget[data-cname]')" in js, "Missing multi-class iteration"
    assert "window.__registerUvmDocTopics" in js, "Missing JSONP bundle loader for file://"
    assert "loadUvmDocTopics" in js, "Missing dynamic script loader"
    assert "ancestorsOldestFirst" in js, "Missing oldest-to-newest ordering"
    assert "inherited-unified-list" in js, "Missing unified list container"
    assert "inherited-filter-input" not in js, "Filter bar should not be rendered per user specification"
    assert "inherited-ancestor-group" not in js, "Parent sub-sections should not be rendered per user specification"
    assert ".slice(0, 30)" not in js, "Arbitrary 30-item truncation should be removed"

    # Verify cross-doc & source routing inside initInheritedMethodsExplorer / initLinks
    fn_start = js.find("function initInheritedMethodsExplorer()")
    fn_end = js.find("// UVM Symbol Resolution")
    fn_body = js[fn_start:fn_end]
    assert "window.parent.UVM_DATA" not in fn_body, "initInheritedMethodsExplorer must not depend on window.parent.UVM_DATA"
    assert "item.d || ancDocRaw" in fn_body, "Origin badge must point to exact item definition item.d, not class alone"
    assert "anc + '::' + item.n" in fn_body, "Origin badge should display exact class::member label"
    assert "inherited-src-badge" not in fn_body, "Redundant .sv/.svh filename badge should not be rendered"
    assert "data-doc-href" in js, "Cross-doc routing attribute missing in initLinks"
    print("  OK: Client controller verified.")


def test_css():
    print("[4/4] Testing css/style.css styles...")
    css = CSS_PATH.read_text(encoding="utf-8")
    for sel in (".inherited-unified-list", ".inherited-topic-entry", ".inherited-origin-badge", ".doc-toc-link.uvm-nav-absent-ghost"):
        assert sel in css, f"Missing CSS rule {sel}"
    print("  OK: CSS rules verified.")


def find_node_binary() -> str | None:
    node_bin = shutil.which("node")
    if node_bin:
        return node_bin
    for cand in (
        Path(r"C:\Program Files\nodejs\node.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "nodejs" / "node.exe",
        Path(os.environ.get("NVM_SYMLINK", "")) / "node.exe",
    ):
        if cand.is_file():
            return str(cand)
    return None


def test_search_inherited_and_param_routing():
    print("[5/5] Testing DOM inherited expansion & parameterized class routing...")
    js_pc = PAGE_COMMON.read_text(encoding="utf-8")
    assert "isTocLinkEl" in js_pc, "findDocTargetElement must exclude #doc-toc-sidebar/.doc-toc-link"
    assert "stripTypeParams" in js_pc, "page_common.js must strip nested #(...) parameters"
    assert "return '../'.repeat(parts.length + extra);" in js_pc, "getSiteRootRel off-by-one regression"
    assert "processedSummaries" in js_pc, "initTOC must deduplicate Summary entries across multi-class pages"
    assert "_uvmTocHashHandlersBound" in js_pc, "initTOC must guard hashchange/load listeners across rebuilds"
    assert "lastVisibleItem" in js_pc, "updateScrollSpy must handle bottom-of-page activation"
    assert "syncUrlAndParentDocNav" in js_pc, "TOC clicks (including inherited items) must sync URL and parent"

    node_bin = find_node_binary()
    if not node_bin:
        print("  [WARN] Node.js (`node`) not found; skipping Node DOM routing verification.")
        return

    node_script = r"""
const fs = require('fs');
const vm = require('vm');
const path = require('path');

function parseHtmlInto(parent, html) {
  parent.children = [];
  const stack = [parent];
  const voidTags = new Set(['br','hr','img','input','meta','link']);
  const tagRe = /<!--[\s\S]*?-->|<(\/?)([a-zA-Z0-9_-]+)([^>]*)>|([^<]+)/g;
  let m;
  while ((m = tagRe.exec(html)) !== null) {
    const cur = stack[stack.length - 1];
    if (m[4]) { cur.textContent += m[4]; continue; }
    if (!m[2]) continue;
    const isClose = m[1] === '/';
    const tag = m[2].toLowerCase();
    if (isClose) { for (let i = stack.length - 1; i >= 1; i--) { if (stack[i].tagName.toLowerCase() === tag) { stack.length = i; break; } } continue; }
    const attrStr = m[3] || '';
    const selfClose = attrStr.endsWith('/') || voidTags.has(tag);
    const attrs = {};
    const attrRe = /([a-zA-Z0-9_:-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>/]+)))?/g;
    let am;
    while ((am = attrRe.exec(attrStr)) !== null) {
      if (am[1] === '/') continue;
      attrs[am[1]] = am[2] !== undefined ? am[2] : (am[3] !== undefined ? am[3] : (am[4] !== undefined ? am[4] : ''));
    }
    const node = makeEl(tag, attrs);
    cur.appendChild(node);
    if (!selfClose) stack.push(node);
  }
}
function docOrderList(root) { const list = []; function w(n) { list.push(n); for (const c of (n.children || [])) w(c); } w(root); return list; }
function makeEl(tag, attrs = {}) {
  let _inner = '';
  const el = {
    tagName: tag.toUpperCase(), nodeType: 1, attributes: { ...attrs }, children: [],
    parentNode: null, parentElement: null, style: { setProperty() {}, removeProperty() {} }, dataset: {}, _listeners: {}, textContent: '',
    offsetParent: {}, scrollHeight: 1000, clientHeight: 500, scrollTop: 0,
    get innerHTML() { return _inner; }, set innerHTML(v) { _inner = String(v); parseHtmlInto(this, _inner); },
    get id() { return this.attributes.id || ''; }, set id(v) { this.attributes.id = v; },
    get className() { return this.attributes.class || ''; }, set className(v) { this.attributes.class = v; },
    classList: {
      add(...cs) { const cur = new Set((el.attributes.class || '').split(/\s+/).filter(Boolean)); cs.forEach(c => cur.add(c)); el.attributes.class = [...cur].join(' '); },
      remove(...cs) { const cur = new Set((el.attributes.class || '').split(/\s+/).filter(Boolean)); cs.forEach(c => cur.delete(c)); el.attributes.class = [...cur].join(' '); },
      contains(c) { return (el.attributes.class || '').split(/\s+/).includes(c); },
      toggle(c, force) { const has = this.contains(c); const want = force !== undefined ? !!force : !has; if (want) this.add(c); else this.remove(c); return want; }
    },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attributes, k) ? this.attributes[k] : null; },
    setAttribute(k, v) { this.attributes[k] = String(v); },
    hasAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attributes, k); },
    removeAttribute(k) { delete this.attributes[k]; },
    addEventListener(ev, fn) { (this._listeners[ev] ||= []).push(fn); },
    removeEventListener(ev, fn) { if (this._listeners[ev]) this._listeners[ev] = this._listeners[ev].filter(f => f !== fn); },
    matches() { return false; },
    compareDocumentPosition(other) { let root = el; while (root.parentNode) root = root.parentNode; const ord = docOrderList(root); return ord.indexOf(other) > ord.indexOf(el) ? 4 : 2; },
    remove() { if (el.parentNode) { el.parentNode.children = el.parentNode.children.filter(c => c !== el); el.parentNode = null; el.parentElement = null; } },
    cloneNode(deep) { const c = makeEl(el.tagName, el.attributes); c.textContent = el.textContent; if (deep) el.children.forEach(ch => c.appendChild(ch.cloneNode(true))); return c; },
    appendChild(child) {
      if (child.nodeType === 3) { el.textContent += child.textContent; return child; }
      child.parentNode = el; child.parentElement = el; el.children.push(child);
      if (child.tagName === 'SCRIPT' && child.src && el._ctx) {
        const rel = child.src.replace(/^(\.\.\/)+/, '');
        if (fs.existsSync(rel)) setTimeout(() => vm.runInNewContext(fs.readFileSync(rel, 'utf8'), el._ctx), 5);
        else if (child.onerror) setTimeout(() => child.onerror(), 5);
      }
      return child;
    },
    insertBefore(newNode, refNode) { newNode.parentNode = el; newNode.parentElement = el; const idx = el.children.indexOf(refNode); if (idx === -1) el.children.push(newNode); else el.children.splice(idx, 0, newNode); return newNode; },
    get nextSibling() { if (!this.parentNode) return null; const idx = this.parentNode.children.indexOf(this); return idx >= 0 ? (this.parentNode.children[idx + 1] || null) : null; },
    get nextElementSibling() { return this.nextSibling; },
    closest(sel) { let cur = this; while (cur) { if (matchesSel(cur, sel)) return cur; cur = cur.parentElement; } return null; },
    querySelectorAll(sel) { const res = []; function walk(n) { for (const c of (n.children || [])) { if (matchesSel(c, sel)) res.push(c); walk(c); } } walk(this); return res; },
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; },
    getBoundingClientRect() { return { top: 200, bottom: 240, height: 40, left: 0, right: 500 }; }
  };
  if (attrs.style) attrs.style.split(';').forEach(p => { const [k, v] = p.split(':'); if (k && v) el.style[k.trim()] = v.trim(); });
  return el;
}
function matchesOne(el, sel) {
  sel = sel.trim(); if (!sel || sel === '*') return true;
  let rest = sel; const tagM = rest.match(/^([a-zA-Z0-9_-]+)/);
  if (tagM) { if (el.tagName.toLowerCase() !== tagM[1].toLowerCase()) return false; rest = rest.slice(tagM[0].length); }
  while (rest.length) {
    if (rest.startsWith('.')) { const cm = rest.match(/^\.([a-zA-Z0-9_-]+)/); if (!cm || !el.classList.contains(cm[1])) return false; rest = rest.slice(cm[0].length); }
    else if (rest.startsWith('#')) { const im = rest.match(/^#([^\s.[:]+)/); if (!im || el.id !== im[1]) return false; rest = rest.slice(im[0].length); }
    else if (rest.startsWith('[')) {
      const am = rest.match(/^\[([^=\]^$*]+)(=|\$=|\*=)?(?:"([^"]*)"|'([^']*)')?\]/);
      if (!am) return false;
      const val = el.getAttribute(am[1]), expected = am[3] !== undefined ? am[3] : am[4];
      if (am[2] === '=' && val !== expected) return false;
      if (am[2] === '$=' && (!val || !val.endsWith(expected))) return false;
      if (am[2] === '*=' && (!val || !val.includes(expected))) return false;
      if (!am[2] && val === null) return false;
      rest = rest.slice(am[0].length);
    } else if (rest.startsWith(':not(')) { const end = rest.indexOf(')'); if (end === -1) break; if (matchesOne(el, rest.slice(5, end))) return false; rest = rest.slice(end + 1); }
    else break;
  }
  return true;
}
function matchesSel(el, sel) {
  return sel.split(',').some(part => {
    const parts = part.trim().split(/\s+/).filter(Boolean); if (!parts.length) return false;
    if (parts[0] === ':scope' || parts[0] === '>') parts.shift();
    if (!matchesOne(el, parts[parts.length - 1])) return false;
    if (parts.length === 1) return true;
    let cur = el.parentElement;
    for (let i = parts.length - 2; i >= 0; i--) { if (parts[i] === '>') continue; while (cur && !matchesOne(cur, parts[i])) cur = cur.parentElement; if (!cur) return false; cur = cur.parentElement; }
    return true;
  });
}

const symCtx = { window: {} };
vm.runInNewContext(fs.readFileSync('js/uvm_symbol_quick.js', 'utf8'), symCtx);
const pcSrc = fs.readFileSync('js/page_common.js', 'utf8');
const dpSrc = fs.readFileSync('js/doc_page.js', 'utf8');

function runCase(file, hash, postAnchor, expectedSecId, expectedMember) {
  return new Promise((resolve, reject) => {
    const body = makeEl('body');
    parseHtmlInto(body, fs.readFileSync(file, 'utf8').match(/<body[^>]*>([\s\S]*?)<\/body>/i)[1]);
    const head = makeEl('head');
    const doc = {
      documentElement: makeEl('html', { 'data-uvm-version': 'uvm-1.2' }), body, head, readyState: 'complete',
      createElement: t => makeEl(t), createTextNode: t => ({ nodeType: 3, textContent: t }),
      getElementById: id => body.querySelectorAll('*').find(e => e.id === id) || null,
      querySelectorAll: s => body.querySelectorAll(s), querySelector: s => body.querySelector(s),
      createTreeWalker: () => ({ nextNode: () => null }),
      addEventListener() {}, removeEventListener() {}
    };
    const winListeners = {};
    const win = {
      document: doc, location: { pathname: '/' + file, hash: hash ? '#' + hash : '', search: '', href: 'http://localhost/' + file + (hash ? '#' + hash : '') },
      UVM_SYMBOLS: symCtx.window.UVM_SYMBOLS, innerWidth: 1400, innerHeight: 900, pageYOffset: 0,
      CSS: { escape: s => s },
      addEventListener: (ev, fn) => (winListeners[ev] ||= []).push(fn),
      removeEventListener: (ev, fn) => { if (winListeners[ev]) winListeners[ev] = winListeners[ev].filter(f => f !== fn); },
      postMessage: d => (winListeners.message || []).forEach(fn => fn({ data: d, source: win })),
      scrollTo: () => {}, requestAnimationFrame: fn => fn(), setTimeout, clearTimeout,
      localStorage: { getItem: () => null, setItem: () => {} }, matchMedia: () => ({ matches: false }), history: { replaceState() {}, pushState() {} }
    };
    win.window = win; win.parent = win;
    const ctx = { window: win, document: doc, navigator: {}, location: win.location, Node: { DOCUMENT_POSITION_FOLLOWING: 4 }, NodeFilter: { SHOW_TEXT: 4 }, CSS: win.CSS, setTimeout, clearTimeout, requestAnimationFrame: win.requestAnimationFrame, console, Promise, Map, Set, Array, Object, String, Number, Boolean, Math, JSON, URLSearchParams, decodeURIComponent, encodeURIComponent, parseInt, isNaN };
    head._ctx = ctx;
    vm.runInNewContext(pcSrc, ctx);
    vm.runInNewContext(dpSrc, ctx);
    if (postAnchor) win.postMessage({ type: 'scrollToSection', anchor: postAnchor, id: postAnchor, navToken: 1 });
    setTimeout(() => {
      const secs = doc.querySelectorAll('.inherited-methods-section');
      const expanded = secs.filter(s => s.classList.contains('is-expanded')).map(s => s.id);
      const hasEntry = !!doc.querySelector('.inherited-topic-entry[data-member-name="' + expectedMember + '"]');
      if (!expanded.includes(expectedSecId) || !hasEntry) {
        reject(new Error(`Failed ${file} (${postAnchor || hash}): expected ${expectedSecId} & ${expectedMember}, got expanded=${JSON.stringify(expanded)}, hasEntry=${hasEntry}`));
        return;
      }
      resolve();
    }, 300);
  });
}

(async () => {
  await runCase('docs_view/comps/uvm_driver-svh.html', 'uvm_driver.get_name', null, 'doc-nav-inherited-uvm_driver', 'get_name');
  await runCase('docs_view/comps/uvm_driver-svh.html', 'uvm_driver#(REQ,RSP).get_name', null, 'doc-nav-inherited-uvm_driver', 'get_name');
  await runCase('docs_view/comps/uvm_driver-svh.html', '', 'uvm_driver.get_name', 'doc-nav-inherited-uvm_driver', 'get_name');
  await runCase('docs_view/comps/uvm_driver-svh.html', '', 'uvm_driver#(REQ,RSP).get_name', 'doc-nav-inherited-uvm_driver', 'get_name');
  await runCase('docs_view/base/uvm_callback-svh.html', 'uvm_callbacks.get_name', null, 'doc-nav-inherited-uvm_callbacks', 'get_name');
  await runCase('docs_view/base/uvm_callback-svh.html', 'uvm_callbacks#(T,CB).get_name', null, 'doc-nav-inherited-uvm_callbacks', 'get_name');
  await runCase('docs_view/base/uvm_callback-svh.html', '', 'uvm_callbacks.get_name', 'doc-nav-inherited-uvm_callbacks', 'get_name');
  await runCase('docs_view/base/uvm_callback-svh.html', '', 'uvm_callbacks#(T,CB).get_name', 'doc-nav-inherited-uvm_callbacks', 'get_name');
  await runCase('docs_view/tlm1/uvm_exports-svh.html', 'uvm_put_export.connect', null, 'doc-nav-inherited-uvm_blocking_master_export', 'connect');
  console.log('DOM_ROUTING_OK: 9/9');
})().catch(err => { console.error(err); process.exit(1); });
"""
    res = subprocess.run([node_bin, "-"], input=node_script, text=True, capture_output=True, cwd=str(BASE_DIR), timeout=60)
    assert res.returncode == 0, f"Node DOM routing test failed:\n{res.stdout}\n{res.stderr}"
    assert "DOM_ROUTING_OK: 9/9" in res.stdout, f"Unexpected Node output:\n{res.stdout}"
    print("  OK: 9/9 inherited & parameterized DOM search-routing cases passed.")


if __name__ == "__main__":
    print("=" * 60)
    print("  Running Inherited Methods & Elements Verification")
    print("=" * 60)
    cp, cdm = test_bundles_and_quick_index()
    test_mro_and_ordering(cp, cdm)
    test_client_controller()
    test_css()
    test_search_inherited_and_param_routing()
    print("=" * 60)
    print("  ALL INHERITED DOC VERIFICATIONS PASSED!")
    print("=" * 60)
