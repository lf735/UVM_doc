# Project Rules & Engineering Invariants

This repository hosts the **UVM Interactive Documentation & Source Explorer** — a zero-server SPA (`index.html` + `iframe` views) supporting 10 Accellera UVM / IEEE 1800.2 releases, client-side semantic RAG search, 39 Interactive Example Studios, and a 13-chapter Interactive Tutorial.

---

## Build & Verification Commands

- **Rebuild HTML, search index, and symbol dictionaries (without RAG embeddings)**:
  ```bash
  python scripts/build_docs.py
  ```
- **Run full unified test suite (14 suites)**:
  ```bash
  python scripts/run_tests.py
  ```
- **Start local HTTP server (dual-stack, gzip + `Cache-Control`)**:
  ```bash
  python scripts/serve.py
  ```
- **RAG embeddings**: Do **not** run `scripts/build_rag_embeddings.py` for routine tests; only run it for explicit RAG changes or full deploy-pipeline verification (`scripts/run_deploy_pipeline.py`).
- **Windows Python alias**: On Windows hosts where `python` resolves to a Store AppExecutionAlias blocked inside a sandbox, run `python scripts/...` outside the sandbox (`BypassSandbox: true`).

---

## Frontend SPA & `file://` Protocol Invariants

1. **Zero-Server `file://` Compatibility**:
   - Never use `<script type="module">` (blocked by CORS on `file://`). Author all JS modules as classic IIFEs attached to `window.*` (`UvmAppUtils`, `UvmImageModal`, `UvmSearchModals`, `PageCommon`, `CodeStudio`, `DocPage`, `ExamplePage`, `TutorialPage`).
   - Core datasets (`search_data.js`, `uvm_symbol_quick.js`, `version_diffs.js`, `uvm_versions_manifest.js`, `uvm_source_database.js`) must load via `<script>` globals.
   - **`<script defer>` Init Guard**: Generated pages load scripts with `defer`, where `document.readyState` is already `'interactive'` before `DOMContentLoaded` fires. Always gate boot hooks with `if (document.readyState === 'loading' || (document.currentScript && document.currentScript.defer))` (never `readyState === 'loading'` alone) so `js/page_common.js` never runs `initAll()` before `js/code_studio.js` or page-specific controllers attach to `window.*`.
2. **Cross-Frame `postMessage`**:
   - Under `file://`, `window.location.origin` is `"null"`. Send messages with `postMessage(data, '*')` and **always** validate `if (e.source !== window && e.source !== window.parent) return;` plus `e.data && typeof e.data === 'object'` on receivers.
   - Forward `Escape` keydown events from iframes to `window.parent`.
3. **Parent Shell as Single Source of Truth**:
   - `js/app.js` owns hash routing (`#/v/<ver>/...`), active theme (`data-theme` + `document.documentElement.style.colorScheme`), modals, and Split View pairing (`loadDoc` / `loadSource` without overwriting explicit user source choices).
4. **Lazy Loading, Reflow & Modal Accessibility**:
   - Keep heavy optional scripts (`js/uvm_symbol_quick.js`, `js/rag_engine.js`) out of initial `index.html` boot; load on demand (`PageCommon.ensureUvmSymbolsLoaded()`, `ensureRagEngineLoaded()`) and always `await ensureRagEngineLoaded()` via `handleAiToggle()` before reading `window.UVMRagEngine`.
   - Avoid synchronous forced reflows in `js/app.js`: read `cachedViewportWidth` (updated on `resize`) instead of `window.innerWidth` after DOM mutations, and coalesce `resetShellScroll()` inside `requestAnimationFrame`.
   - Use native `<button type="button">` (never `<div role="button">`) for interactive triggers (`#search-trigger`, `#search-nav-reopen-btn`), provide `.skip-link`, and call `UvmAppUtils.syncModalBackgroundInert()` (`inert` on `.app-header`, `.app-layout`, `#search-nav-bar`) with focus restoration when modals open/close.
5. **XSS, Regex & V8 Hygiene**:
   - Always sanitize dynamic strings with `escapeHtml()` (escaping `& < > " '`) before `innerHTML`. Add `rel="noopener noreferrer"` to all `target="_blank"` links.
   - Wrap user-entered `new RegExp(...)` in `try { ... } catch` and toggle `.regex-error` feedback without crashing.
   - Never rely on implicit `event.target` globals or redeclare `const`/`let` across scripts (verified by `scripts/verify_js_syntax.py`).
6. **English UI**: Keep all user-facing strings, progress messages, and HTML `lang` attributes in English.

---

## CSS & Layout Invariants

1. **Modal & Overlay Triple-Lock**: Never rely solely on `opacity: 0` or parent `pointer-events: none` to hide overlays. Inactive modals/backdrops must combine `display: none; visibility: hidden; pointer-events: none; opacity: 0;`. Passive `<img>` elements inside zoom/lightbox modals must have `pointer-events: none`.
2. **No `scrollIntoView()` in Sidebars, TOC, or Studio Tabs**: Calling `scrollIntoView()` inside a child container cancels smooth scrolling on the main viewport. Always compute offsets and scroll only the target container (`scrollTop` / `scrollTo`).
3. **Sticky Headers & Anchors**: Use `overflow: clip` (never `overflow: hidden`) on shell/layout wrappers so `position: sticky` toolbars and breadcrumbs work. Keep `padding-bottom: 50vh`–`60vh` on `.doc-main-content` so bottom anchors can scroll to the top of the viewport.
4. **Code Containers & Monaco**:
   - Keep sticky `.studio-toolbar` outside the horizontally scrolling `.code-container`, and keep line-number gutters sticky (`position: sticky; left: 0`).
   - Disable typographic ligatures on code (`font-variant-ligatures: none`) so `!=` and `<=` stay literal.
   - Ensure `#monaco-editor-pane` has an explicit non-zero height when active (never collapse inside an `absolute` wrapper).
5. **CSS `@layer` & List Hygiene**: Place new rules inside `@layer base, layout, components, studio, states;` in `css/style.css` rather than appending unlayered blocks at the bottom. Never let global resets override `.CBody ul` / `.CBody ol` spacing.
6. **Badge Typography Lock & `.is-summary-pill` Parity**: Lock `font-family: var(--font-sans); font-style: normal; font-weight: 600; line-height: 1.25; letter-spacing: normal; text-transform: none; text-decoration: none; white-space: nowrap; box-sizing: border-box;` on all status/version badges (`.uvm-ver-badge-inline`, `.uvm-ver-ghost-pill`, `.badge-ieee`, `.badge-accellera`, `.badge-contrib`, `.badge-compat`, `.badge-deviation`, `.badge-internal`) so they never inherit `.SGroup td` uppercase/spacing, `.SEntry` monospace, or ghost `line-through`. Apply `.is-summary-pill` (`0.65rem`) uniformly across every badge class used inside `.Summary`.
7. **Full-Height TOC Grid Layout**: `.doc-layout-wrapper` uses CSS Grid (`grid-template-columns: minmax(0, 1fr) auto; grid-template-rows: auto auto 1fr;`) with `.doc-breadcrumbs` spanning `1 / -1` on row 1, `.doc-toc-sidebar` spanning `grid-row: 2 / 4` below breadcrumbs to the bottom of `.doc-body`, and `.doc-toc-inner` sticky at `top: var(--doc-breadcrumbs-height, 2.625rem);`.
8. **Core Web Vitals & WCAG 2.2 AA CSS**:
   - Restrict `content-visibility: auto; contain-intrinsic-size: auto ...;` to below-the-fold `.inherited-methods-section` blocks — never apply it to `.CTopic` or `.doc-diagram-card` above the fold (causes CLS on `#MainTopic`).
   - Keep `scrollbar-gutter: stable` on `.sidebar-content` and `.doc-main-content`.
   - Maintain `>= 4.5:1` contrast (`.version-switcher-btn`: `#174ea6` light / `#8ab4f8` dark) and `>= 24x24px` minimum hit targets on `.icon-btn` and `.search-nav-btn`.

---

## Python Pipeline, Git & Security Hygiene

1. **Deterministic File Output**: Always write generated HTML/JS/JSON with `encoding="utf-8", newline="\n"` so Windows builds produce Unix `LF` and avoid phantom git diffs.
2. **PowerShell Invocation**: Never run complex inline `python -c "..."` with nested quotes in Windows PowerShell. Use a dedicated script or a single-quoted here-string. In f-strings generating HTML/JS, escape `{` / `}` (`{{` / `}}`) or prefer `string.Template` / static `.js` files.
3. **NaturalDocs & AST Parsing Invariants**:
   - Call `html.unescape()` on HTML-extracted titles/summaries before writing JSON/JS (`search_data.js`) to prevent double-escaping (`&amp;amp;`).
   - Distinguish `.ContentsSummary` (`#doc-nav-contents`) from per-class `.ClassSummary` (`#doc-nav-summary-*`).
   - Never let `typedef class` forward declarations overwrite full `class` definitions, and skip `` `define ... \ `` macro bodies when scanning class members in `scripts/build_uvm_source_db.py`.
   - Skip lines containing macro token-pasting (`` `` ``) in out-of-body (`Class::method`) scanners, and strip comment separator lines ending in `//` or `*/` (`^[=\-_~#*|/\s]{3,}$`).
   - Format AST docstrings with `uvm_prose_bridge._format_inline_nd_markdown()` (never raw `html.escape()`) so NaturalDocs `~mono~` and `<xref>` tokens render properly.
   - In `Summary` tables, leave undocumented method descriptions empty (`""`) — never fall back to displaying the prototype signature.
   - Strip Apache 2.0 license headers from AST docstrings and example Source Notes.
4. **Server & CI Packaging**:
   - Keep `scripts/serve.py` with `allow_reuse_address = False` and `OptimizedHTTPRequestHandler` (gzip compression + `Cache-Control` headers).
   - Exclude build-only files (`*.sqlite`, `data/version_diffs.json`, `data/uvm_source_database.json`, `versions/*/data/*.json`, duplicate `rag_embeddings_all-minilm-l6-v2.bin`, `scripts/`, `docs/`, `uvm-versions/logs`) from `.github/workflows/deploy.yml` `_site` staging to stay well under the 600 MB Pages limit.
5. **Git Moves & Renames**: Always use `git mv` when moving or renaming tracked files or directories (if `.git/index.lock` is blocked by a sandbox, retry `git mv` outside the sandbox rather than falling back to `Move-Item` / `mv`).
6. **No Local Paths or Personal Data**: Never write absolute local filesystem paths, local usernames, emails, hostnames, or personal data in any project file, documentation, skill, spec, or script (always use repository-relative paths or `Path(__file__).resolve()`). Never stage or commit `scratch/`, `__pycache__/`, `*.pyc`, or temporary debug files into Git.

---

## Domain Skills

Detailed workflows and domain post-mortems live in `.agents/skills/`:

| Skill | Scope |
| :--- | :--- |
| [uvm-doc-build-and-overlay](.agents/skills/uvm-doc-build-and-overlay/SKILL.md) | 10-release AST DBs, version diffs, NaturalDocs overlay, migration guide, release notes, CI deploy |
| [uvm-frontend-spa-and-iframes](.agents/skills/uvm-frontend-spa-and-iframes/SKILL.md) | SPA shell, hash routing, Split View, TOC/ScrollSpy, Search Pilot, modals, Lighthouse/WCAG |
| [uvm-rag-and-examples-studio](.agents/skills/uvm-rag-and-examples-studio/SKILL.md) | Client-side semantic RAG, 39 Example Studios, `uvm_sim_trace.py`, 13-chapter Tutorial |
| [uvm-sv-highlighter-and-monaco](.agents/skills/uvm-sv-highlighter-and-monaco/SKILL.md) | SystemVerilog/C/Makefile syntax highlighting, dual-mode Monaco IDE, clickable UVM symbols |
| [uvm-spec-sync](.agents/skills/uvm-spec-sync/SKILL.md) | Auditing and synchronizing `spec/PRODUCT_SPEC_AND_METHODOLOGY.md` and `README.md` |
