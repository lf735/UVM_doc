---
name: uvm-spec-sync
description: >-
  Audits and synchronizes spec/PRODUCT_SPEC_AND_METHODOLOGY.md and README.md with
  the live codebase (JS modules, Python generators, test suite counts, and
  multi-version overlay rules). Use after architectural refactors, adding/splitting
  scripts, changing test suites, or when asked to update the project spec.
---

# UVM Project Spec Synchronization

## When to Run
Activate this skill whenever:
- A JS/Python module is split, renamed, or deleted (e.g. `js/code_studio.js`, `js/app_utils.js`, `js/app_modals.js`).
- New verification scripts or assertions are added to `scripts/run_tests.py`.
- Build/overlay behavior changes (e.g. `bestDoc` fallback, `Summary` empty-cell rule, lazy loading, CI exclusions).

## Step-by-Step Procedure

1. **Collect Ground-Truth Metrics from the Repo**:
   - Count suites in `scripts/run_tests.py` (`TEST_SUITES`) and run it to observe exact pass counts (`14/14`) and per-suite assertion counts (`test_syntax_highlighter.py`, `verify_examples.py`, `verify_code_editor_tools.py`, `verify_code_containers.py`, `verify_example_logs.py`).
   - List top-level `js/*.js` files, `AGENTS.md`, `.agents/skills/*/SKILL.md`, and `scripts/*.py` generators.
   - Check `.github/workflows/deploy.yml` for current CI steps and `_site` tar exclusions.
2. **Detect Drift in Documentation**:
   - Compare `spec/PRODUCT_SPEC_AND_METHODOLOGY.md` (architecture diagram, Rules 1–17, Section 4 check-list) and `README.md` against the ground truth.
   - Flag stale suite totals (`12/12` vs `14/14`), outdated assertion counts (`8/8`, `6/6`, `28/28`), removed files (e.g. `LESSONS_LEARNED.md`, `js/src_page.js`), or unmentioned split modules (`js/code_studio.js`).
3. **Update Spec & README Cleanly**:
   - Edit only the stale counts, module references, and behavioral rules in `spec/PRODUCT_SPEC_AND_METHODOLOGY.md` / `README.md` using `encoding="utf-8", newline="\n"`.
   - Never fabricate metrics or test counts not directly observed in current tool output.

## Validation

```bash
python scripts/run_tests.py
```
Confirm all assertions pass and every referenced file/script path in [PRODUCT_SPEC_AND_METHODOLOGY.md](../../../spec/PRODUCT_SPEC_AND_METHODOLOGY.md) exists on disk.
