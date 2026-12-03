#!/usr/bin/env python3
"""
Build cross-version API lifecycle & diff datasets across all registered UVM versions.
Outputs:
- data/version_diffs.json (used by build_docs.py & build_migration_guide.py)
- js/version_diffs.js (compact client-side payload for compare_versions.html, file://-safe)
"""

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent
REGISTRY_PATH = BASE_DIR / "config" / "uvm_versions.json"
OUT_JSON = BASE_DIR / "data" / "version_diffs.json"
OUT_JS = BASE_DIR / "js" / "version_diffs.js"


def load_registry() -> Dict[str, Any]:
    with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def normalize_ws(text: Optional[str]) -> str:
    if not text:
        return ""
    s = re.sub(r'\s+', ' ', str(text)).strip()
    s = re.sub(r'\s*([(),:;=\[\]])\s*', r'\1', s)
    s = re.sub(r',', ', ', s)
    return s.strip()


def normalize_method_signature(minfo: Dict[str, Any]) -> str:
    mods: List[str] = []
    if minfo.get("visibility") in ("local", "protected"):
        mods.append(minfo["visibility"])
    if minfo.get("is_static"):
        mods.append("static")
    if minfo.get("is_pure_virtual"):
        mods.append("pure virtual")
    elif minfo.get("is_virtual"):
        mods.append("virtual")

    kind = minfo.get("kind", "function")
    ret = normalize_ws(minfo.get("return_type"))
    if kind == "task" and ret == "None":
        ret = ""
    params = normalize_ws(minfo.get("parameters_raw") or "()")
    if not params.startswith("("):
        params = f"({params})"

    parts = []
    if mods:
        parts.append(" ".join(mods))
    parts.append(kind)
    if ret and kind == "function":
        parts.append(ret)
    parts.append(minfo.get("name", "") + params)
    return " ".join(parts)


def get_db_path(ver_cfg: Dict[str, Any]) -> Path:
    out_root = ver_cfg.get("outputRoot", ".")
    if out_root in (".", ""):
        return BASE_DIR / "data" / "uvm_source_database.json"
    return BASE_DIR / out_root / "data" / "uvm_source_database.json"


def compute_pair_summary(snap_a: Dict[str, Any], snap_b: Dict[str, Any]) -> Dict[str, Any]:
    cls_a = snap_a["classes"]
    cls_b = snap_b["classes"]
    mth_a = snap_a["methods"]
    mth_b = snap_b["methods"]
    mac_a = snap_a["macros"]
    mac_b = snap_b["macros"]

    cls_added = sorted(set(cls_b) - set(cls_a))
    cls_removed = sorted(set(cls_a) - set(cls_b))
    cls_parent_changed = sorted(
        c for c in (set(cls_a) & set(cls_b))
        if (cls_a[c].get("p") or "") != (cls_b[c].get("p") or "")
    )

    mth_added = sorted(set(mth_b) - set(mth_a))
    mth_removed = sorted(set(mth_a) - set(mth_b))
    mth_changed = sorted(
        k for k in (set(mth_a) & set(mth_b))
        if mth_a[k]["sig"] != mth_b[k]["sig"]
    )

    mac_added = sorted(set(mac_b) - set(mac_a))
    mac_removed = sorted(set(mac_a) - set(mac_b))
    mac_changed = sorted(
        k for k in (set(mac_a) & set(mac_b))
        if (mac_a[k].get("pr") or "") != (mac_b[k].get("pr") or "")
    )

    return {
        "classes": {"added": len(cls_added), "removed": len(cls_removed), "parentChanged": len(cls_parent_changed)},
        "methods": {"added": len(mth_added), "removed": len(mth_removed), "changed": len(mth_changed)},
        "macros": {"added": len(mac_added), "removed": len(mac_removed), "changed": len(mac_changed)},
        "samples": {
            "classesAdded": cls_added[:40],
            "classesRemoved": cls_removed[:40],
            "methodsChanged": mth_changed[:60],
            "macrosAdded": mac_added[:40],
            "macrosRemoved": mac_removed[:40],
        },
    }


def build_diffs() -> Dict[str, Any]:
    reg = load_registry()
    versions = reg.get("versions", [])
    ver_order = [v["id"] for v in versions]

    snapshots: Dict[str, Dict[str, Any]] = {}
    for v in versions:
        vid = v["id"]
        db_path = get_db_path(v)
        if not db_path.is_file():
            raise FileNotFoundError(f"Missing AST database for version '{vid}': {db_path}")
        with open(db_path, "r", encoding="utf-8") as f:
            db = json.load(f)

        files_meta = db.get("files", {})
        cls_snap: Dict[str, Dict[str, Any]] = {}
        mth_snap: Dict[str, Dict[str, Any]] = {}
        mac_snap: Dict[str, Dict[str, Any]] = {}

        for cname, cinfo in sorted(db.get("classes", {}).items()):
            fpath = cinfo.get("file", "")
            sub = files_meta.get(fpath, {}).get("subsystem") or (fpath.split("/")[0] if "/" in fpath else "root")
            cls_snap[cname] = {
                "f": fpath,
                "l": cinfo.get("start_line", 1),
                "sub": sub,
                "p": cinfo.get("parent") or "",
                "st": cinfo.get("standard_status") or "",
                "cl": cinfo.get("ieee_clause") or "",
                "dep": 1 if cinfo.get("is_deprecated") else 0,
            }
            for mname, minfo in sorted(cinfo.get("methods", {}).items()):
                # Include all non-local methods in public/protected API diff
                if minfo.get("visibility") == "local":
                    continue
                key = f"{cname}::{mname}"
                decl = minfo.get("decl") or {}
                mth_snap[key] = {
                    "k": minfo.get("kind", "function"),
                    "sig": normalize_method_signature(minfo),
                    "f": decl.get("file") or fpath,
                    "l": decl.get("start_line") or 1,
                    "sub": sub,
                    "st": minfo.get("standard_status") or cinfo.get("standard_status") or "",
                    "cl": minfo.get("ieee_clause") or "",
                }

        for mname, minfo in sorted(db.get("macros", {}).items()):
            fpath = minfo.get("file", "")
            sub = files_meta.get(fpath, {}).get("subsystem") or (fpath.split("/")[0] if "/" in fpath else "macros")
            mac_snap[mname] = {
                "pr": normalize_ws(minfo.get("parameters_raw") or ""),
                "f": fpath,
                "l": minfo.get("start_line", 1),
                "sub": sub,
                "cat": minfo.get("category", "misc"),
                "dep": 1 if minfo.get("is_deprecated") else 0,
                "st": minfo.get("standard_status") or "",
                "cl": minfo.get("ieee_clause") or "",
            }

        snapshots[vid] = {
            "classes": cls_snap,
            "methods": mth_snap,
            "macros": mac_snap,
        }
        print(f"Loaded snapshot {vid:<10}: {len(cls_snap)} classes, {len(mth_snap)} methods, {len(mac_snap)} macros")

    # Compute symbol lifecycle across chronological ver_order
    all_classes = sorted({c for s in snapshots.values() for c in s["classes"]})
    all_methods = sorted({m for s in snapshots.values() for m in s["methods"]})
    all_macros = sorted({m for s in snapshots.values() for m in s["macros"]})

    class_lifecycle: Dict[str, Dict[str, Any]] = {}
    for cname in all_classes:
        present = [vid for vid in ver_order if cname in snapshots[vid]["classes"]]
        if not present:
            continue
        introduced = present[0]
        last_idx = ver_order.index(present[-1])
        removed = ver_order[last_idx + 1] if last_idx + 1 < len(ver_order) else None
        dep_in = next((vid for vid in present if snapshots[vid]["classes"][cname]["dep"]), None)
        mod_in = []
        prev_parent = snapshots[present[0]]["classes"][cname]["p"]
        for vid in present[1:]:
            cur_parent = snapshots[vid]["classes"][cname]["p"]
            if cur_parent != prev_parent:
                mod_in.append(vid)
                prev_parent = cur_parent
        class_lifecycle[cname] = {
            "introducedIn": introduced,
            "removedIn": removed,
            "deprecatedIn": dep_in,
            "modifiedIn": mod_in,
        }

    method_lifecycle: Dict[str, Dict[str, Any]] = {}
    for mkey in all_methods:
        present = [vid for vid in ver_order if mkey in snapshots[vid]["methods"]]
        if not present:
            continue
        introduced = present[0]
        last_idx = ver_order.index(present[-1])
        removed = ver_order[last_idx + 1] if last_idx + 1 < len(ver_order) else None
        mod_in = []
        prev_sig = snapshots[present[0]]["methods"][mkey]["sig"]
        for vid in present[1:]:
            cur_sig = snapshots[vid]["methods"][mkey]["sig"]
            if cur_sig != prev_sig:
                mod_in.append(vid)
                prev_sig = cur_sig
        method_lifecycle[mkey] = {
            "introducedIn": introduced,
            "removedIn": removed,
            "modifiedIn": mod_in,
        }

    macro_lifecycle: Dict[str, Dict[str, Any]] = {}
    for mac in all_macros:
        present = [vid for vid in ver_order if mac in snapshots[vid]["macros"]]
        if not present:
            continue
        introduced = present[0]
        last_idx = ver_order.index(present[-1])
        removed = ver_order[last_idx + 1] if last_idx + 1 < len(ver_order) else None
        dep_in = next((vid for vid in present if snapshots[vid]["macros"][mac]["dep"]), None)
        mod_in = []
        prev_pr = snapshots[present[0]]["macros"][mac]["pr"]
        for vid in present[1:]:
            cur_pr = snapshots[vid]["macros"][mac]["pr"]
            if cur_pr != prev_pr:
                mod_in.append(vid)
                prev_pr = cur_pr
        macro_lifecycle[mac] = {
            "introducedIn": introduced,
            "removedIn": removed,
            "deprecatedIn": dep_in,
            "modifiedIn": mod_in,
        }

    # Precomputed key pair summaries
    key_pairs = [
        ("1.2", "2017-1.1"),
        ("2017-1.1", "2020-3.2"),
        ("1.2", "2020-3.2"),
        ("2020-3.1", "2020-3.2"),
    ]
    highlights = {}
    for a, b in key_pairs:
        if a in snapshots and b in snapshots:
            highlights[f"{a}->{b}"] = compute_pair_summary(snapshots[a], snapshots[b])

    full_payload = {
        "versions": ver_order,
        "highlights": highlights,
        "symbolLifecycle": {
            "classes": class_lifecycle,
            "methods": method_lifecycle,
            "macros": macro_lifecycle,
        },
        "snapshots": snapshots,
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as jf:
        json.dump(full_payload, jf, separators=(",", ":"), ensure_ascii=False)

    # Client JS bundle omits symbolLifecycle (only needed at build time for badges) to keep JS compact
    client_payload = {
        "versions": ver_order,
        "highlights": highlights,
        "snapshots": snapshots,
    }
    OUT_JS.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JS, "w", encoding="utf-8", newline="\n") as jsf:
        jsf.write("window.UVM_VERSION_DIFFS = ")
        json.dump(client_payload, jsf, separators=(",", ":"), ensure_ascii=False)
        jsf.write(";\n")

    json_mb = OUT_JSON.stat().st_size / (1024 * 1024)
    js_mb = OUT_JS.stat().st_size / (1024 * 1024)
    print(f"\nGenerated {OUT_JSON} ({json_mb:.2f} MB) and {OUT_JS} ({js_mb:.2f} MB).")
    for pair_key, summary in highlights.items():
        print(
            f"  Diff {pair_key:<18}: "
            f"classes +{summary['classes']['added']}/-{summary['classes']['removed']} | "
            f"methods +{summary['methods']['added']}/-{summary['methods']['removed']}/~{summary['methods']['changed']} | "
            f"macros +{summary['macros']['added']}/-{summary['macros']['removed']}"
        )
    return full_payload


if __name__ == "__main__":
    build_diffs()
