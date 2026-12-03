#!/usr/bin/env python3
"""
Source Viewer Generator for IEEE 1800.2-2017 & IEEE 1800.2-2020.

In the Unified Multi-Version Architecture:
- Reference documentation (`docs_view/`), search index (`js/search_data.js`),
  symbol index (`js/uvm_symbol_quick.js`), and inherited topics (`js/doc_topics/`)
  live once at the repository root and adapt dynamically via 10-bit version bitmasks.
- Each IEEE 1800.2 release keeps its own exact `versions/<id>/src_view/` HTML tree
  and AST database `versions/<id>/data/uvm_source_database.{json,js}` so every
  line anchor `#Lxxx` and prototype signature matches the actual Accellera source.
"""

import json
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

import page_builder_common as pbc
import syntax_highlighter as sh

BASE_DIR = Path(__file__).resolve().parent.parent


def _src_rel_to_doc_rel(src_rel: str) -> str:
    if src_rel.endswith(".svh"):
        return src_rel[:-4] + "-svh.html"
    if src_rel.endswith(".sv"):
        return src_rel[:-3] + "-sv.html"
    if src_rel.endswith(".h"):
        return src_rel[:-2] + "-h.html"
    if src_rel.endswith(".c"):
        return src_rel[:-2] + "-c.html"
    return src_rel + ".html"


def _build_source_tree_dict(files_db: Dict[str, Any], src_to_doc: Dict[str, str]) -> Dict[str, Any]:
    tree: Dict[str, Any] = {"name": "src", "type": "dir", "children": []}
    for rel_path in sorted(files_db.keys()):
        parts = rel_path.split("/")
        curr = tree
        for p in parts[:-1]:
            match = next((c for c in curr["children"] if c["name"] == p and c["type"] == "dir"), None)
            if not match:
                match = {"name": p, "type": "dir", "children": []}
                curr["children"].append(match)
            curr = match
        doc_rel = src_to_doc.get(rel_path)
        curr["children"].append({
            "name": parts[-1],
            "type": "file",
            "path": rel_path,
            "url": f"src_view/{rel_path}.html",
            "doc_url": f"docs_view/{doc_rel}" if doc_rel else None,
        })
    return tree


def build_source_views_only(
    ver_cfg: Dict[str, Any],
    unified_src_to_doc: Optional[Dict[str, str]] = None,
    search_only: bool = False,
) -> Dict[str, Any]:
    """Generate ONLY `versions/<id>/src_view/` HTML pages & return sourceTree + mappings + stats."""
    ver_id = ver_cfg["id"]
    ver_label = ver_cfg["label"]
    source_root = BASE_DIR / ver_cfg["sourceDir"]
    src_dir = source_root / "src"
    compat_dir = source_root / "compat"
    out_root = BASE_DIR / ver_cfg["outputRoot"]
    out_src_view = out_root / "src_view"
    db_json_path = out_root / "data" / "uvm_source_database.json"

    print("\n" + "=" * 60)
    print(f"  Building {ver_label} ({ver_id}) Source Views -> {ver_cfg['outputRoot']}/src_view")
    print("=" * 60)

    with open(db_json_path, "r", encoding="utf-8") as f:
        uvm_db = json.load(f)

    files_db = uvm_db.get("files", {})
    classes_db = uvm_db.get("classes", {})
    macros_db = uvm_db.get("macros", {})

    src_to_doc: Dict[str, str] = {}
    doc_to_src: Dict[str, str] = {}
    for rel_path, finfo in sorted(files_db.items()):
        ext = finfo.get("extension", "")
        if unified_src_to_doc and rel_path in unified_src_to_doc:
            doc_rel = unified_src_to_doc[rel_path]
        elif ext in (".sv", ".svh"):
            doc_rel = _src_rel_to_doc_rel(rel_path)
        else:
            doc_rel = None
        if doc_rel:
            src_to_doc[rel_path] = doc_rel
            doc_to_src[doc_rel] = rel_path

    dpi_doc_rel = src_to_doc.get("dpi/uvm_dpi.svh") or (unified_src_to_doc or {}).get("dpi/uvm_dpi.svh")
    if dpi_doc_rel:
        for rel_path, finfo in files_db.items():
            if finfo.get("subsystem") == "dpi" and rel_path not in src_to_doc:
                src_to_doc[rel_path] = dpi_doc_rel

    out_depth = len(Path(ver_cfg["outputRoot"]).parts)

    if not search_only:
        sh.configure_symbol_catalog(db_path=db_json_path)
        if out_src_view.exists():
            shutil.rmtree(out_src_view)
        out_src_view.mkdir(parents=True, exist_ok=True)
        src_count = 0
        for rel_path, finfo in sorted(files_db.items()):
            if rel_path.startswith("compat/") and compat_dir.is_dir():
                src_file = compat_dir / rel_path[len("compat/"):]
            else:
                src_file = src_dir / rel_path
            if not src_file.is_file():
                continue
            code = src_file.read_text(encoding="latin-1", errors="replace")
            rows = sh.highlight_source_code_table_rows(code, src_file.name, clickable_sym_links=False)[0]
            depth = len(rel_path.split("/"))
            version_root_rel = pbc.get_rel_root(depth)
            site_root_rel = "../" * (depth + out_depth)

            syms = []
            for cname in finfo.get("classes", []):
                cinfo = classes_db.get(cname, {})
                syms.append({"type": "class", "name": cname, "line": cinfo.get("start_line", 1)})
                for mname, minfo in cinfo.get("methods", {}).items():
                    syms.append({
                        "type": minfo.get("kind", "function"),
                        "name": f"{cname}::{mname}",
                        "line": (minfo.get("decl") or {}).get("start_line", 1),
                    })
            for mname in finfo.get("macros", []):
                minfo = macros_db.get(mname, {})
                syms.append({"type": "macro", "name": mname, "line": minfo.get("start_line", 1)})
            syms.sort(key=lambda s: s["line"])

            src_html = pbc.render_source_viewer(
                rel_path=rel_path,
                code=code,
                rows=rows,
                syms=syms,
                doc_rel=src_to_doc.get(rel_path),
                root_rel=version_root_rel,
                site_root_rel=site_root_rel,
                version_id=ver_id,
                version_label=ver_label,
                source_tree_rel=f"{ver_cfg['sourceDir']}/src",
            )
            out_file = out_src_view / (rel_path + ".html")
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_text(src_html, encoding="utf-8", newline="\n")
            src_count += 1
        print(f"Generated {src_count} source views in {out_src_view}.")

    # Clean up obsolete versions/<id>/docs_view and versions/<id>/js if present
    for obsolete_dir in (out_root / "docs_view", out_root / "js"):
        if obsolete_dir.exists():
            shutil.rmtree(obsolete_dir)

    doc_to_src_payload = {}
    for doc, src in doc_to_src.items():
        first_c = (files_db.get(src, {}).get("classes") or [None])[0]
        if first_c and first_c in classes_db:
            doc_to_src_payload[doc] = f"src_view/{src}.html#L{classes_db[first_c].get('start_line', 1)}"
        else:
            doc_to_src_payload[doc] = f"src_view/{src}.html#L1"

    src_to_doc_payload = {f"{src}.html": f"docs_view/{doc}" for src, doc in src_to_doc.items()}

    return {
        "stats": {
            "filesCount": len(files_db),
            "classesCount": len(classes_db),
            "macrosCount": len(macros_db),
            "methodsCount": sum(len(c.get("methods", {})) for c in classes_db.values()),
            "symbolsCount": len(uvm_db.get("symbols_index", [])),
        },
        "sourceTree": _build_source_tree_dict(files_db, src_to_doc),
        "docToSrc": doc_to_src_payload,
        "srcToDoc": src_to_doc_payload,
    }


def build_version_1800_2(
    ver_cfg: Dict[str, Any],
    shared_catalogs: Optional[Dict[str, Any]] = None,
    diffs_data: Optional[Dict[str, Any]] = None,
    search_only: bool = False,
) -> Dict[str, Any]:
    """Unified mode entry point: generate only `versions/<id>/src_view/` and return stats."""
    res = build_source_views_only(ver_cfg, unified_src_to_doc=None, search_only=search_only)
    return res["stats"]
