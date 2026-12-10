---
description: Python build pipeline, AST/NaturalDocs parsing, Windows PowerShell, and CI/Pages rules.
---

# Python Pipeline & CI/CD Hygiene

1. **Deterministic File Output**: Always write generated HTML/JS/JSON with `encoding="utf-8", newline="\n"` so Windows builds produce Unix `LF` and avoid phantom git diffs.
2. **PowerShell Invocation**: Never run complex inline `python -c "..."` with nested quotes in Windows PowerShell. Use a dedicated script or a single-quoted here-string (`@' ... '@ | & $py -`). In f-strings generating HTML/JS, escape `{` / `}` (`{{` / `}}`) or prefer `string.Template` / static `.js` files.
3. **NaturalDocs & AST Parsing Invariants**:
   - Call `html.unescape()` on HTML-extracted titles/summaries before writing JSON/JS (`search_data.js`) to prevent double-escaping (`&amp;amp;`).
   - Distinguish `.ContentsSummary` (`#doc-nav-contents`) from per-class `.ClassSummary` (`#doc-nav-summary-*`).
   - Never let `typedef class` forward declarations overwrite full `class` definitions, and skip `` `define ... \ `` macro bodies when scanning class members in `build_uvm_source_db.py`.
   - Skip lines containing macro token-pasting (`` `` ``) in out-of-body (`Class::method`) scanners, and strip comment separator lines ending in `//` or `*/` (`^[=\-_~#*|/\s]{3,}$`).
   - Format AST docstrings with `uvm_prose_bridge._format_inline_nd_markdown()` (never raw `html.escape()`) so NaturalDocs `~mono~` and `<xref>` tokens render properly.
   - In `Summary` tables, leave undocumented method descriptions empty (`""`) — never fall back to displaying the prototype signature.
   - Strip Apache 2.0 license headers from AST docstrings and example Source Notes.
4. **Verification & CI Packaging**:
   - After any code or generator change, run `scripts/run_tests.py` (14 suites, including `verify_example_logs.py` and `verify_multiversion.py`).
   - Do not regenerate RAG embeddings (`scripts/build_rag_embeddings.py`) for routine tests; only run it for explicit RAG changes or full pipeline/deploy runs.
   - Keep `serve.py` with `allow_reuse_address = False`.
   - Exclude build-only files (`*.sqlite`, `data/version_diffs.json`, `data/uvm_source_database.json`, `versions/*/data/*.json`, duplicate `rag_embeddings_all-minilm-l6-v2.bin`, `scripts/`, `docs/`, `uvm-versions/logs`) from `.github/workflows/deploy.yml` `_site` staging to stay well under the 600 MB Pages limit.
5. **Git Moves & Renames**:
   - Always use `git mv` when moving or renaming tracked files or directories (if `.git/index.lock` is blocked by the sandbox, retry `git mv` with `BypassSandbox: true` rather than falling back to `Move-Item` / `mv`).
6. **No Local Paths or Personal Data**:
   - Never write absolute local filesystem paths (`C:\Users\...`, `file:///c:/...`, `/home/<user>/...`), local usernames, emails, hostnames, or personal data in any project file, documentation, skill, spec, or script (always use repository-relative paths or `Path(__file__).resolve()`).
   - Never stage or commit `scratch/`, `__pycache__/`, `*.pyc`, or temporary debug files into Git.
