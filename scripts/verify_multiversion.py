#!/usr/bin/env python3
"""
Verification suite for Unified Single-Doc Overlay multi-version UVM architecture.
Validates registry, unified docs_view/ overlay & ~33 new IEEE 1800.2 pages, all 10 src_view/ trees,
unified search/symbols with 10-bit vm masks, absence of obsolete versions/*/docs_view & versions/*/js,
cross-version AST diffs, interactive comparison/migration views, and unified RAG store with vm bitmasks.
"""

import json
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
REGISTRY_PATH = BASE_DIR / "config" / "uvm_versions.json"
MANIFEST_JS = BASE_DIR / "js" / "uvm_versions_manifest.js"
DIFFS_JSON = BASE_DIR / "data" / "version_diffs.json"
DIFFS_JS = BASE_DIR / "js" / "version_diffs.js"


def assert_cond(cond: bool, msg: str, failures: list[str]) -> None:
    if not cond:
        failures.append(msg)


def verify() -> int:
    failures: list[str] = []

    assert_cond(REGISTRY_PATH.is_file(), f"Missing {REGISTRY_PATH.relative_to(BASE_DIR)}", failures)
    if not REGISTRY_PATH.is_file():
        print(f"[FAIL] {failures[0]}", file=sys.stderr)
        return 1

    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    versions = registry.get("versions", [])
    version_ids = [v["id"] for v in versions]
    assert_cond(len(versions) == 10, f"Expected 10 versions in registry, got {len(versions)}", failures)
    assert_cond(registry.get("defaultVersion") == "uvm-1.2", "Expected defaultVersion == 'uvm-1.2'", failures)

    # 1. Manifest JS
    assert_cond(MANIFEST_JS.is_file() and MANIFEST_JS.stat().st_size > 200, "Missing js/uvm_versions_manifest.js", failures)
    if MANIFEST_JS.is_file():
        mtxt = MANIFEST_JS.read_text(encoding="utf-8")
        for vid in version_ids:
            assert_cond(f'"{vid}"' in mtxt, f"Version '{vid}' missing from js/uvm_versions_manifest.js", failures)

    # 2. Root unified assets & search/symbol/RAG stores
    for rel_file in (
        "js/search_data.js",
        "js/uvm_symbol_quick.js",
        "data/rag_chunks.json",
        "data/rag_graph.json",
        "data/rag_embeddings.bin",
    ):
        p = BASE_DIR / rel_file
        assert_cond(p.is_file() and p.stat().st_size > 0, f"[unified] Missing {rel_file}", failures)

    topics_dir = BASE_DIR / "js" / "doc_topics"
    topic_count = len(list(topics_dir.glob("*.js"))) if topics_dir.is_dir() else 0
    assert_cond(topic_count >= 50, f"[unified] Expected >= 50 doc_topics bundles, got {topic_count}", failures)

    docs_dir = BASE_DIR / "docs_view"
    docs_count = len(list(docs_dir.rglob("*.html"))) if docs_dir.is_dir() else 0
    assert_cond(docs_count >= 160, f"[unified] Expected >= 160 unified docs_view HTML files, got {docs_count}", failures)

    search_js = BASE_DIR / "js" / "search_data.js"
    if search_js.is_file():
        stxt = search_js.read_text(encoding="utf-8", errors="replace")
        for key in ('"versionBits"', '"sourceTreesByVer"', '"docToSrcByVer"', '"srcToDocByVer"', '"parentByVer"'):
            assert_cond(key in stxt, f"Unified js/search_data.js missing key {key}", failures)

    rag_chunks_path = BASE_DIR / "data" / "rag_chunks.json"
    if rag_chunks_path.is_file():
        try:
            chunks = json.loads(rag_chunks_path.read_text(encoding="utf-8"))
            assert_cond(isinstance(chunks, list) and len(chunks) > 1000, f"Unexpected rag_chunks count: {len(chunks) if isinstance(chunks, list) else type(chunks)}", failures)
            if isinstance(chunks, list) and chunks:
                assert_cond(all("vm" in c and isinstance(c["vm"], int) and c["vm"] > 0 for c in chunks[:50]), "RAG chunks missing positive integer 'vm' bitmask", failures)
                assert_cond(any((c.get("vm", 0) & 1) == 0 for c in chunks), "Expected at least some IEEE-only RAG chunks (vm & 1 == 0)", failures)
        except Exception as exc:
            failures.append(f"Failed to parse data/rag_chunks.json: {exc}")

    # 3. Per-version AST DB + src_view, and NO duplicate docs_view / js / rag stores under versions/*/
    for v in versions:
        vid = v["id"]
        out_root = BASE_DIR if v.get("outputRoot", ".") in (".", "") else (BASE_DIR / v["outputRoot"])
        rel_root = "." if out_root == BASE_DIR else v["outputRoot"]

        for rel_file in ("data/uvm_source_database.json", "data/uvm_source_database.js"):
            p = out_root / rel_file
            assert_cond(p.is_file() and p.stat().st_size > 0, f"[{vid}] Missing {rel_root}/{rel_file}", failures)

        src_dir = out_root / "src_view"
        src_count = len(list(src_dir.rglob("*.html"))) if src_dir.is_dir() else 0
        assert_cond(src_count >= 140, f"[{vid}] Expected >= 140 src_view HTML files, got {src_count}", failures)

        assert_cond(not (out_root / "docs_view").exists(), f"[{vid}] Obsolete {rel_root}/docs_view still exists", failures)
        assert_cond(not (out_root / "js").exists(), f"[{vid}] Obsolete {rel_root}/js still exists", failures)
        assert_cond(not (out_root / "data" / "rag_embeddings.bin").exists(), f"[{vid}] Obsolete {rel_root}/data/rag_embeddings.bin still exists", failures)

        base_src = src_dir / "base" / "uvm_object.svh.html"
        if base_src.is_file():
            btxt = base_src.read_text(encoding="utf-8", errors="replace")
            assert_cond('../../../../js/page_common.js' in btxt, f"[{vid}] src_view/base/uvm_object.svh.html missing site-root ../../../../js/page_common.js", failures)
            assert_cond('data-site-root="../../../../"' in btxt, f"[{vid}] src_view/base/uvm_object.svh.html missing data-site-root=../../../../", failures)
            assert_cond('"../../js/uvm_symbol_quick.js"' not in btxt, f"[{vid}] src_view/base/uvm_object.svh.html still references broken version-local ../../js/uvm_symbol_quick.js", failures)

        pkg_src = src_dir / "uvm_pkg.sv.html"
        if pkg_src.is_file():
            ptxt = pkg_src.read_text(encoding="utf-8", errors="replace")
            assert_cond('../../../js/page_common.js' in ptxt, f"[{vid}] src_view/uvm_pkg.sv.html missing site-root ../../../js/page_common.js", failures)
            assert_cond('data-site-root="../../../"' in ptxt, f"[{vid}] src_view/uvm_pkg.sv.html missing data-site-root=../../../", failures)
            assert_cond('"../js/uvm_symbol_quick.js"' not in ptxt, f"[{vid}] src_view/uvm_pkg.sv.html still references broken version-local ../js/uvm_symbol_quick.js", failures)

    # 4. Unified Single-Doc Overlay checks on docs_view/
    comp_doc = BASE_DIR / "docs_view" / "base" / "uvm_component-svh.html"
    assert_cond(comp_doc.is_file(), "Missing unified docs_view/base/uvm_component-svh.html", failures)
    if comp_doc.is_file():
        html_txt = comp_doc.read_text(encoding="utf-8", errors="replace")
        assert_cond('data-uvm-vm="' in html_txt, "Unified uvm_component-svh.html missing data-uvm-vm attributes", failures)
        assert_cond('data-uvm-sig-map=' in html_txt, "Unified uvm_component-svh.html missing data-uvm-sig-map attributes", failures)
        assert_cond('<svg' in html_txt.lower(), "Unified uvm_component-svh.html lost UVM 1.2 SVG diagram!", failures)
        assert_cond("js/doc_page.js" in html_txt, "Unified uvm_component-svh.html missing js/doc_page.js include", failures)

    policy_doc = BASE_DIR / "docs_view" / "base" / "uvm_policy-svh.html"
    assert_cond(policy_doc.is_file(), "Missing new IEEE 1800.2 unified page docs_view/base/uvm_policy-svh.html", failures)
    if policy_doc.is_file():
        ptxt = policy_doc.read_text(encoding="utf-8", errors="replace")
        assert_cond('data-page-vm="' in ptxt, "Unified uvm_policy-svh.html missing data-page-vm", failures)
        assert_cond("js/doc_page.js" in ptxt, "Unified uvm_policy-svh.html missing js/doc_page.js include", failures)

    # 5. Cross-version AST diffs
    assert_cond(DIFFS_JSON.is_file(), "Missing data/version_diffs.json", failures)
    assert_cond(DIFFS_JS.is_file() and DIFFS_JS.stat().st_size > 10000, "Missing js/version_diffs.js", failures)
    if DIFFS_JSON.is_file():
        diffs_data = json.loads(DIFFS_JSON.read_text(encoding="utf-8"))
        snaps = diffs_data.get("snapshots", {})
        for vid in version_ids:
            assert_cond(vid in snaps, f"Version '{vid}' missing from data/version_diffs.json snapshots", failures)
        assert_cond("uvm-1.2->2017-1.1" in diffs_data.get("highlights", {}), "Missing uvm-1.2->2017-1.1 highlight in version_diffs.json", failures)
        assert_cond("uvm-1.2->2020-3.2" in diffs_data.get("highlights", {}), "Missing uvm-1.2->2020-3.2 highlight in version_diffs.json", failures)

    # 6. Portal UI & Standalone Pages
    ui_checks = [
        ("index.html", [
            "id=\"version-switcher\"", "id=\"version-switcher-menu\"", "id=\"toggle-show-other-versions\"",
            "id=\"version-menu-other-versions-icon\"", "id=\"sidebar-other-versions\"",
            "id=\"modal-search-other-versions\"", "id=\"doc-other-versions-btn\"", "js/uvm_versions_manifest.js",
        ]),
        ("home.html", ["id=\"home-version-strip\"", "data-switch-version=\"2020-3.2\"", "data-action=\"compare\""]),
        ("compare_versions.html", ["id=\"cmp-from\"", "id=\"cmp-to\"", "id=\"cmp-tbody\"", "js/compare_versions.js"]),
        ("js/compare_versions.js", ["UVM_VERSION_DIFFS", "UVM_VERSIONS_MANIFEST"]),
        ("migration_guide.html", ["1800.2", "uvm_init", "mig-roadmap", "mig-checklist-card", "Inheritance_Changes", "Removed_Methods", "Macro_Changes", "mig-filter-input", "Compat_Package", "uvm_compat_packer", "IEEE_Deviations"]),
        ("release_notes.html", ["rn-ver-pill", "rn-filter-input", "Mantis #", "Deviations from IEEE 1800.2", "Upstream_Resources"]),
        ("docs_view/base/uvm_callback-svh.html", ["data-uvm-dev-map"]),
        ("uvm_database_explorer.html", ["id=\"db-version-select\"", "js/uvm_versions_manifest.js"]),
        ("js/app.js", [
            "updateOtherVersionsButtons", "getDocFileVmMap", "resolveIndexItemDocHref",
            "getAbsentVersionBadgeHtml", "isSidebarItemVisible",
            "renderAbsentVersionCardInFrame", "getAvailableVersionsForDoc",
            "getAvailableVersionsForSrc", "openHome",
        ]),
        ("js/doc_page.js", [
            "pageVmMask", "data-uvm-cls-inherited-hide", "data-uvm-details-hidden",
            "data-uvm-row-synced", "data-uvm-sgroup-hidden", "uvm-summary-ghost-pill",
        ]),
        ("scripts/build_docs.py", ["GLOBAL_DOC_ANCHOR_MAPS[rel_path]", "file_vm_map"]),
        ("css/style.css", [
            ".sidebar-other-versions-btn",
            ".file-tree-item.uvm-nav-absent-ghost",
            ".hierarchy-link.uvm-nav-absent-ghost",
            ".search-result-item.uvm-nav-absent-ghost",
        ]),
    ]
    for rel_path, tokens in ui_checks:
        p = BASE_DIR / rel_path
        assert_cond(p.is_file(), f"Missing {rel_path}", failures)
        if p.is_file():
            content = p.read_text(encoding="utf-8", errors="replace")
            for tok in tokens:
                assert_cond(tok in content, f"{rel_path} missing expected token '{tok}'", failures)

    # 7. Neutral Internal styling & sidebar eye button placement
    css_path = BASE_DIR / "css" / "style.css"
    if css_path.is_file():
        css_txt = css_path.read_text(encoding="utf-8", errors="replace")
        m_int = re.search(r"\.badge-internal\s*\{([^}]*)\}", css_txt)
        assert_cond(bool(m_int) and "--accent-amber" not in m_int.group(1), ".badge-internal must use neutral color (not --accent-amber)", failures)
        m_det = re.search(r"\.internal-details-section\s*\{([^}]*)\}", css_txt)
        assert_cond(bool(m_det) and "--accent-amber" not in m_det.group(1), ".internal-details-section must use neutral color (not --accent-amber)", failures)

    idx_path = BASE_DIR / "index.html"
    if idx_path.is_file():
        idx_txt = idx_path.read_text(encoding="utf-8", errors="replace")
        m_wrap = re.search(r'<div class="sidebar-input-wrapper">([\s\S]*?)</div>', idx_txt)
        assert_cond(bool(m_wrap) and "sidebar-other-versions" not in m_wrap.group(1), "#sidebar-other-versions must be outside .sidebar-input-wrapper to avoid overlap", failures)

    # 8. NaturalDocs NODOCS header stripping in uvm_prose_bridge
    sys.path.insert(0, str(BASE_DIR / "scripts"))
    import uvm_prose_bridge
    for raw_txt, expected in (
        ("Function -- NODOCS -- get()\nReturns the root.", "Returns the root."),
        ("CLASS -- NODOCS -- uvm_visitor_adapter #(STRUCTURE,uvm_visitor#(STRUCTURE))\nAdapter class.", "Adapter class."),
        ("Parameter --NODOCS-- `uvm_field_* macro flags\nFlags used.", "Flags used."),
    ):
        actual = uvm_prose_bridge._strip_nd_headers(raw_txt)
        assert_cond(actual == expected, f"_strip_nd_headers failed: got {actual!r}, expected {expected!r}", failures)

    rn_path = BASE_DIR / "release_notes.html"
    if rn_path.is_file():
        rn_txt = rn_path.read_text(encoding="utf-8", errors="replace")
        assert_cond("#doc-nav-item-" not in rn_txt and "#doc-nav-group-" not in rn_txt, "release_notes.html must use canonical class.element anchors instead of #doc-nav-item/group-*", failures)

    cb_path = BASE_DIR / "docs_view" / "base" / "uvm_callback-svh.html"
    if cb_path.is_file():
        cb_txt = cb_path.read_text(encoding="utf-8", errors="replace")
        assert_cond("#doc-nav-item-" not in cb_txt and "#doc-nav-group-" not in cb_txt, "docs_view/base/uvm_callback-svh.html must use canonical anchors instead of #doc-nav-item/group-*", failures)

    if search_js.is_file():
        sd_txt = search_js.read_text(encoding="utf-8", errors="replace")
        assert_cond("#doc-nav-item-" not in sd_txt and "#doc-nav-group-" not in sd_txt, "js/search_data.js must use canonical anchors instead of #doc-nav-item/group-*", failures)

    if failures:
        print(f"  [FAIL] {len(failures)} multi-version verification failure(s):", file=sys.stderr)
        for item in failures[:30]:
            print(f"    - {item}", file=sys.stderr)
        if len(failures) > 30:
            print(f"    ... and {len(failures) - 30} more.", file=sys.stderr)
        return 1

    print(f"  [PASS] Verified Unified Overlay across all {len(versions)} UVM releases (10 AST DBs/src_view, 1 unified docs_view/search/symbols/RAG, and UI).")
    return 0


if __name__ == "__main__":
    sys.exit(verify())
