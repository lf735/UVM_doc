#!/usr/bin/env python3
"""
verify_code_editor_tools.py
Automated verification for code viewer IDE tools in UVM 1.2 Documentation.
Checks:
- Script inclusions (uvm_symbol_quick.js, page_common.js)
- DOM widgets (find widget, quick info, monaco pane)
- Action buttons (find, wrap, monaco)
- CSS styles for editor tools
- Symbol dictionary integrity
"""

import os
import re
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = BASE_DIR / "src_view"
UVM12_SRC_DIR = BASE_DIR / "versions" / "uvm-1.2" / "src_view"
EX_DIR = BASE_DIR / "examples_view"
JS_DIR = BASE_DIR / "js"
CSS_PATH = BASE_DIR / "css" / "style.css"


def test_quick_symbols():
    print("[1/7] Testing uvm_symbol_quick.js...")
    sym_file = JS_DIR / "uvm_symbol_quick.js"
    assert sym_file.exists(), "uvm_symbol_quick.js does not exist!"
    content = sym_file.read_text(encoding="utf-8")
    assert "window.UVM_SYMBOLS = {" in content, "Missing window.UVM_SYMBOLS declaration"
    json_str = content.replace("// UVM 1.2 Quick Symbol Index - Auto-generated\nwindow.UVM_SYMBOLS = ", "").strip().rstrip(";")
    data = json.loads(json_str)
    assert "classes" in data, "Missing classes in symbols"
    assert "macros" in data, "Missing macros in symbols"
    assert "methods" in data, "Missing methods in symbols"
    assert len(data["classes"]) >= 300, f"Expected >= 300 classes, found {len(data['classes'])}"
    assert len(data["macros"]) >= 700, f"Expected >= 700 macros, found {len(data['macros'])}"
    assert "uvm_component" in data["classes"], "uvm_component missing in classes"
    assert "uvm_info" in data["macros"], "uvm_info missing in macros"
    print(f"  OK: {len(data['classes'])} classes, {len(data['macros'])} macros, {len(data['methods'])} methods indexed.")


def test_css_styles():
    print("[2/7] Testing CSS styles for editor tools...")
    assert CSS_PATH.exists(), "style.css does not exist!"
    css = CSS_PATH.read_text(encoding="utf-8")
    required_selectors = [
        "#monaco-editor-pane",
        ".monaco-fallback-pre",
        ".monaco-active-line-highlight",
        ".code-wrap-active"
    ]
    for sel in required_selectors:
        assert sel in css, f"Missing CSS selector: {sel}"
    print("  OK: All editor tool CSS classes present.")


def test_js_controllers():
    print("[3/7] Testing js/code_studio.js & js/page_common.js controllers...")
    js_path = JS_DIR / "code_studio.js"
    assert js_path.exists(), "code_studio.js does not exist!"
    js = js_path.read_text(encoding="utf-8")
    assert ("initCodeFindWidget" in js or "initMonacoFindTrigger" in js), "Missing Find controller in code_studio.js"
    assert "initMonacoLoader" in js, "Missing initMonacoLoader in code_studio.js"
    assert "registerUvmSystemVerilogLanguage" in js, "Missing registerUvmSystemVerilogLanguage in code_studio.js"
    assert "defineUvmMonacoThemes" in js, "Missing defineUvmMonacoThemes in code_studio.js"
    assert "initCodeEditorShortcuts" in js, "Missing initCodeEditorShortcuts in code_studio.js"
    print("  OK: All JavaScript controllers present in code_studio.js.")


def test_source_views():
    print("[4/7] Testing src_view/*.html pages...")
    uvm_src_files = list(UVM12_SRC_DIR.glob("**/*.html")) if UVM12_SRC_DIR.is_dir() else []
    src_files = list(SRC_DIR.glob("**/*.html"))
    ex_src_files = [f for f in src_files if "examples" in f.relative_to(SRC_DIR).parts]
    tut_src_files = [f for f in src_files if "tutorial" in f.relative_to(SRC_DIR).parts]
    src_files = uvm_src_files + ex_src_files + tut_src_files
    assert len(uvm_src_files) == 155, f"Expected 155 UVM library source views, found {len(uvm_src_files)}"
    assert len(ex_src_files) >= 200, f"Expected example source views under src_view/examples/, found {len(ex_src_files)}"
    assert len(tut_src_files) >= 1, f"Expected tutorial source views under src_view/tutorial/, found {len(tut_src_files)}"
    checked = 0
    for f in src_files:
        content = f.read_text(encoding="utf-8")
        assert "data-site-root=" in content, f"{f.name} missing data-site-root attribute"
        assert "js/page_common.js" in content, f"{f.name} missing page_common.js"
        assert "js/code_studio.js" in content, f"{f.name} missing code_studio.js"
        assert 'id="monaco-editor-pane"' in content, f"{f.name} missing #monaco-editor-pane"
        assert 'id="code-find-widget"' in content, f"{f.name} missing #code-find-widget"
        assert 'id="code-quick-info"' in content, f"{f.name} missing #code-quick-info"
        assert 'id="btn-toggle-find"' in content, f"{f.name} missing #btn-toggle-find"
        assert 'id="btn-toggle-wrap"' in content, f"{f.name} missing #btn-toggle-wrap"
        assert 'id="btn-toggle-monaco"' in content, f"{f.name} missing #btn-toggle-monaco"
        assert 'class="sv-code-table"' in content, f"{f.name} missing .sv-code-table"
        checked += 1
    print(f"  OK: All {checked} source views verified.")


def test_example_studios():
    print("[5/7] Testing examples_view/*/*.html studios...")
    ex_files = list(EX_DIR.glob("**/*.html"))
    assert len(ex_files) == 39, f"Expected 39 example studios, found {len(ex_files)}"
    checked = 0
    for f in ex_files:
        content = f.read_text(encoding="utf-8")
        assert "data-site-root=" in content, f"{f.name} missing data-site-root attribute"
        assert "js/page_common.js" in content, f"{f.name} missing page_common.js"
        assert "js/code_studio.js" in content, f"{f.name} missing code_studio.js"
        assert 'id="monaco-editor-pane"' in content, f"{f.name} missing #monaco-editor-pane"
        assert 'id="code-find-widget"' in content, f"{f.name} missing #code-find-widget"
        assert 'id="code-quick-info"' in content, f"{f.name} missing #code-quick-info"
        assert 'id="btn-toggle-find"' in content, f"{f.name} missing #btn-toggle-find"
        assert 'id="btn-toggle-wrap"' in content, f"{f.name} missing #btn-toggle-wrap"
        assert 'id="btn-toggle-monaco"' in content, f"{f.name} missing #btn-toggle-monaco"
        assert 'class="sv-code-table"' in content, f"{f.name} missing .sv-code-table"
        checked += 1
    print(f"  OK: All {checked} example studios verified.")


def test_clickable_uvm_symbols_integration():
    print("[6/7] Testing enriched clickable UVM symbols & disambiguation assets...")
    quick_js = (JS_DIR / "uvm_symbol_quick.js").read_text(encoding="utf-8")
    for key in ('"constants":', '"types":', '"vars":', '"doc_url":', '"classFields":'):
        assert key in quick_js, f"uvm_symbol_quick.js missing {key}"

    combined_js = (JS_DIR / "page_common.js").read_text(encoding="utf-8") + "\n" + (JS_DIR / "code_studio.js").read_text(encoding="utf-8")
    for sym_token in ("lookupUvmSymbol", "sym-disambig-popover", "openUvmDocFromMonaco", "openUvmDefFromMonaco"):
        assert sym_token in combined_js, f"page_common.js/code_studio.js missing {sym_token}"

    app_js = (JS_DIR / "app.js").read_text(encoding="utf-8")
    assert "ownerClass" in app_js, "app.js openDocView missing ownerClass support"

    css_text = CSS_PATH.read_text(encoding="utf-8")
    assert ".sym-disambig-popover" in css_text, "style.css missing .sym-disambig-popover"
    print("  OK: Enriched clickable UVM symbols and disambiguation popover verified.")


def test_monaco_and_symbol_anchor_regressions():
    print("[7/7] Testing Monaco integration & symbol doc-anchor regressions...")
    sym_file = JS_DIR / "uvm_symbol_quick.js"
    raw = sym_file.read_text(encoding="utf-8")
    json_str = raw.split("window.UVM_SYMBOLS = ", 1)[1].strip().rstrip(";")
    data = json.loads(json_str)

    missing_anchors = [
        (mname, entry.get("class"))
        for mname, mlist in data.get("methods", {}).items()
        for entry in mlist
        if "#" not in (entry.get("doc_url") or "")
    ]
    assert not missing_anchors, f"Found {len(missing_anchors)} method entries without #anchor: {missing_anchors[:5]}"

    new_entries = data.get("methods", {}).get("new", [])
    assert not any(e.get("class") == "Global" for e in new_entries), (
        "SV constructor 'new' must not be indexed under Global"
    )

    code_studio = (JS_DIR / "code_studio.js").read_text(encoding="utf-8")
    assert "id: 'uvm-systemverilog'" in code_studio, "Monaco must use dedicated 'uvm-systemverilog' language ID"
    assert "['class', 'endclass']" not in code_studio, (
        "Monaco brackets config must not include ['class', 'endclass'] (breaks typedef class)"
    )
    assert "...Object.keys(syms.methods || {})" not in code_studio, (
        "Monarch uvmMethodsSet must not include all syms.methods keys (pollutes local variables)"
    )
    assert "bracketPairColorization: { enabled: false }" in code_studio, (
        "Monaco bracketPairColorization must stay disabled for color parity"
    )
    assert "uvm.openDoc" in code_studio and "uvm.openSource" in code_studio, (
        "Monaco hover/action commands uvm.openDoc and uvm.openSource missing"
    )
    page_common_txt = (JS_DIR / "page_common.js").read_text(encoding="utf-8")
    combined_txt = page_common_txt + "\n" + code_studio
    assert "SV_NATIVE_METHODS_JS" in combined_txt and "isMonacoTokenIgnoredAt" in combined_txt, (
        "False-positive guards missing in page_common.js/code_studio.js"
    )
    assert "comment.tag', '@pop'" in code_studio, (
        "Monarch comment_line must pop on end-of-line rules so comments never bleed"
    )

    css_text = CSS_PATH.read_text(encoding="utf-8")
    assert ".monaco-active-line-highlight" in css_text, "style.css missing .monaco-active-line-highlight"
    print("  OK: Monaco integration, Monarch grammar guards, and 100% anchored method doc URLs verified.")


if __name__ == "__main__":
    print("=" * 60)
    print("  Running Verification for Code Editor Tools")
    print("=" * 60)
    test_quick_symbols()
    test_css_styles()
    test_js_controllers()
    test_source_views()
    test_example_studios()
    test_clickable_uvm_symbols_integration()
    test_monaco_and_symbol_anchor_regressions()
    print("=" * 60)
    print("  ALL VERIFICATIONS PASSED SUCCESSFULLY!")
    print("=" * 60)
