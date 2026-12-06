---
description: Frontend SPA, file:// zero-server compatibility, cross-frame postMessage, and XSS invariants.
---

# Frontend SPA & `file://` Protocol Rules

1. **Zero-Server `file://` Compatibility**: Never use `<script type="module">` (blocked by CORS on `file://`). Author all JS modules as classic IIFEs attached to `window.*` (`AppUtils`, `AppModals`, `PageCommon`, `CodeStudio`, `DocPage`, `ExamplePage`, `TutorialPage`). Core datasets (`search_data.js`, `uvm_symbol_quick.js`, `version_diffs.js`, `uvm_versions_manifest.js`, `uvm_source_database.js`) must load via `<script>` globals.
2. **Cross-Frame `postMessage`**: Under `file://`, `window.location.origin` is `"null"`. Send messages with `postMessage(data, '*')` and **always** validate `if (e.source !== window && e.source !== window.parent) return;` plus `e.data && typeof e.data === 'object'` on receivers. Forward `Escape` from iframes to parent.
3. **Parent Shell as Single Source of Truth**: `js/app.js` owns hash routing (`#/v/<ver>/...`), active theme (`data-theme` + `document.documentElement.style.colorScheme`), modals, and Split View pairing (`loadDoc` / `loadSource` without clobbering explicit user source choices).
4. **XSS, Regex & V8 Hygiene**:
   - Always sanitize dynamic strings with `escapeHtml()` (escaping `& < > " '`) before `innerHTML`. Add `rel="noopener noreferrer"` to all `target="_blank"` links.
   - Wrap user-entered `new RegExp(...)` in `try { ... } catch` and show `.regex-error` feedback without crashing.
   - Never rely on implicit `event.target` globals or redeclare `const`/`let` across scripts (verified by `scripts/verify_js_syntax.py`).
5. **English UI**: Keep all user-facing strings, progress messages, and HTML `lang` attributes in English.
