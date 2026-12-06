---
name: uvm-frontend-spa-and-iframes
description: >-
  Maintains the SPA shell (index.html, js/app.js, js/app_utils.js, js/app_modals.js)
  and iframe page controllers (js/page_common.js, js/doc_page.js, js/home.js,
  js/compare_versions.js). Use when changing hash routing, Split View, TOC/ScrollSpy,
  retracted-zone anchors, Search Pilot, or cross-frame messaging.
---

# Frontend SPA Shell & Iframe Navigation

## Key Procedures & Pitfalls

1. **Navigation & Anchor Precision**:
   - `setFrameSrc()` in `js/app.js` uses a per-iframe `_pendingNav` token; cancel prior timers/listeners on rapid navigation and honor `scrollAck` from `js/page_common.js`.
   - When navigating to anchors inside collapsed `.inherited-section` or `.internal-section` blocks, expand all retracted ancestors (`expandAllRetractedAncestors`) before scrolling; decode `%60` for macro anchors (`` `uvm_info ``).
   - In Split View, `loadDoc()` must not overwrite an explicit user source choice in `srcFrame`.
   - Never use `scrollIntoView()` in sidebars, TOC, or studio tabs; use container `scrollTop` / `scrollTo` (e.g., `scrollSidebarNearest()`).
2. **Search Modal, Search Pilot & Regex**:
   - Never clear the search input when reopening the modal; preserve session state for the floating Search Pilot bar and `.viewed` / `.current-result` tracking.
   - Multi-word queries tokenize and score across `class` + `method`; keep filter pills non-exclusive unless `All` is clicked.
   - Wrap `new RegExp()` in `try/catch` and toggle `.regex-error` on invalid patterns.
3. **Lazy Loading & Breadcrumbs**:
   - `uvm_symbol_quick.js` is NOT eagerly included in iframes; `PageCommon.ensureUvmSymbolsLoaded()` reuses `window.parent.UVM_SYMBOLS` or injects the script lazily.
   - Root breadcrumb links inside iframes must use `target="_top"` or `postMessage` (`openDocView`) to prevent iframe-in-iframe recursion.
   - `window.__UVM_ACTIVE_VERSION__` in `js/app.js` holds the active version metadata object; child frames (`js/home.js`, `js/doc_page.js`) read `__UVM_ACTIVE_VERSION__.id`.

## Validation

```powershell
python scripts/verify_js_syntax.py
python scripts/verify_shell_layout.py
python scripts/verify_search_pilot.py
python scripts/verify_home_page.py
```

## Reference Post-Mortems
For detailed case studies (modal pointer-events, scrollend/checkAndCorrectScroll, Search Pilot, Split View, TOC/ScrollSpy, TLM1 wildcards, Lighthouse/WCAG), see [references/lessons.md](./references/lessons.md).
