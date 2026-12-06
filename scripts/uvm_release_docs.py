"""
Parser for Accellera UVM release Markdown files under `uvm-versions/*/`:
- `DEVIATIONS.md`: IEEE 1800.2 deviations per version, mapped to UVM classes/methods
- `README.md`: Release scope, Mantis bug-fix errata tables, and release-specific notes
- `compat/README.md`: `uvm_compat_pkg` usage guide (compilation, packer, proxy sequence)
"""

import html
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent
UVM_VERSIONS_DIR = BASE_DIR / "uvm-versions"

DEFAULT_VERSION_ORDER = [
    "2020-3.2",
    "2020-3.1",
    "2020-3.0",
    "2020-2.0",
    "2020-1.1",
    "2020-1.0",
    "2017-1.1",
    "2017-1.0",
    "2017-0.9",
]

_MANTIS_RE = re.compile(r'\[Mantis\s+(\d+)\]\((https?://[^)\s]+)\)', re.IGNORECASE)
_CLAUSE_RE = re.compile(r'\b(?:[Ss]ections?|[Cc]lause)\s+([0-9A-Za-z]+(?:\.[0-9]+)+)')
_QUAL_SYM_RE = re.compile(r'\b(uvm_[a-zA-Z0-9_]+)::([a-zA-Z0-9_*]+)')


def _clean_md_inline(text: str) -> str:
    """Convert basic inline Markdown (`code`, *em*, **strong**, [text](url)) to HTML."""
    s = html.escape(text or "", quote=False)
    code_tokens: List[str] = []

    def _stash_code(m: re.Match) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{m.group(1).strip()}</code>")
        return f"@@CODE_{idx}@@"

    s = re.sub(r'``(.+?)``', _stash_code, s)
    s = re.sub(r'`([^`]+?)`', _stash_code, s)
    s = re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>', s)
    s = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', r'<span class="rn-doc-ref" title="\2">\1</span>', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'(?<![\w*])_([^_]+)_(?![\w*])', r'<em>\1</em>', s)
    s = re.sub(r'(?<![\w*])\*([^*]+)\*(?![\w*])', r'<em>\1</em>', s)
    for idx, code_html in enumerate(code_tokens):
        s = s.replace(f"@@CODE_{idx}@@", code_html)
    return s


def _split_md_table_row(line: str) -> List[str]:
    """Split a Markdown table row on `|` while ignoring pipes inside backtick spans."""
    inner = line.strip().strip("|")
    cols: List[str] = []
    cur: List[str] = []
    in_ticks = False
    for ch in inner:
        if ch == '`':
            in_ticks = not in_ticks
            cur.append(ch)
        elif ch == '|' and not in_ticks:
            cols.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    cols.append("".join(cur).strip())
    return cols


def _strip_md_plain(text: str) -> str:
    """Convert Markdown snippet to clean single-line plain text for tooltips."""
    s = re.sub(r'<[^>]+>', ' ', text or '')
    s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', s)
    s = re.sub(r'`+', '', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'\1', s)
    s = re.sub(r'(?<!\w)[*_]([^*_]+)[*_](?!\w)', r'\1', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def _extract_deviation_symbols(raw_item: str) -> List[str]:
    """Extract canonical UVM symbol keys (`Class` or `Class::method`) from a DEVIATIONS.md item."""
    keys: List[str] = []

    def _add(k: str) -> None:
        if k and k not in keys:
            keys.append(k)

    for m in _QUAL_SYM_RE.finditer(raw_item):
        cls_name, meth = m.group(1), m.group(2)
        if meth == "set_packed_*":
            for suf in ("bits", "bytes", "ints", "longints"):
                _add(f"{cls_name}::set_packed_{suf}")
        elif meth == "get_packed_*":
            for suf in ("bits", "bytes", "ints", "longints"):
                _add(f"{cls_name}::get_packed_{suf}")
        elif meth.endswith("*"):
            _add(cls_name)
        else:
            _add(f"{cls_name}::{meth}")
            if cls_name == "uvm_phase" and meth == "get_objection":
                _add("uvm_phase::get_objection_count")

    low = raw_item.lower()
    if "get_local_map()" in low:
        _add("uvm_reg::get_local_map")
        _add("uvm_mem::get_local_map")
        _add("uvm_reg_block::get_default_map")
    if "multiple address maps" in low or "add_submap" in low:
        _add("uvm_reg_map::add_submap")
        _add("uvm_reg_map")
    if "apply_config_settings" in low:
        _add("uvm_component::apply_config_settings")
        _add("uvm_component::apply_config_settings_mode")
    if "uvm_printer" in low and "flush" in low:
        _add("uvm_printer::flush")
        _add("uvm_comparer::flush")
    if "uvm_printer" in low and "set_default" in low:
        _add("uvm_printer")
        _add("uvm_table_printer")
        _add("uvm_tree_printer")
        _add("uvm_line_printer")
    return keys


def parse_deviations(ver_id: str, md_path: Path) -> List[Dict[str, Any]]:
    """Parse numbered issues from a `DEVIATIONS.md` file."""
    if not md_path.is_file():
        return []
    text = md_path.read_text(encoding="utf-8", errors="ignore")

    # Slice between `# Issues` and `# Git details` (or EOF)
    m_issues = re.search(r'^#\s+Issues\b.*$', text, re.MULTILINE)
    body = text[m_issues.end():] if m_issues else text
    m_git = re.search(r'^#\s+Git\s+details\b.*$', body, re.MULTILINE)
    if m_git:
        body = body[:m_git.start()]

    # Split on numbered list items `1. `, `2. `, etc.
    chunks = re.split(r'(?m)^(?=\d+\.\s+)', body.strip())
    items: List[Dict[str, Any]] = []
    for chunk in chunks:
        chunk = chunk.strip()
        m_num = re.match(r'^(\d+)\.\s+([\s\S]+)$', chunk)
        if not m_num:
            continue
        num = int(m_num.group(1))
        raw_content = m_num.group(2).strip()

        mantis_m = _MANTIS_RE.search(raw_content)
        mantis_id = mantis_m.group(1) if mantis_m else ""
        mantis_url = mantis_m.group(2) if mantis_m else ""

        clause_m = _CLAUSE_RE.search(raw_content)
        clause = clause_m.group(1) if clause_m else ""

        # Extract optional <pre>...</pre> snippets
        pre_blocks: List[str] = []
        def _keep_pre(pm):
            pre_blocks.append(pm.group(1).strip("\r\n"))
            return f"\n@@PRE_{len(pre_blocks) - 1}@@\n"

        prose_only = re.sub(r'<pre>([\s\S]*?)</pre>', _keep_pre, raw_content, flags=re.IGNORECASE)
        prose_only = _MANTIS_RE.sub("", prose_only).strip()

        html_parts: List[str] = []
        for para in re.split(r'\n\s*\n', prose_only):
            p = para.strip()
            if not p:
                continue
            m_pre = re.fullmatch(r'@@PRE_(\d+)@@', p)
            if m_pre:
                code_inner = html.escape(pre_blocks[int(m_pre.group(1))])
                html_parts.append(f'<pre class="dev-code-snippet"><code>{code_inner}</code></pre>')
            else:
                html_parts.append(f'<p>{_clean_md_inline(p)}</p>')

        plain_summary = _strip_md_plain(re.sub(r'@@PRE_\d+@@', '', prose_only))
        if len(plain_summary) > 220:
            plain_summary = plain_summary[:217].rstrip() + "..."

        items.append({
            "version": ver_id,
            "num": num,
            "clause": clause,
            "mantis_id": mantis_id,
            "mantis_url": mantis_url,
            "summary": plain_summary,
            "body_html": "\n".join(html_parts),
            "symbols": _extract_deviation_symbols(raw_content),
        })
    return items


def parse_release_readme(ver_id: str, md_path: Path) -> Dict[str, Any]:
    """Parse scope, Mantis bug fixes table, and release notes from `README.md`."""
    out: Dict[str, Any] = {
        "version": ver_id,
        "kit_version": ver_id,
        "scope_html": "",
        "bug_fixes": [],
        "specific_notes_html": [],
    }
    if not md_path.is_file():
        return out
    text = md_path.read_text(encoding="utf-8", errors="ignore")

    # Split top-level `# Heading` sections
    sections: Dict[str, str] = {}
    cur_title = ""
    cur_lines: List[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and re.match(r'^#\s+[^#]', line):
            if cur_title:
                sections[cur_title] = "\n".join(cur_lines).strip()
            cur_title = line.lstrip("#").strip().lower()
            cur_lines = []
        else:
            cur_lines.append(line)
    if cur_title:
        sections[cur_title] = "\n".join(cur_lines).strip()

    if "kit version" in sections and sections["kit version"]:
        out["kit_version"] = sections["kit version"].splitlines()[0].strip()

    if "scope" in sections and sections["scope"]:
        scope_paras = [
            f"<p>{_clean_md_inline(p.strip())}</p>"
            for p in re.split(r'\n\s*\n', sections["scope"])
            if p.strip()
        ]
        out["scope_html"] = "\n".join(scope_paras)

    bug_sec = sections.get("bug fixes", "")
    if bug_sec:
        for line in bug_sec.splitlines():
            s = line.strip()
            if (
                not s.startswith("|")
                or re.match(r'^\|\s*(?:Identifier|Mantis\s+Number)\b', s, re.IGNORECASE)
                or re.match(r'^\|\s*-+', s)
            ):
                continue
            cols = _split_md_table_row(s)
            if len(cols) >= 2:
                id_col, desc_col = cols[0], cols[1]
                mm = _MANTIS_RE.search(id_col)
                out["bug_fixes"].append({
                    "id_html": _clean_md_inline(id_col),
                    "mantis_id": mm.group(1) if mm else "",
                    "mantis_url": mm.group(2) if mm else "",
                    "desc_html": _clean_md_inline(desc_col),
                })

        # Specific notes bullets
        m_notes = re.search(r'(?im)^Specific notes.*?:([\s\S]+)$', bug_sec)
        if m_notes:
            for nline in m_notes.group(1).splitlines():
                ns = nline.strip()
                if ns.startswith("- ") or ns.startswith("* "):
                    out["specific_notes_html"].append(_clean_md_inline(ns[2:].strip()))

    return out


def _md_block_to_html(md_text: str) -> str:
    """Convert a simple Markdown section (paragraphs + ``` code blocks) into HTML."""
    parts: List[str] = []
    # Split fenced code blocks
    tokens = re.split(r'(```[\s\S]*?```)', md_text or "")
    for tok in tokens:
        if not tok.strip():
            continue
        if tok.startswith("```") and tok.endswith("```"):
            inner = re.sub(r'^```[a-zA-Z0-9_-]*\r?\n?', '', tok[:-3]).strip("\r\n")
            parts.append(f'<pre class="compat-code-block"><code>{html.escape(inner)}</code></pre>')
        else:
            for para in re.split(r'\n\s*\n', tok):
                p = para.strip()
                if p:
                    parts.append(f'<p>{_clean_md_inline(p)}</p>')
    return "\n".join(parts)


def parse_compat_readme(md_path: Path) -> Dict[str, str]:
    """Parse `compat/README.md` into structured HTML sections for `migration_guide.html`."""
    if not md_path.is_file():
        return {}
    text = md_path.read_text(encoding="utf-8", errors="ignore")
    sections: Dict[str, str] = {}
    cur_title = ""
    cur_lines: List[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and re.match(r'^#\s+[^#]', line):
            if cur_title:
                sections[cur_title] = "\n".join(cur_lines).strip()
            cur_title = line.lstrip("#").strip().lower()
            cur_lines = []
        else:
            cur_lines.append(line)
    if cur_title:
        sections[cur_title] = "\n".join(cur_lines).strip()

    return {
        "kit_version": sections.get("kit version", "").strip(),
        "purpose_html": _md_block_to_html(sections.get("purpose", "")),
        "compiling_html": _md_block_to_html(sections.get("compiling", "")),
        "packer_html": _md_block_to_html(sections.get("packer usage", "")),
        "sequence_base_html": _md_block_to_html(sections.get("sequence base usage", "")),
    }


def load_all_release_docs(version_order: Optional[List[str]] = None) -> Dict[str, Any]:
    """Load all release notes, IEEE deviations, and compat guide across `uvm-versions/*/`."""
    order = version_order or DEFAULT_VERSION_ORDER
    versions_data: List[Dict[str, Any]] = []
    symbol_deviations: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    compat_data: Dict[str, str] = {}

    for ver_id in order:
        vdir = UVM_VERSIONS_DIR / ver_id
        if not vdir.is_dir():
            continue
        readme_info = parse_release_readme(ver_id, vdir / "README.md")
        deviations = parse_deviations(ver_id, vdir / "DEVIATIONS.md")
        compat_path = vdir / "compat" / "README.md"
        if not compat_data and compat_path.is_file():
            compat_data = parse_compat_readme(compat_path)

        for dev in deviations:
            entry = {
                "num": dev["num"],
                "mantis": dev["mantis_id"],
                "url": dev["mantis_url"],
                "clause": dev["clause"],
                "summary": dev["summary"],
                "body_html": dev["body_html"],
            }
            for sym in dev["symbols"]:
                by_ver = symbol_deviations.setdefault(sym, {})
                lst = by_ver.setdefault(ver_id, [])
                if not any(x["mantis"] == entry["mantis"] and x["summary"] == entry["summary"] for x in lst):
                    lst.append(entry)

        versions_data.append({
            "version": ver_id,
            "kit_version": readme_info["kit_version"],
            "scope_html": readme_info["scope_html"],
            "bug_fixes": readme_info["bug_fixes"],
            "specific_notes_html": readme_info["specific_notes_html"],
            "deviations": deviations,
            "has_compat": compat_path.is_file(),
        })

    return {
        "versions": versions_data,
        "symbol_deviations": symbol_deviations,
        "compat": compat_data,
    }
