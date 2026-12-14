#!/usr/bin/env python3
"""
Verification script for the About page (about.html), Home footer links,
SPA #/about routing, Bug Report modal (#bug-report-modal), and GitHub Issue Templates.
"""

import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def test_about_page() -> None:
    about_path = BASE_DIR / "about.html"
    assert about_path.is_file(), "Missing about.html"
    html = about_path.read_text(encoding="utf-8")

    assert '<html lang="en"' in html, "about.html must declare lang=\"en\""
    assert "data-theme" in html, "about.html must include theme-sync script"
    assert "openHomeView" in html, "about.html must post openHomeView"
    assert "openBugReportModal" in html, "about.html must post openBugReportModal"
    assert "escapePressed" in html, "about.html must forward Escape keydown"

    for m in re.finditer(r'<a\b[^>]*target="_blank"[^>]*>', html):
        tag = m.group(0)
        assert 'rel="noopener noreferrer"' in tag, f"External link missing rel=\"noopener noreferrer\": {tag}"

    assert not re.search(r'[A-Za-z]:\\\\|/Users/|/home/', html), "about.html must not contain local filesystem paths"


def test_home_footer_and_js() -> None:
    home_html = (BASE_DIR / "home.html").read_text(encoding="utf-8")
    assert 'id="home-about-btn"' in home_html, "home.html missing #home-about-btn"
    assert 'id="home-report-bug-btn"' in home_html, "home.html missing #home-report-bug-btn"

    home_js = (BASE_DIR / "js/home.js").read_text(encoding="utf-8")
    assert "openAboutView" in home_js, "js/home.js missing openAboutView"
    assert "openBugReportModal" in home_js, "js/home.js missing openBugReportModal"


def test_shell_modal_and_routing() -> None:
    index_html = (BASE_DIR / "index.html").read_text(encoding="utf-8")
    assert 'id="about-btn"' in index_html, "index.html missing #about-btn"
    assert 'id="bug-report-btn"' in index_html, "index.html missing #bug-report-btn"
    assert 'id="bug-report-modal"' in index_html, "index.html missing #bug-report-modal"
    assert 'id="bug-screenshot-input"' in index_html, "index.html missing #bug-screenshot-input"
    assert 'id="bug-screenshot-capture"' in index_html, "index.html missing #bug-screenshot-capture"
    assert 'id="bug-capture-bar"' in index_html, "index.html missing #bug-capture-bar"
    assert 'id="bug-ann-canvas"' in index_html, "index.html missing #bug-ann-canvas"
    assert 'aria-modal="true"' in index_html, "index.html modal missing aria-modal=\"true\""

    utils_js = (BASE_DIR / "js/app_utils.js").read_text(encoding="utf-8")
    assert "bug-report-modal" in utils_js, "js/app_utils.js syncModalBackgroundInert() must include bug-report-modal"

    modals_js = (BASE_DIR / "js/app_modals.js").read_text(encoding="utf-8")
    for tok in ("UvmBugReportModal", "https://github.com/lf735/UVM_doc/issues/new", "noopener,noreferrer", "getDisplayMedia"):
        assert tok in modals_js, f"Missing '{tok}' in js/app_modals.js"

    app_js = (BASE_DIR / "js/app.js").read_text(encoding="utf-8")
    for tok in ("#/about", "about.html", "openAboutPage", "openAboutView", "openBugReportModal", "UvmBugReportModal"):
        assert tok in app_js, f"Missing '{tok}' in js/app.js"


def test_github_issue_templates() -> None:
    tpl_dir = BASE_DIR / ".github" / "ISSUE_TEMPLATE"
    for name in ("bug_report.yml", "feature_request.yml", "config.yml"):
        p = tpl_dir / name
        assert p.is_file(), f"Missing GitHub Issue template: {p.relative_to(BASE_DIR)}"
        assert p.read_text(encoding="utf-8").strip(), f"Empty GitHub Issue template: {name}"


def main() -> int:
    tests = [
        test_about_page,
        test_home_footer_and_js,
        test_shell_modal_and_routing,
        test_github_issue_templates,
    ]
    for fn in tests:
        fn()
        print(f"  [PASS] {fn.__name__}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
