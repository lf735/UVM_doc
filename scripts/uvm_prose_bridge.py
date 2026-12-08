#!/usr/bin/env python3
"""
UVM Prose Bridge:
1. Extracts clean, sanitized NaturalDocs prose from UVM 1.2 (Apache 2.0) for classes,
   class members, macros, variables, types, and ports.
2. Extracts native NaturalDocs prose from IEEE 1800.2 uvm-core releases (e.g. @uvm-accellera / @uvm-contrib).
3. Resolves hybrid documentation descriptions with clear provenance badges.
"""

import html
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent
UVM12_DOCS_FILES = BASE_DIR / "uvm-versions" / "uvm-1.2" / "docs" / "html" / "files"

TOPIC_SPLIT_RE = re.compile(
    r'(<div\s+class="?(?:CClass|CMethod|CMacro|CVariable|CPort|CType|CEnumeration|CConstant|CSection)"?[^>]*>)'
)
NAME_RE = re.compile(r'<h[123]\b[^>]*>[\s\S]*?<a\b[^>]*name="([^"]+)"', re.IGNORECASE)
CBODY_RE = re.compile(
    r'<div\s+class="?CBody"?[^>]*>([\s\S]*?)(?=<!--START_ND_SUMMARY|<div\s+class="?CTopic|<div\s+class="?C(?:Class|Method|Macro|Variable|Port|Type|Enumeration|Constant|Section|Group)"?|<!--CONTENT\s+index=|<div\s+class="?Summary"?|</div>\s*</div>\s*(?:<!--|$))',
    re.IGNORECASE,
)


_ND_XREF_RE = re.compile(r'&lt;(`?[A-Za-z_][A-Za-z0-9_:#(). ,*]*)&gt;')
_ND_UNCLOSED_MACRO_XREF_RE = re.compile(r'&lt;(`uvm_[A-Za-z0-9_]+)(?=\s+macro\b)')
_SV_MACRO_RE = re.compile(r'(?<!`)`(uvm_[A-Za-z0-9_*]+)(?!`)')
_ND_TILDE_APOS_RE = re.compile(r'~([A-Za-z0-9_$.:#()*,/-]+)(&#x27;s|\'s)~')
_ND_TILDE_RE = re.compile(r'~([^\s~][^~]{0,120}?[^\s~]|[^\s~])~')
_ND_HEADER_PREFIX_RE = re.compile(
    r'^(?:Class|Function|Task|Method|Macro|Variable|Var|Property|Properties|Port|Type|Typedef|Parameter|Parameters|'
    r'Enum|Enumeration|Constant|Constants|Group|Topic|Section|Title|Interface|Package|File)\s*(?::|--?)\s*'
    r'(?:NODOCS\s*(?::|--?)\s*)?',
    re.IGNORECASE,
)
_ND_HEADER_NAME_RE = re.compile(
    r'^(?:`?[A-Za-z_][A-Za-z0-9_:*]*(?:\(\s*\))?|[A-Za-z0-9_ ./-]+(?=\n|$))'
)


def _apply_outside_code_tags(html_fragment: str, fn) -> str:
    """Apply transform `fn` only to HTML text segments outside <code>/<pre>/<a> tags."""
    parts = re.split(r'(<(?:code|pre|a)\b[^>]*>[\s\S]*?</(?:code|pre|a)>|<[^>]+>)', html_fragment, flags=re.IGNORECASE)
    out = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            out.append(part)
        else:
            out.append(fn(part))
    return "".join(out)


def _replace_nd_xrefs_in_text(text: str) -> str:
    text = _ND_XREF_RE.sub(r'<code>\1</code>', text)
    text = _SV_MACRO_RE.sub(r'<code>`\1</code>', text)
    text = re.sub(r'`([^`\n]+)`', r'<code>\1</code>', text)
    text = _ND_TILDE_APOS_RE.sub(r'<code>\1</code>\2', text)
    text = _ND_TILDE_RE.sub(r'<code>\1</code>', text)
    return text


def _split_inline_alpha_items(inner_html: str, upper: bool = False) -> Optional[Tuple[str, list[str]]]:
    """Split an inline sequential `a) ... b) ... c) ...` list inside paragraph HTML (outside code/a tags)."""
    start_ord = ord('A' if upper else 'a')
    end_ord = ord('Z' if upper else 'z')

    # Tokenize into protected tags vs plain text segments so we never split inside <code>a)</code>
    tokens = re.split(r'(<(?:code|pre|a)\b[^>]*>[\s\S]*?</(?:code|pre|a)>|<[^>]+>)', inner_html, flags=re.IGNORECASE)
    # Build plain-only index mapping or scan segments sequentially
    expected_code = start_ord
    matches: list[Tuple[int, int, int]] = []  # (token_idx, start_in_tok, end_in_tok)

    for t_idx, tok in enumerate(tokens):
        if t_idx % 2 == 1:
            continue
        pos = 0
        while expected_code <= end_ord:
            ch = chr(expected_code)
            pat = re.compile(r'(?:^|(?<=\s))' + re.escape(ch) + r'\)\s+')
            m = pat.search(tok, pos)
            if not m:
                break
            matches.append((t_idx, m.start(), m.end()))
            pos = m.end()
            expected_code += 1

    if len(matches) < 2:
        return None

    # Reconstruct lead-in and per-item HTML slices cleanly
    # Flatten into (is_marker, idx_or_text)
    pieces_before: list[str] = []
    items: list[str] = []
    cur_buf: list[str] = []
    match_ptr = 0
    started = False

    for t_idx, tok in enumerate(tokens):
        if t_idx % 2 == 1:
            if started:
                cur_buf.append(tok)
            else:
                pieces_before.append(tok)
            continue
        cursor = 0
        while match_ptr < len(matches) and matches[match_ptr][0] == t_idx:
            _, ms, me = matches[match_ptr]
            seg = tok[cursor:ms]
            if started:
                cur_buf.append(seg)
                items.append("".join(cur_buf).strip())
                cur_buf = []
            else:
                pieces_before.append(seg)
                started = True
            cursor = me
            match_ptr += 1
        tail = tok[cursor:]
        if started:
            cur_buf.append(tail)
        else:
            pieces_before.append(tail)

    if started:
        items.append("".join(cur_buf).strip())

    lead = "".join(pieces_before).strip()
    return lead, [it for it in items if it]


def _convert_inline_alpha_paragraphs(html_fragment: str) -> str:
    """Convert `<p>a) ... b) ... c) ...</p>` paragraphs into `<ol type="a"><li>...</li></ol>`."""
    def _repl(m: re.Match) -> str:
        inner = m.group(1)
        res = _split_inline_alpha_items(inner, upper=False)
        list_type = "a"
        if res is None:
            res = _split_inline_alpha_items(inner, upper=True)
            list_type = "A"
        if res is None:
            return m.group(0)
        lead, items = res
        out = ""
        if lead:
            out += f"<p>{lead}</p>"
        out += f'<ol type="{list_type}">' + "".join(f"<li>{it}</li>" for it in items) + "</ol>"
        return out

    return re.sub(r'<p\b[^>]*>([\s\S]*?)</p>', _repl, html_fragment, flags=re.IGNORECASE)


def _sanitize_nd_cbody(raw_cbody: str) -> str:
    """Clean NaturalDocs CBody HTML for safe embedding inside hybrid 1800.2 doc pages."""
    if not raw_cbody:
        return ""
    body = raw_cbody
    # Remove any embedded summary block
    body = re.sub(r'<!--START_ND_SUMMARY[\s\S]*?<!--END_ND_SUMMARY-->', '', body, flags=re.IGNORECASE)
    # Remove ND hover tooltip attributes and synthetic ids
    body = re.sub(r'\s+id="?link\d+"?', '', body)
    body = re.sub(r'\s+onMouse(?:Over|Out)="[^"]*"', '', body, flags=re.IGNORECASE)
    # Strip @uvm-* boilerplate, bare Topic/Group headers, and separator lines inside CBody
    body = re.sub(r'<p>@uvm-(?:ieee|accellera|contrib|compat)\b[^<]*</p>', '', body, flags=re.IGNORECASE)
    body = re.sub(r'<p>\s*(?:Topic|Group)\s*:\s*[^<]*</p>', '', body, flags=re.IGNORECASE)
    body = re.sub(r'<p>\s*[=\-_~#*|/\s]{3,}\s*</p>', '', body)
    # Neutralize NaturalDocs cross-file links into clean inline code spans so no dead/wrong-version hrefs leak
    body = re.sub(r'<a\b[^>]*class="?L[A-Za-z]+"?[^>]*>([\s\S]*?)</a>', r'<code>\1</code>', body, flags=re.IGNORECASE)
    body = re.sub(r'<a\b[^>]*href="[^"]*-(?:svh|sv|txt)\.html[^"]*"[^>]*>([\s\S]*?)</a>', r'<code>\1</code>', body, flags=re.IGNORECASE)
    # Convert unresolved <symbol> cross-refs and ~mono~ spans outside HTML tags/code blocks
    body = _apply_outside_code_tags(body, _replace_nd_xrefs_in_text)
    # Convert inline a) b) c) sequences inside <p> into <ol type="a">
    body = _convert_inline_alpha_paragraphs(body)
    # Strip trailing unmatched </div> tags left by NaturalDocs nesting
    body = re.sub(r'(?:</div>\s*)+$', '', body).strip()
    # Check meaningful text content
    text_only = html.unescape(re.sub(r'<[^>]+>', ' ', body)).strip()
    text_only = re.sub(r'\s+', ' ', text_only)
    if not text_only or len(text_only) < 3:
        return ""
    low = text_only.lower()
    if 'copyright' in low and 'all rights reserved' in low and len(text_only) < 350:
        return ""
    if (
        'the library implements the following public api beyond what is documented in 1800.2' in low
        and len(text_only) < 120
    ):
        return ""
    return body


def _parse_nd_files_dir(files_dir: Path) -> Dict[str, Dict[Any, str]]:
    """Index all NaturalDocs HTML files under a docs/html/files directory."""
    classes_map: Dict[str, str] = {}
    members_map: Dict[Tuple[str, str], str] = {}
    globals_map: Dict[str, str] = {}

    if not files_dir.is_dir():
        return {"classes": classes_map, "members": members_map, "globals": globals_map}

    for html_file in sorted(files_dir.rglob("*.html")):
        try:
            raw = html_file.read_text(encoding="latin-1", errors="replace")
        except Exception:
            continue

        # Split around <!--CONTENT index=N --> blocks which NaturalDocs emits cleanly per topic
        blocks = re.split(r'<!--CONTENT\s+index=\d+\s*-->', raw)
        current_class = ""
        for blk in blocks[1:]:
            cls_m = re.match(r'\s*<div\s+class="?(C[A-Za-z]+)"?', blk)
            if not cls_m:
                continue
            topic_kind = cls_m.group(1)
            name_m = NAME_RE.search(blk)
            if not name_m:
                continue
            anchor = html.unescape(name_m.group(1)).strip()
            # Extract CBody up to START_ND_SUMMARY or end of topic wrapper
            cbody_pos = re.search(r'<div\s+class="?CBody"?[^>]*>', blk, re.IGNORECASE)
            if not cbody_pos:
                continue
            tail = blk[cbody_pos.end():]
            end_m = re.search(r'<!--START_ND_SUMMARY|<!--\s*CONTENT\s+index=|</div><!--Content-->', tail, re.IGNORECASE)
            raw_body = tail[:end_m.start()] if end_m else tail
            # Remove closing </div></div></div> of CTopic/C* wrapper when no START_ND_SUMMARY
            if not end_m:
                raw_body = re.sub(r'</div>\s*</div>\s*</div>\s*$', '', raw_body)
            clean_body = _sanitize_nd_cbody(raw_body)
            if not clean_body:
                if topic_kind == "CClass":
                    current_class = anchor
                continue

            if topic_kind == "CClass":
                current_class = anchor
                classes_map.setdefault(anchor, clean_body)
            elif '.' in anchor:
                cls_part, mem_part = anchor.split('.', 1)
                members_map.setdefault((cls_part, mem_part), clean_body)
                globals_map.setdefault(mem_part, clean_body)
            else:
                if topic_kind in ("CMethod", "CVariable", "CPort", "CType", "CEnumeration", "CConstant") and current_class:
                    members_map.setdefault((current_class, anchor), clean_body)
                globals_map.setdefault(anchor, clean_body)

    return {"classes": classes_map, "members": members_map, "globals": globals_map}


@lru_cache(maxsize=1)
def get_uvm12_prose_index() -> Dict[str, Dict[Any, str]]:
    """Cached UVM 1.2 NaturalDocs prose dictionary."""
    return _parse_nd_files_dir(UVM12_DOCS_FILES)


def get_native_nd_prose_index(source_root: Path) -> Dict[str, Dict[Any, str]]:
    """Parse native NaturalDocs prose bundled in an IEEE 1800.2 distribution."""
    return _parse_nd_files_dir(source_root / "docs" / "html" / "files")


def _format_inline_nd_markdown(
    raw_text: str,
    xref_resolver: Optional[Callable[[str, Optional[str]], Optional[Tuple[str, str]]]] = None,
    owner_cls: Optional[str] = None,
    root_rel: str = "../../",
) -> str:
    """Format inline Markdown and NaturalDocs tokens (backticks, ~mono~, *bold*, _u_, <xref>)."""
    escaped = html.escape(raw_text)
    code_tokens: list[str] = []

    def _stash_xref(match: re.Match) -> str:
        idx = len(code_tokens)
        sym_escaped = match.group(1)
        if xref_resolver is not None:
            resolved = xref_resolver(html.unescape(sym_escaped), owner_cls)
            if resolved:
                doc_rel, anchor = resolved
                anchor_part = f"#{anchor}" if anchor else ""
                doc_href = f"docs_view/{doc_rel}{anchor_part}"
                href = f"{root_rel}{doc_href}"
                code_tokens.append(
                    f'<a href="{html.escape(href, quote=True)}" class="nd-xref-link" '
                    f'data-doc-href="{html.escape(doc_href, quote=True)}">{sym_escaped}</a>'
                )
                return f"\x00CODE{idx}\x00"
        code_tokens.append(f"<code>{sym_escaped}</code>")
        return f"\x00CODE{idx}\x00"

    def _stash_sv_macro(match: re.Match) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>`{match.group(1)}</code>")
        return f"\x00CODE{idx}\x00"

    def _stash_code(match: re.Match) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{match.group(1)}</code>")
        return f"\x00CODE{idx}\x00"

    # 1. NaturalDocs <symbol> / <`macro> cross-references first
    escaped = _ND_XREF_RE.sub(_stash_xref, escaped)
    escaped = _ND_UNCLOSED_MACRO_XREF_RE.sub(_stash_xref, escaped)
    # 2. Unclosed SystemVerilog macro calls like `uvm_field_* before backtick pairing
    escaped = _SV_MACRO_RE.sub(_stash_sv_macro, escaped)
    # 3. Inline Markdown backtick spans
    escaped = re.sub(r'`([^`\n]+)`', _stash_code, escaped)

    # 4. NaturalDocs ~identifier~ (including ~object's~)
    def _stash_tilde_apos(match: re.Match) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{match.group(1)}</code>{match.group(2)}")
        return f"\x00CODE{idx}\x00"

    def _stash_tilde(match: re.Match) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{match.group(1)}</code>")
        return f"\x00CODE{idx}\x00"

    escaped = _ND_TILDE_APOS_RE.sub(_stash_tilde_apos, escaped)
    escaped = _ND_TILDE_RE.sub(_stash_tilde, escaped)

    # Bold & Underline (NaturalDocs: *text* is bold, _text_ is underline; **text** also bold)
    escaped = re.sub(r'\*\*([^*\n]+)\*\*', r'<strong>\1</strong>', escaped)
    escaped = re.sub(r'(^|[\s(\[])\*([^*\s\n](?:[^*\n]*?[^*\s\n])?)\*(?=[\s.,;:!?)\]]|$)', r'\1<strong>\2</strong>', escaped)
    escaped = re.sub(r'(^|[\s(\[])_([^_\s\n](?:[^_\n]*?[^_\s\n])?)_(?=[\s.,;:!?)\]]|$)', r'\1<u>\2</u>', escaped)

    # Auto-link bare http(s) URLs outside code tokens
    escaped = re.sub(
        r'(https?://[^\s<>"\'\x00]+[^\s<>"\'\x00.,;:!?)])',
        r'<a href="\1" target="_blank" rel="noopener">\1</a>',
        escaped,
    )

    for idx, val in enumerate(code_tokens):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", val)
    return escaped


def _strip_nd_headers(txt: str) -> str:
    """Strip NaturalDocs declaration headers such as `Class -- NODOCS -- name` from AST comments."""
    cleaned_lines = []
    for line in txt.splitlines():
        s = line.strip()
        if re.match(r'^[=\-_~#*|/\s]{3,}$', s):
            continue
        if re.match(r'^@uvm-(?:ieee|accellera|contrib|compat)\b', s, re.IGNORECASE):
            continue
        m = _ND_HEADER_PREFIX_RE.match(s)
        if m:
            # If the header explicitly carries NODOCS, the entire line is a NaturalDocs title/declaration
            if re.search(r'\bNODOCS\b', m.group(0), re.IGNORECASE):
                continue
            rest = s[m.end():].strip()
            # Strip balanced #(...) type parameters and optional () if present
            if rest.startswith('#'):
                pass
            nm = _ND_HEADER_NAME_RE.match(rest)
            if nm:
                rest = rest[nm.end():].strip()
                if rest.startswith('#'):
                    # Consume balanced #(...)
                    paren_idx = rest.find('(')
                    if paren_idx != -1:
                        depth = 0
                        end_idx = -1
                        for idx, ch in enumerate(rest[paren_idx:], start=paren_idx):
                            if ch == '(':
                                depth += 1
                            elif ch == ')':
                                depth -= 1
                                if depth == 0:
                                    end_idx = idx + 1
                                    break
                        if end_idx != -1:
                            rest = rest[end_idx:].strip()
            if rest:
                cleaned_lines.append(rest)
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip()


_ND_HEADING_LINE_RE = re.compile(r'^[A-Z][A-Za-z0-9 /()_-]{1,44}:\s*$')
_ND_BULLET_LINE_RE = re.compile(r'^(?:[-*o+])\s+(\S.*)$')
_ND_DEFLIST_LINE_RE = re.compile(r'^([A-Za-z0-9_`~<>.()\[\]#]+(?:\s+[A-Za-z0-9_`~<>.()\[\]#]+){0,2})\s+-\s+(\S.*)$')


def _format_ast_doc_html(
    ast_doc: Optional[Dict[str, Any]],
    xref_resolver: Optional[Callable[[str, Optional[str]], Optional[Tuple[str, str]]]] = None,
    owner_cls: Optional[str] = None,
    root_rel: str = "../../",
) -> str:
    """Render raw AST docstring comments into NaturalDocs-compliant HTML."""
    def _fmt_inline(text: str) -> str:
        return _format_inline_nd_markdown(
            text,
            xref_resolver=xref_resolver,
            owner_cls=owner_cls,
            root_rel=root_rel,
        )
    if not ast_doc:
        return ""
    txt = (ast_doc.get("full_text") or ast_doc.get("summary") or "").strip()
    if not txt:
        return ""
    # Skip legal / pure marker snippets
    low = txt.lower()
    if ("copyright" in low and "all rights reserved" in low) or low.startswith("@uvm-"):
        return ""

    txt = _strip_nd_headers(txt)
    if not txt:
        return ""

    lines = txt.splitlines()
    blocks: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        raw_line = lines[i]
        stripped = raw_line.strip()
        if not stripped:
            i += 1
            continue

        # 1. Fenced code block ```...``` or NaturalDocs (start code)...(end)
        if stripped.startswith("```") or re.match(r'^\((?:start\s+)?code\)$', stripped, re.IGNORECASE):
            is_fence = stripped.startswith("```")
            code_lines = []
            i += 1
            while i < n:
                cur = lines[i]
                cur_s = cur.strip()
                if is_fence and cur_s.startswith("```"):
                    i += 1
                    break
                if (not is_fence) and re.match(r'^\(end(?:\s+code)?\)$', cur_s, re.IGNORECASE):
                    i += 1
                    break
                code_lines.append(cur)
                i += 1
            code_txt = html.escape("\n".join(code_lines).strip("\n"))
            if code_txt:
                blocks.append(f"<pre>{code_txt}</pre>")
            continue

        # 1b. Markdown pipe table OR NaturalDocs `|` code / ASCII-diagram block
        if stripped.startswith("|"):
            # Check for GFM Markdown pipe table: | h1 | h2 |\n| --- | --- |
            if (
                i + 1 < n
                and "|" in stripped[1:]
                and re.match(r'^\|(?:\s*:?-{2,}:?\s*\|)+\s*$', lines[i + 1].strip())
            ):
                def _split_pipe_row(row_s: str) -> list[str]:
                    s = row_s.strip()
                    if s.startswith("|"):
                        s = s[1:]
                    if s.endswith("|"):
                        s = s[:-1]
                    return [c.strip() for c in s.split("|")]

                headers = _split_pipe_row(stripped)
                i += 2  # skip header + separator
                body_rows = []
                while i < n:
                    rs = lines[i].strip()
                    if not rs.startswith("|") or "|" not in rs[1:]:
                        break
                    body_rows.append(_split_pipe_row(rs))
                    i += 1
                thead = "<thead><tr>" + "".join(f"<th>{_fmt_inline(h)}</th>" for h in headers) + "</tr></thead>"
                tbody = "<tbody>" + "".join(
                    "<tr>" + "".join(f"<td>{_fmt_inline(c)}</td>" for c in row) + "</tr>"
                    for row in body_rows
                ) + "</tbody>"
                blocks.append(f'<div class="mig-table-wrap"><table class="mig-table">{thead}{tbody}</table></div>')
                continue

            # NaturalDocs `|` preformatted code / ASCII diagram block
            nd_code_lines = []
            while i < n and lines[i].strip().startswith("|"):
                cleaned_l = re.sub(r'^\s*\| ?', '', lines[i])
                nd_code_lines.append(cleaned_l)
                i += 1
            code_txt = html.escape("\n".join(nd_code_lines).strip("\n"))
            if code_txt:
                blocks.append(f"<pre>{code_txt}</pre>")
            continue

        # 1c. NaturalDocs `>` code-line prefix block
        if stripped.startswith(">"):
            nd_gt_lines = []
            while i < n and lines[i].strip().startswith(">"):
                cleaned_l = re.sub(r'^\s*> ?', '', lines[i])
                nd_gt_lines.append(cleaned_l)
                i += 1
            code_txt = html.escape("\n".join(nd_gt_lines).strip("\n"))
            if code_txt:
                blocks.append(f"<pre>{code_txt}</pre>")
            continue

        # 2. Markdown heading (# Title)
        hm = re.match(r'^#{1,6}\s+(.+)$', stripped)
        if hm:
            blocks.append(f'<h4 class="CHeading">{_fmt_inline(hm.group(1).strip())}</h4>')
            i += 1
            continue

        # 3. Unordered / bullet list (- item, * item, o item, + item)
        if _ND_BULLET_LINE_RE.match(stripped):
            items_html = []
            while i < n:
                cur_s = lines[i].strip()
                lm = _ND_BULLET_LINE_RE.match(cur_s)
                if lm:
                    item_parts = [lm.group(1).strip()]
                    i += 1
                    while i < n:
                        nxt_s = lines[i].strip()
                        if (
                            not nxt_s
                            or _ND_BULLET_LINE_RE.match(nxt_s)
                            or re.match(r'^\d+[.)]\s+\S', nxt_s)
                            or nxt_s.startswith("```")
                            or nxt_s.startswith("|")
                            or nxt_s.startswith(">")
                            or re.match(r'^#{1,6}\s+', nxt_s)
                            or _ND_HEADING_LINE_RE.match(nxt_s)
                        ):
                            break
                        item_parts.append(nxt_s)
                        i += 1
                    items_html.append(f"<li>{_fmt_inline(' '.join(item_parts))}</li>")
                else:
                    break
            blocks.append(f"<ul>{''.join(items_html)}</ul>")
            continue

        # 4. Ordered list (1. item / a) item)
        if re.match(r'^\d+[.)]\s+\S', stripped):
            items_html = []
            while i < n:
                cur_s = lines[i].strip()
                lm = re.match(r'^\d+[.)]\s+(.+)$', cur_s)
                if lm:
                    item_parts = [lm.group(1).strip()]
                    i += 1
                    while i < n:
                        nxt_s = lines[i].strip()
                        if (
                            not nxt_s
                            or re.match(r'^\d+[.)]\s+\S', nxt_s)
                            or re.match(r'^[a-zA-Z]\)\s+\S', nxt_s)
                            or _ND_BULLET_LINE_RE.match(nxt_s)
                            or nxt_s.startswith("```")
                            or nxt_s.startswith("|")
                            or nxt_s.startswith(">")
                            or re.match(r'^#{1,6}\s+', nxt_s)
                            or _ND_HEADING_LINE_RE.match(nxt_s)
                        ):
                            break
                        item_parts.append(nxt_s)
                        i += 1
                    items_html.append(f"<li>{_fmt_inline(' '.join(item_parts))}</li>")
                else:
                    break
            blocks.append(f"<ol>{''.join(items_html)}</ol>")
            continue

        # 4b. Alphabetical ordered list (a) item, b) item, ...)
        am0 = re.match(r'^([a-zA-Z])\)\s+\S', stripped)
        if am0 and am0.group(1) in ('a', 'A'):
            list_type = 'A' if am0.group(1).isupper() else 'a'
            items_html = []
            while i < n:
                cur_s = lines[i].strip()
                lm = re.match(r'^[a-zA-Z]\)\s+(.+)$', cur_s)
                if lm:
                    item_parts = [lm.group(1).strip()]
                    i += 1
                    while i < n:
                        nxt_s = lines[i].strip()
                        if (
                            not nxt_s
                            or re.match(r'^[a-zA-Z]\)\s+\S', nxt_s)
                            or re.match(r'^\d+[.)]\s+\S', nxt_s)
                            or _ND_BULLET_LINE_RE.match(nxt_s)
                            or nxt_s.startswith("```")
                            or nxt_s.startswith("|")
                            or nxt_s.startswith(">")
                            or re.match(r'^#{1,6}\s+', nxt_s)
                            or _ND_HEADING_LINE_RE.match(nxt_s)
                        ):
                            break
                        item_parts.append(nxt_s)
                        i += 1
                    items_html.append(f"<li>{_fmt_inline(' '.join(item_parts))}</li>")
                else:
                    break
            blocks.append(f'<ol type="{list_type}">{"".join(items_html)}</ol>')
            continue

        # 4c. NaturalDocs Definition List (term - description)
        if _ND_DEFLIST_LINE_RE.match(stripped):
            dl_rows = []
            while i < n:
                cur_s = lines[i].strip()
                dm = _ND_DEFLIST_LINE_RE.match(cur_s)
                if dm:
                    term = dm.group(1).strip()
                    desc_parts = [dm.group(2).strip()]
                    i += 1
                    while i < n:
                        nxt_s = lines[i].strip()
                        if (
                            not nxt_s
                            or _ND_DEFLIST_LINE_RE.match(nxt_s)
                            or _ND_BULLET_LINE_RE.match(nxt_s)
                            or re.match(r'^\d+[.)]\s+\S', nxt_s)
                            or nxt_s.startswith("```")
                            or nxt_s.startswith("|")
                            or nxt_s.startswith(">")
                            or re.match(r'^#{1,6}\s+', nxt_s)
                            or _ND_HEADING_LINE_RE.match(nxt_s)
                        ):
                            break
                        desc_parts.append(nxt_s)
                        i += 1
                    dl_rows.append(
                        f'<tr><td class="CDLEntry">{_fmt_inline(term)}</td>'
                        f'<td class="CDLDescription">{_fmt_inline(" ".join(desc_parts))}</td></tr>'
                    )
                else:
                    break
            blocks.append(f'<table border="0" cellspacing="0" cellpadding="0" class="CDescriptionList">{"".join(dl_rows)}</table>')
            continue

        # 5. NaturalDocs section heading (Heading:)
        if _ND_HEADING_LINE_RE.match(stripped):
            heading_txt = stripped[:-1].strip()
            blocks.append(f'<h4 class="CHeading">{_fmt_inline(heading_txt)}</h4>')
            i += 1
            continue

        # 6. Regular paragraph
        para_lines = [stripped]
        i += 1
        while i < n:
            nxt_s = lines[i].strip()
            if (
                not nxt_s
                or nxt_s.startswith("```")
                or nxt_s.startswith("|")
                or nxt_s.startswith(">")
                or re.match(r'^\((?:start\s+)?code\)$', nxt_s, re.IGNORECASE)
                or re.match(r'^#{1,6}\s+', nxt_s)
                or _ND_BULLET_LINE_RE.match(nxt_s)
                or re.match(r'^\d+[.)]\s+\S', nxt_s)
                or re.match(r'^[aA]\)\s+\S', nxt_s)
                or _ND_DEFLIST_LINE_RE.match(nxt_s)
                or _ND_HEADING_LINE_RE.match(nxt_s)
            ):
                break
            para_lines.append(nxt_s)
            i += 1
        blocks.append(_convert_inline_alpha_paragraphs(f"<p>{_fmt_inline(' '.join(para_lines))}</p>"))

    return "".join(blocks)


def _linkify_nd_code_xrefs(
    html_str: str,
    xref_resolver: Optional[Callable[[str, Optional[str]], Optional[Tuple[str, str]]]] = None,
    owner_cls: Optional[str] = None,
    root_rel: str = "../../",
) -> str:
    """Restore clickable doc links for resolved `<code>symbol</code>` spans outside `<pre>` blocks."""
    if not html_str or xref_resolver is None:
        return html_str

    parts = re.split(r'(<pre\b[^>]*>[\s\S]*?</pre>|<a\b[^>]*>[\s\S]*?</a>)', html_str, flags=re.IGNORECASE)
    for idx in range(0, len(parts), 2):
        def _repl(m: re.Match) -> str:
            inner = m.group(1)
            if "<" in inner or ">" in inner or len(inner) > 90:
                return m.group(0)
            resolved = xref_resolver(html.unescape(inner), owner_cls)
            if not resolved:
                return m.group(0)
            doc_rel, anchor = resolved
            anchor_part = f"#{anchor}" if anchor else ""
            doc_href = f"docs_view/{doc_rel}{anchor_part}"
            href = f"{root_rel}{doc_href}"
            return (
                f'<a href="{html.escape(href, quote=True)}" class="nd-xref-link" '
                f'data-doc-href="{html.escape(doc_href, quote=True)}">{inner}</a>'
            )

        parts[idx] = re.sub(r'<code>([^<]+)</code>', _repl, parts[idx])
    return "".join(parts)


def resolve_hybrid_description(
    kind: str,
    name: str,
    owner_cls: Optional[str],
    ast_doc: Optional[Dict[str, Any]],
    native_nd: Dict[str, Dict[Any, str]],
    uvm12_nd: Dict[str, Dict[Any, str]],
    ieee_clause: Optional[str] = None,
    std_status: Optional[str] = None,
    xref_resolver: Optional[Callable[[str, Optional[str]], Optional[Tuple[str, str]]]] = None,
    root_rel: str = "../../",
) -> Tuple[str, str]:
    """
    Resolve the best documentation HTML for an IEEE 1800.2 symbol.
    Returns: (body_html, source_kind) where source_kind in {'native', 'ast', 'uvm12', 'none'}.
    """
    # 1. Native NaturalDocs prose in this release (e.g. Accellera extensions / overviews)
    native_html = ""
    if kind == "class":
        native_html = native_nd["classes"].get(name, "") or native_nd["globals"].get(name, "")
    elif owner_cls:
        native_html = native_nd["members"].get((owner_cls, name), "")
    else:
        native_html = native_nd["globals"].get(name, "")

    ast_html = _format_ast_doc_html(
        ast_doc,
        xref_resolver=xref_resolver,
        owner_cls=owner_cls or (name if kind == "class" else None),
        root_rel=root_rel,
    )

    if native_html:
        # Prefer AST NODOCS prose when Accellera's native NaturalDocs only contains a short section stub
        nat_plain = re.sub(r'<[^>]+>', '', native_html).strip()
        ast_plain = re.sub(r'<[^>]+>', '', ast_html).strip() if ast_html else ""
        if ast_html and len(ast_plain) > len(nat_plain) + 30:
            return ast_html, "ast"
        return _linkify_nd_code_xrefs(
            native_html,
            xref_resolver=xref_resolver,
            owner_cls=owner_cls or (name if kind == "class" else None),
            root_rel=root_rel,
        ), "native"

    # 2. Meaningful docstring extracted directly from this release's source code
    if ast_html:
        return ast_html, "ast"

    # 3. Inherited prose from UVM 1.2 (Apache 2.0), clearly badged with IEEE reference note
    uvm12_html = ""
    if kind == "class":
        uvm12_html = uvm12_nd["classes"].get(name, "") or uvm12_nd["globals"].get(name, "")
    elif owner_cls:
        uvm12_html = uvm12_nd["members"].get((owner_cls, name), "")
    else:
        uvm12_html = uvm12_nd["globals"].get(name, "")

    if uvm12_html:
        uvm12_linked = _linkify_nd_code_xrefs(
            uvm12_html,
            xref_resolver=xref_resolver,
            owner_cls=owner_cls or (name if kind == "class" else None),
            root_rel=root_rel,
        )
        clause_note = (
            f" &middot; See <strong>{html.escape(ieee_clause)}</strong> for normative IEEE text"
            if ieee_clause
            else ""
        )
        wrapped = (
            f'<div class="uvm12-inherited-prose">'
            f'<div class="uvm12-prose-badge">Inherited description from UVM 1.2 (Apache 2.0){clause_note}</div>'
            f'<div class="uvm12-prose-body">{uvm12_linked}</div>'
            f'</div>'
        )
        return wrapped, "uvm12"

    return "", "none"


def extract_first_sentence_html(desc_html: str, fallback_html: str = "") -> str:
    """Extract the first sentence (preserving inline links/code) for NaturalDocs Summary rows."""
    if not desc_html or "undocumented-notice" in desc_html:
        return fallback_html

    body = desc_html
    m_uvm12 = re.search(r'<div\s+class=["\']uvm12-prose-body["\'][^>]*>([\s\S]*?)</div>\s*</div>\s*$', body)
    if m_uvm12:
        body = m_uvm12.group(1)

    p_m = re.search(r'<p\b[^>]*>([\s\S]*?)</p>', body, re.IGNORECASE)
    if not p_m:
        plain = re.sub(r'<[^>]+>', ' ', body).strip()
        plain = re.sub(r'\s+', ' ', plain)
        if not plain:
            return fallback_html
        sm = re.match(r'^(.+?[.!?])(?:\s|$)', plain)
        return html.escape(sm.group(1) if sm else plain)

    inner = p_m.group(1).strip()
    if not inner:
        return fallback_html

    # Walk tokens so we never split inside <a>...</a>, <code>...</code>, or HTML tags
    tokens = re.split(r'(<a\b[^>]*>[\s\S]*?</a>|<code\b[^>]*>[\s\S]*?</code>|<[^>]+>)', inner, flags=re.IGNORECASE)
    out = []
    for idx, tok in enumerate(tokens):
        if idx % 2 == 1:
            out.append(tok)
            continue
        # Find sentence end in plain text segment (avoid e.g. / i.e. / etc. / vs. / 1800.2)
        pos = 0
        found_end = None
        for m in re.finditer(r'([.!?])(?=\s|$)', tok):
            end_i = m.end(1)
            prefix = tok[:end_i].lower()
            if prefix.endswith(('e.g.', 'i.e.', 'etc.', 'vs.', 'fig.', 'sec.')):
                continue
            found_end = end_i
            break
        if found_end is not None:
            out.append(tok[:found_end])
            return "".join(out).strip()
        out.append(tok)

    res = "".join(out).strip()
    return res or fallback_html
