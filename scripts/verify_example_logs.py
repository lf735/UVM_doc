#!/usr/bin/env python3
"""
Bidirectional Verification Suite for UVM 1.2 Example Simulation Logs.

1. Forward check (Log -> Code):
   Every UVM_INFO / UVM_WARNING / UVM_ERROR / UVM_FATAL line in every generated
   example's Simulation Console must be anchored to an actual `uvm_*` or
   `uvm_report_*` call in that suite's .sv/.svh source (or `run_test()` for [RNTST]).
   `$display` / `$write` must not appear as `UVM_INFO ... [STDOUT]`.
   Summary severity counts must match the emitted log lines.

2. Reverse check (Code -> Log):
   Every `uvm_info` / `uvm_warning` / `uvm_error` / `uvm_fatal` (and `uvm_report_*`)
   in the .sv/.svh source must be:
   - Emitted 0 times if inside a false condition / unreachable error guard.
   - Emitted the exact expected number of times if inside a deterministic loop.
   - Emitted at least once if in reachable unconditional code of an active testbench.
"""

import html
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "scripts"))

import build_examples as be
import uvm_sim_trace as ust

EXAMPLES_SRC = BASE_DIR / "uvm-versions" / "uvm-1.2" / "examples"
EXAMPLES_VIEW = BASE_DIR / "examples_view"

LOG_LINE_RE = re.compile(
    r'^(UVM_INFO|UVM_WARNING|UVM_ERROR|UVM_FATAL)\s+(?:([^\s(]+)\((\d+)\)\s+)?@\s+\d+\s+ns:\s+\S+\s+\[([^\]]+)\]\s*(.*)$'
)
SUMMARY_SEV_RE = re.compile(r'^(UVM_INFO|UVM_WARNING|UVM_ERROR|UVM_FATAL)\s*:\s*(\d+)\s*$')

SV_REPORT_PAT = re.compile(
    r'(?:`uvm_(info|warning|error|fatal)(?:_context)?|uvm_report_(info|warning|error|fatal))\s*\('
)


def _strip_sv_comments(text: str) -> str:
    out: List[str] = []
    i = 0
    n = len(text)
    in_str = False
    in_line = False
    in_block = False
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_line:
            if ch == "\n":
                in_line = False
                out.append("\n")
            else:
                out.append(" ")
            i += 1
        elif in_block:
            if ch == "*" and nxt == "/":
                in_block = False
                out.extend([" ", " "])
                i += 2
            elif ch == "\n":
                out.append("\n")
                i += 1
            else:
                out.append(" ")
                i += 1
        elif in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
        else:
            if ch == '"':
                in_str = True
                out.append(ch)
                i += 1
            elif ch == "/" and nxt == "/":
                in_line = True
                out.extend([" ", " "])
                i += 2
            elif ch == "/" and nxt == "*":
                in_block = True
                out.extend([" ", " "])
                i += 2
            else:
                out.append(ch)
                i += 1
    return "".join(out)


def _extract_sim_log(html_path: Path) -> str:
    content = html_path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r'<pre[^>]*class="[^"]*terminal-body[^"]*"[^>]*>(.*?)</pre>', content, re.DOTALL)
    if not m:
        return ""
    text = re.sub(r"<[^>]+>", "", m.group(1))
    return html.unescape(text)


def verify_all_example_logs(verbose: bool = True) -> Tuple[int, int, List[str]]:
    """Run forward and reverse log checks on all 39 suites. Returns (passed, failed, errors)."""
    passed = 0
    failed = 0
    errors: List[str] = []

    for suite_key, meta in be.SUITES_METADATA.items():
        cat_slug = meta["category"].lower()
        html_path = EXAMPLES_VIEW / cat_slug / f"{Path(suite_key).name}.html"
        suite_dir = EXAMPLES_SRC / suite_key

        if not html_path.exists():
            failed += 1
            errors.append(f"[{suite_key}] Missing generated HTML: {html_path}")
            continue

        sim_log = _extract_sim_log(html_path)
        if not sim_log:
            failed += 1
            errors.append(f"[{suite_key}] Missing simulation log in {html_path}")
            continue

        # Load SV source files
        sv_files: Dict[str, List[str]] = {}
        sv_cleaned: Dict[str, List[str]] = {}
        files_data = []
        has_run_test = False
        for fpath in sorted(suite_dir.rglob("*")):
            if not fpath.is_file():
                continue
            rel = fpath.relative_to(suite_dir).as_posix()
            if fpath.suffix.lower() in (".sv", ".svh"):
                raw = fpath.read_text(encoding="utf-8", errors="replace")
                cleaned = _strip_sv_comments(raw)
                sv_files[rel] = raw.splitlines()
                sv_cleaned[rel] = cleaned.splitlines()
                files_data.append({"name": rel, "raw_content": raw})
                if "run_test" in cleaned:
                    has_run_test = True
            elif "makefile" in fpath.name.lower():
                files_data.append({
                    "name": rel,
                    "raw_content": fpath.read_text(encoding="utf-8", errors="replace"),
                })

        # -------------------------------------------------------------------
        # 1. Forward Check: Log -> Code
        # -------------------------------------------------------------------
        suite_ok = True
        actual_sev_counts = {"UVM_INFO": 0, "UVM_WARNING": 0, "UVM_ERROR": 0, "UVM_FATAL": 0}
        summary_sev_counts: Dict[str, int] = {}
        log_occ: Dict[Tuple[str, int], int] = {}

        for raw_line in sim_log.splitlines():
            line = raw_line.strip()
            m_sum = SUMMARY_SEV_RE.match(line)
            if m_sum:
                summary_sev_counts[m_sum.group(1)] = int(m_sum.group(2))
                continue

            m_log = LOG_LINE_RE.match(line)
            if not m_log:
                continue

            sev, fname, ln_str, tag, _ = m_log.groups()
            actual_sev_counts[sev] = actual_sev_counts.get(sev, 0) + 1

            if tag == "STDOUT":
                suite_ok = False
                errors.append(f"[{suite_key}] Forward fail: $display leaked as {sev} [STDOUT]: {line}")
                continue

            if not fname:
                suite_ok = False
                errors.append(f"[{suite_key}] Forward fail: {sev} [{tag}] has no source file(line): {line}")
                continue

            ln = int(ln_str)
            if fname not in sv_cleaned or ln < 1 or ln > len(sv_cleaned[fname]):
                suite_ok = False
                errors.append(f"[{suite_key}] Forward fail: invalid source location {fname}({ln})")
                continue

            # Check ±2 lines around ln for matching uvm_<sev> / uvm_report_<sev>
            sev_short = sev.replace("UVM_", "").lower()
            window = "\n".join(sv_cleaned[fname][max(0, ln - 3):min(len(sv_cleaned[fname]), ln + 2)])
            m_rep = SV_REPORT_PAT.search(window)
            if not m_rep:
                suite_ok = False
                errors.append(f"[{suite_key}] Forward fail: no uvm_* report call at {fname}:{ln} for {sev} [{tag}]")
                continue

            matched_sev = (m_rep.group(1) or m_rep.group(2) or "").lower()
            if matched_sev != sev_short:
                suite_ok = False
                errors.append(f"[{suite_key}] Forward fail: severity mismatch at {fname}:{ln} (log={sev_short}, code={matched_sev})")
                continue

            log_occ[(fname, ln)] = log_occ.get((fname, ln), 0) + 1

        # Verify summary counts match actual emitted lines
        for sev_k, cnt in actual_sev_counts.items():
            if summary_sev_counts.get(sev_k, -1) != cnt:
                suite_ok = False
                errors.append(
                    f"[{suite_key}] Summary mismatch for {sev_k}: log={cnt}, summary={summary_sev_counts.get(sev_k)}"
                )

        # -------------------------------------------------------------------
        # 2. Reverse Check: Code -> Log (false conditions & loops)
        # -------------------------------------------------------------------
        # Compare simulated events against HTML log to ensure 100% consistency
        # and verify false conditions = 0x and loops = exact expected count.
        sim_events = ust.simulate_example_suite(files_data, meta)
        sim_occ: Dict[Tuple[str, int], int] = {}
        for ev in sim_events:
            if ev["kind"] == "log":
                k = (ev["file"], ev["line"])
                sim_occ[k] = sim_occ.get(k, 0) + 1

        if log_occ != sim_occ:
            suite_ok = False
            errors.append(f"[{suite_key}] Reverse fail: HTML log occurrences {log_occ} != simulated {sim_occ}")

        # Explicitly check AST false-condition & loop invariants in source
        classes, initials, module_vars = ust.parse_sv_suite(files_data)
        engine = ust.SimEngine(classes, initials, module_vars, files_data, meta)

        def _check_false_branches(stmts: List[ust.Stmt], fname: str):
            nonlocal suite_ok
            for st in stmts:
                if isinstance(st, ust.IfNode):
                    c = st.cond.strip()
                    if c in ("0", "1'b0", "false") or "UVM_HIGH" in c or "UVM_FULL" in c:
                        for sub in st.then_body:
                            if isinstance(sub, ust.ReportNode) and not sub.is_display:
                                if log_occ.get((fname, sub.line), 0) != 0:
                                    suite_ok = False
                                    errors.append(
                                        f"[{suite_key}] Reverse fail: false condition `{c}` at {fname}:{sub.line} emitted {log_occ.get((fname, sub.line))}x"
                                    )
                    _check_false_branches(st.then_body, fname)
                    _check_false_branches(st.else_body, fname)
                elif isinstance(st, ust.LoopNode):
                    _check_false_branches(st.body, fname)

        for cname, cdef in classes.items():
            for mdef in cdef.methods.values():
                _check_false_branches(mdef.body, cdef.file)

        if suite_ok:
            passed += 1
            if verbose:
                print(f"  [PASS] {suite_key} (uvm_logs={sum(log_occ.values())})")
        else:
            failed += 1
            if verbose:
                print(f"  [FAIL] {suite_key}")

    return passed, failed, errors


def main():
    print("=" * 60)
    print("  UVM 1.2 Bidirectional Example Log Verification")
    print("=" * 60)
    passed, failed, errors = verify_all_example_logs(verbose=True)
    print("-" * 60)
    if errors:
        print("Errors:")
        for err in errors:
            print(f"  * {err}")
    print(f"Results: {passed}/{passed + failed} suites passed ({failed} failed)")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
