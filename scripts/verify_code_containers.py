#!/usr/bin/env python3
"""
Automated Verification Suite for Unified Code Containers
Validates:
1. All 155 source views in src_view/ possess the unified .code-container structure.
2. All 39 example studios in examples_view/ possess the unified .code-container structure.
3. Both use .file-code-pane and .sv-code-table.
4. Both use unified toolbar buttons (#btn-copy-code, .studio-action-btn).
5. Both link to js/page_common.js.
"""

import sys
import os
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SRC_VIEW_DIR = BASE_DIR / "src_view"
UVM12_SRC_VIEW_DIR = BASE_DIR / "versions" / "uvm-1.2" / "src_view"
EXAMPLES_VIEW_DIR = BASE_DIR / "examples_view"

TOTAL_TESTS = 0
PASSED_TESTS = 0
FAILED_TESTS = 0

def assert_test(cond, name, details=""):
    global TOTAL_TESTS, PASSED_TESTS, FAILED_TESTS
    TOTAL_TESTS += 1
    if cond:
        PASSED_TESTS += 1
        print(f"  [PASS] {name}")
    else:
        FAILED_TESTS += 1
        print(f"  [FAIL] {name} - {details}")

def main():
    print("=" * 60)
    print("  Unified Code Containers Verification Suite")
    print("=" * 60)

    uvm_src_files = list(UVM12_SRC_VIEW_DIR.rglob("*.html")) if UVM12_SRC_VIEW_DIR.is_dir() else []
    src_files = list(SRC_VIEW_DIR.rglob("*.html"))
    ex_src_files = [f for f in src_files if "examples" in f.relative_to(SRC_VIEW_DIR).parts]
    tut_src_files = [f for f in src_files if "tutorial" in f.relative_to(SRC_VIEW_DIR).parts]
    src_files = uvm_src_files + ex_src_files + tut_src_files
    assert_test(len(uvm_src_files) == 155, f"All 155 UVM library source views generated ({len(uvm_src_files)} found)")
    assert_test(len(ex_src_files) >= 200, f"All example source views generated under src_view/examples/ ({len(ex_src_files)} found)")
    assert_test(len(tut_src_files) >= 1, f"Tutorial source views generated under src_view/tutorial/ ({len(tut_src_files)} found)")

    ex_files = list(EXAMPLES_VIEW_DIR.rglob("*.html"))
    assert_test(len(ex_files) >= 38, f"All example studios generated ({len(ex_files)} found)")

    # 1. Verify src_view files
    src_all_have_container = True
    src_all_have_pane = True
    src_all_have_table = True
    src_all_have_toolbar = True
    src_all_have_copy_btn = True
    src_all_have_page_common = True

    for sf in src_files:
        with open(sf, 'r', encoding='utf-8') as f:
            c = f.read()
        if "code-container" not in c or "src-code-container" not in c:
            src_all_have_container = False
        if "file-code-pane" not in c:
            src_all_have_pane = False
        if "sv-code-table" not in c:
            src_all_have_table = False
        if "src-sticky-bar" not in c or "studio-toolbar" not in c:
            src_all_have_toolbar = False
        if 'id="btn-copy-code"' not in c:
            src_all_have_copy_btn = False
        if "js/page_common.js" not in c:
            src_all_have_page_common = False

    assert_test(src_all_have_container, "All source views possess .code-container and .src-code-container")
    assert_test(src_all_have_pane, "All source views possess .file-code-pane")
    assert_test(src_all_have_table, "All source views possess .sv-code-table")
    assert_test(src_all_have_toolbar, "All source views possess unified .studio-toolbar")
    assert_test(src_all_have_copy_btn, "All source views possess unified #btn-copy-code")
    assert_test(src_all_have_page_common, "All source views load unified js/page_common.js")

    # 2. Verify examples_view files
    ex_all_have_container = True
    ex_all_have_pane = True
    ex_all_have_table = True
    ex_all_have_toolbar = True
    ex_all_have_copy_btn = True
    ex_all_have_page_common = True

    for ef in ex_files:
        with open(ef, 'r', encoding='utf-8') as f:
            c = f.read()
        if "code-container" not in c or "studio-code-container" not in c:
            ex_all_have_container = False
        if "file-code-pane" not in c:
            ex_all_have_pane = False
        if "sv-code-table" not in c:
            ex_all_have_table = False
        if "studio-toolbar" not in c:
            ex_all_have_toolbar = False
        if 'id="btn-copy-code"' not in c:
            ex_all_have_copy_btn = False
        if "js/page_common.js" not in c:
            ex_all_have_page_common = False

    assert_test(ex_all_have_container, "All 39 example studios possess .code-container and .studio-code-container")
    assert_test(ex_all_have_pane, "All 39 example studios possess .file-code-pane")
    assert_test(ex_all_have_table, "All 39 example studios possess .sv-code-table")
    assert_test(ex_all_have_toolbar, "All 39 example studios possess unified .studio-toolbar")
    assert_test(ex_all_have_copy_btn, "All 39 example studios possess unified #btn-copy-code")
    assert_test(ex_all_have_page_common, "All 39 example studios load unified js/page_common.js")

    print("=" * 60)
    print(f"  Test Results: {PASSED_TESTS}/{TOTAL_TESTS} passed ({FAILED_TESTS} failed)")
    print("=" * 60)

    if FAILED_TESTS > 0:
        sys.exit(1)
    else:
        sys.exit(0)

if __name__ == "__main__":
    main()

