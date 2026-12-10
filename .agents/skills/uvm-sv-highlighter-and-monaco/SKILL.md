---
name: uvm-sv-highlighter-and-monaco
description: >-
  Maintains SystemVerilog/C/Makefile syntax highlighting and the dual-mode
  Monaco IDE (classical table view + on-demand Monaco editor). Use when editing
  scripts/syntax_highlighter.py, js/code_studio.js, or clickable UVM symbol
  resolution in js/page_common.js.
---

# SystemVerilog Highlighter & Dual-Mode Monaco IDE

## Key Architecture & Invariants

1. **Dual Highlighting Parity**:
   - Static HTML tables (`.sv-code-table`) are rendered by `scripts/syntax_highlighter.py` without `<textarea id="raw-source-text">` duplication; `js/page_common.js` extracts raw text from `.sv-code-table .code` cells (normalizing `\u00a0` to `''`).
   - Interactive Monaco IDE lives in `js/code_studio.js` (loaded only on pages with `#monaco-editor-pane`) using the dedicated `uvm-systemverilog` Monarch language ID.
2. **SystemVerilog Tokenizer Pitfalls**:
   - **Tick literals**: Keep numeric tick literals (`8'hA5`, `1'b0`) intact; `html.escape()` escapes `'` to `&#x27;` so preserve/restore tick literals cleanly.
   - **System tasks**: Guard `$display`, `$cast`, `$time` with `$` prefix rules so they are not misclassified as identifiers or methods.
   - **Parentless methods & multi-char operators**: Detect SV method calls without parentheses via receiver context; keep `::`, `->`, `<=`, `&&` unfragmented.
   - **Clickable tokens**: Use `<span class="clickable-uvm-sym" data-sym-owner="..." data-sym-base="...">` inside `.sv-code-table` (not `<a>` tags, which conflict with studio selection/navigation).
3. **Monaco Monarch Guards (Checked by CI)**:
   - Never add `['class', 'endclass']` to `brackets` (breaks `typedef class` indentation/folding).
   - Never inject `...Object.keys(syms.methods || {})` as global Monarch keywords (pollutes local variables).
   - Keep `bracketPairColorization: { enabled: false }`.
   - Always pop `comment.tag` on end-of-line (`'comment.tag', '@pop'`).
   - Guard hover / Ctrl+Click / Go-to-Def (`uvm.openDoc`, `uvm.openSource`) with `SV_NATIVE_METHODS_JS` and `isMonacoTokenIgnoredAt`.

## Validation

```bash
python scripts/test_syntax_highlighter.py
python scripts/verify_code_editor_tools.py
python scripts/verify_code_containers.py
```

## Reference Guides
- [sv-highlighter.md](./references/sv-highlighter.md) — SystemVerilog/C/Makefile tokenizers, clickable `<span>` tokens, static disambiguation.
- [code-studio-and-monaco.md](./references/code-studio-and-monaco.md) — Unified code containers, sticky toolbars & gutters, ligatures, dual-mode Monaco IDE.
