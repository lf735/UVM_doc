---
name: uvm-doc-build-and-overlay
description: >-
  Builds, updates, and verifies the multi-version UVM documentation pipeline
  (10 UVM releases, AST DBs, version diffs, NaturalDocs overlay, migration guide,
  and release notes). Use when modifying Python generators in scripts/, adding UVM
  versions, fixing AST/overlay/release-notes parsing, or running the deploy pipeline.
---

# UVM Documentation Build & Multi-Version Overlay

## Pipeline Order

Run steps in dependency order (or use `scripts/run_deploy_pipeline.py`):

1. **AST Databases** (`scripts/build_uvm_source_db.py --all`):
   - Parses `uvm-versions/*/src/` (including `uvm-versions/uvm-1.2/src/` and `+ compat/`).
   - Skips `` `define ... \ `` macro bodies inside classes, ignores `` `` `` token-pasting in out-of-body implementations, strips `^[=\-_~#*|/\s]{3,}$` separator lines, and prevents `typedef class` from overwriting full class definitions.
   - Strips Apache 2.0 license headers from docstrings.
2. **Cross-Version API Diffs** (`scripts/build_version_diffs.py`):
   - Always re-run after `build_uvm_source_db.py` so `data/version_diffs.json` and `js/version_diffs.js` stay in sync with AST DBs.
   - `normalize_ws()` must preserve a space after `)` when followed by an identifier (e.g. `uvm_queue#(uvm_callback) q`).
3. **Unified Docs & Versioned Source Views** (`scripts/build_docs.py --all`):
   - Uses two-pass NaturalDocs anchor normalization (`#doc-nav-item-*`, `#doc-nav-contents` for `.ContentsSummary`, `#doc-nav-summary-*` for `.ClassSummary`).
   - Stamps 10-bit `data-uvm-vm` masks onto unified `docs_view/` via `scripts/uvm_version_overlay.py`.
   - Merges native 1800.2 NaturalDocs prose chronologically across all non-1.2 releases and retains each symbol's latest non-empty 1800.2 AST `bestDoc` before falling back to UVM 1.2 (Apache 2.0).
   - Formats AST summaries in `build_docs.py` via `uvm_prose_bridge._format_inline_nd_markdown()` and strips bare `<p>Topic: ...</p>` / `<p>Group: ...</p>` stubs in `_sanitize_nd_cbody()`.
   - Uses `ProcessPoolExecutor` across the 9 IEEE 1800.2 versions (`versions/*/src_view/`).
   - Emits `js/search_data.js`, `js/uvm_symbol_quick.js`, `js/doc_topics/*.js`, `js/uvm_versions_manifest.js`, `migration_guide.html`, and `release_notes.html`.
   - Undocumented methods in `Summary` tables (`SDescription`) must stay empty (`""`) — never fall back to the prototype.
   - Use `scripts/uvm_release_docs.py` for `DEVIATIONS.md` / `README.md`: stash inline `` ``...`` `` / `` `...` `` before Markdown formatting, escape `<pre>` blocks, skip `Mantis Number` header rows, and ignore `|` inside backticks when splitting tables.
4. **Examples, Tutorial & RAG**:
   - `scripts/build_examples.py` -> `examples_view/` & `src_view/examples/`
   - `scripts/build_tutorial.py` -> `tutorial_view/` & `src_view/tutorial/`
   - `scripts/build_rag_embeddings.py` -> `data/rag_chunks.json`, `data/rag_graph.json`, `data/rag_embeddings*.bin` (**skip** during routine builds/tests; only run when RAG indexing/embeddings are explicitly modified or for full pipeline/deploy verification).

## Validation

Run the full 14-suite test runner:
```bash
python scripts/run_tests.py
```
Verify `14/14 suites passed` (including [verify_multiversion.py](../../../scripts/verify_multiversion.py) and [verify_example_logs.py](../../../scripts/verify_example_logs.py)) and ensure [deploy.yml](../../../.github/workflows/deploy.yml) keeps `_site` well below 600 MB.

## Reference Guides
- [ast-and-naturaldocs.md](./references/ast-and-naturaldocs.md) — NaturalDocs 2014 modernization, `CSection` vs `CClass`, `typedef class`, comment extraction, inherited member aggregation.
- [overlay-and-release-docs.md](./references/overlay-and-release-docs.md) — 10-release overlay architecture, `bestDoc` fallback, 1.2/1800.2 renderers, release notes.
- [build-and-ci.md](./references/build-and-ci.md) — Windows/PowerShell traps, CI `bs4` hygiene, `serve.py`, `_site` GitHub Pages packaging.
