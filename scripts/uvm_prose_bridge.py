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
from typing import Any, Dict, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent
UVM12_DOCS_FILES = BASE_DIR / "uvm-1.2" / "docs" / "html" / "files"

TOPIC_SPLIT_RE = re.compile(
    r'(<div\s+class="?(?:CClass|CMethod|CMacro|CVariable|CPort|CType|CEnumeration|CConstant|CSection)"?[^>]*>)'
)
NAME_RE = re.compile(r'<h[123]\b[^>]*>[\s\S]*?<a\b[^>]*name="([^"]+)"', re.IGNORECASE)
CBODY_RE = re.compile(
    r'<div\s+class="?CBody"?[^>]*>([\s\S]*?)(?=<!--START_ND_SUMMARY|<div\s+class="?CTopic|<div\s+class="?C(?:Class|Method|Macro|Variable|Port|Type|Enumeration|Constant|Section|Group)"?|<!--CONTENT\s+index=|<div\s+class="?Summary"?|</div>\s*</div>\s*(?:<!--|$))',
    re.IGNORECASE,
)


_ND_XREF_RE = re.compile(r'&lt;(`?[A-Za-z_][A-Za-z0-9_:#(). ,*]*)&gt;')
_SV_MACRO_RE = re.compile(r'(?<!`)`(uvm_[A-Za-z0-9_*]+)(?!`)')
_ND_TILDE_APOS_RE = re.compile(r'~([A-Za-z0-9_$.:#()*,/-]+)(&#x27;s|\'s)~')
_ND_TILDE_RE = re.compile(r'~([^\s~][^~]{0,120}?[^\s~]|[^\s~])~')
_ND_HEADER_PREFIX_RE = re.compile(
    r'^(?:Class|Function|Task|Method|Macro|Variable|Var|Property|Properties|Port|Type|Typedef|'
    r'Enum|Enumeration|Constant|Constants|Group|Topic|Section|Title|Interface|Package|File)\s+--\s+'
    r'(?:NODOCS\s+--\s+)?'
    r'(?:[A-Za-z_][A-Za-z0-9_:]*\s*(?:#\s*\([^)]*\))?|[A-Za-z0-9_ ./-]+(?=\n|$))',
    re.IGNORECASE,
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
    # Strip @uvm-* boilerplate lines if repeated inside CBody
    body = re.sub(r'<p>@uvm-(?:ieee|accellera|contrib|compat)\b[^<]*</p>', '', body, flags=re.IGNORECASE)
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


def _format_inline_nd_markdown(raw_text: str) -> str:
    """Format inline Markdown and NaturalDocs tokens (backticks, ~mono~, **bold**, *em*, <xref>)."""
    escaped = html.escape(raw_text)
    code_tokens: list[str] = []

    def _stash_xref(match: re.Match) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{match.group(1)}</code>")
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

    # Bold & Italic Markdown
    escaped = re.sub(r'\*\*([^*\n]+)\*\*', r'<strong>\1</strong>', escaped)
    escaped = re.sub(r'(^|[\s(\[])\*([^*\s\n](?:[^*\n]*?[^*\s\n])?)\*(?=[\s.,;:!?)\]]|$)', r'\1<em>\2</em>', escaped)

    for idx, val in enumerate(code_tokens):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", val)
    return escaped


def _strip_nd_headers(txt: str) -> str:
    """Strip NaturalDocs declaration headers such as `Class -- NODOCS -- name` from AST comments."""
    cleaned_lines = []
    for line in txt.splitlines():
        s = line.strip()
        if re.match(r'^@uvm-(?:ieee|accellera|contrib|compat)\b', s, re.IGNORECASE):
            continue
        m = _ND_HEADER_PREFIX_RE.match(s)
        if m:
            rest = s[m.end():].strip()
            if rest:
                cleaned_lines.append(rest)
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip()


def _format_ast_doc_html(ast_doc: Optional[Dict[str, Any]]) -> str:
    """Render raw AST docstring comments into clean HTML (code blocks, lists, headings, ND/MD inline)."""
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
                thead = "<thead><tr>" + "".join(f"<th>{_format_inline_nd_markdown(h)}</th>" for h in headers) + "</tr></thead>"
                tbody = "<tbody>" + "".join(
                    "<tr>" + "".join(f"<td>{_format_inline_nd_markdown(c)}</td>" for c in row) + "</tr>"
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

        # 2. Markdown heading (# Title)
        hm = re.match(r'^#{1,6}\s+(.+)$', stripped)
        if hm:
            blocks.append(f'<p><strong>{_format_inline_nd_markdown(hm.group(1).strip())}</strong></p>')
            i += 1
            continue

        # 3. Unordered list (- item / * item)
        if re.match(r'^[-*]\s+\S', stripped):
            items_html = []
            while i < n:
                cur_s = lines[i].strip()
                lm = re.match(r'^[-*]\s+(.+)$', cur_s)
                if lm:
                    item_parts = [lm.group(1).strip()]
                    i += 1
                    while i < n:
                        nxt_s = lines[i].strip()
                        if (
                            not nxt_s
                            or re.match(r'^[-*]\s+\S', nxt_s)
                            or re.match(r'^\d+[.)]\s+\S', nxt_s)
                            or nxt_s.startswith("```")
                            or re.match(r'^#{1,6}\s+', nxt_s)
                        ):
                            break
                        item_parts.append(nxt_s)
                        i += 1
                    items_html.append(f"<li>{_format_inline_nd_markdown(' '.join(item_parts))}</li>")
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
                            or re.match(r'^[-*]\s+\S', nxt_s)
                            or nxt_s.startswith("```")
                            or re.match(r'^#{1,6}\s+', nxt_s)
                        ):
                            break
                        item_parts.append(nxt_s)
                        i += 1
                    items_html.append(f"<li>{_format_inline_nd_markdown(' '.join(item_parts))}</li>")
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
                            or re.match(r'^[-*]\s+\S', nxt_s)
                            or nxt_s.startswith("```")
                            or re.match(r'^#{1,6}\s+', nxt_s)
                        ):
                            break
                        item_parts.append(nxt_s)
                        i += 1
                    items_html.append(f"<li>{_format_inline_nd_markdown(' '.join(item_parts))}</li>")
                else:
                    break
            blocks.append(f'<ol type="{list_type}">{"".join(items_html)}</ol>')
            continue

        # 5. Standalone section label (Parameters:, Returns:, Note:, See Also:)
        if re.match(r'^(?:Parameters|Arguments|Returns|Return Value|Note|Notes|See Also|Example|Usage|Deprecated):\s*$', stripped, re.IGNORECASE):
            blocks.append(f"<p><strong>{html.escape(stripped)}</strong></p>")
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
                or re.match(r'^\((?:start\s+)?code\)$', nxt_s, re.IGNORECASE)
                or re.match(r'^#{1,6}\s+', nxt_s)
                or re.match(r'^[-*]\s+\S', nxt_s)
                or re.match(r'^\d+[.)]\s+\S', nxt_s)
                or re.match(r'^[aA]\)\s+\S', nxt_s)
                or re.match(r'^(?:Parameters|Arguments|Returns|Return Value|Note|Notes|See Also|Example|Usage|Deprecated):\s*$', nxt_s, re.IGNORECASE)
            ):
                break
            para_lines.append(nxt_s)
            i += 1
        blocks.append(_convert_inline_alpha_paragraphs(f"<p>{_format_inline_nd_markdown(' '.join(para_lines))}</p>"))

    return "".join(blocks)


def resolve_hybrid_description(
    kind: str,
    name: str,
    owner_cls: Optional[str],
    ast_doc: Optional[Dict[str, Any]],
    native_nd: Dict[str, Dict[Any, str]],
    uvm12_nd: Dict[str, Dict[Any, str]],
    ieee_clause: Optional[str] = None,
    std_status: Optional[str] = None,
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

    if native_html:
        return native_html, "native"

    # 2. Meaningful docstring extracted directly from this release's source code
    ast_html = _format_ast_doc_html(ast_doc)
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
        clause_note = (
            f" &middot; See <strong>{html.escape(ieee_clause)}</strong> for normative IEEE text"
            if ieee_clause
            else ""
        )
        wrapped = (
            f'<div class="uvm12-inherited-prose">'
            f'<div class="uvm12-prose-badge">Inherited description from UVM 1.2 (Apache 2.0){clause_note}</div>'
            f'<div class="uvm12-prose-body">{uvm12_html}</div>'
            f'</div>'
        )
        return wrapped, "uvm12"

    return "", "none"
