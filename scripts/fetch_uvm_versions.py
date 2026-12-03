#!/usr/bin/env python3
"""
Fetch, extract, and verify official Accellera IEEE 1800.2 UVM distributions
declared in config/uvm_versions.json.
"""

import argparse
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
REGISTRY_PATH = BASE_DIR / "config" / "uvm_versions.json"

KEEP_DIRS = {"src", "docs", "compat"}
KEEP_FILE_PREFIXES = ("readme", "license", "notice", "release-notes", "deviations", "changelog")


def load_registry() -> Dict[str, Any]:
    with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def download_bytes(url: str) -> bytes:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "UVM-Doc-Fetcher/1.0 (+https://github.com/accellera-official/uvm-core)"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def find_distribution_root(extract_dir: Path) -> Path:
    """Locate the directory inside an extracted archive that directly contains src/uvm_pkg.sv."""
    if (extract_dir / "src" / "uvm_pkg.sv").is_file():
        return extract_dir
    for candidate in sorted(extract_dir.rglob("uvm_pkg.sv")):
        if candidate.parent.name == "src":
            return candidate.parent.parent
    raise RuntimeError(f"Could not locate src/uvm_pkg.sv inside {extract_dir}")


def extract_archive_bytes(raw_bytes: bytes, dest_dir: Path) -> None:
    """Safely extract .tar.gz / .tgz / .tar / .zip bytes into dest_dir."""
    # Try tarfile first (handles .tar.gz, .tgz, .tar, and misnamed .gz tarballs)
    try:
        with tarfile.open(fileobj=io.BytesIO(raw_bytes), mode="r:*") as tf:
            members = []
            for m in tf.getmembers():
                # Guard against path traversal and symlinks escaping dest
                if m.issym() or m.islnk():
                    continue
                norm = Path(m.name)
                if norm.is_absolute() or ".." in norm.parts:
                    continue
                members.append(m)
            tf.extractall(dest_dir, members=members)
            return
    except tarfile.TarError:
        pass

    # Fallback: ZIP archive
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            for info in zf.infolist():
                norm = Path(info.filename)
                if norm.is_absolute() or ".." in norm.parts:
                    continue
                zf.extract(info, dest_dir)
            return
    except zipfile.BadZipFile:
        pass

    raise RuntimeError("Archive is neither a valid tar/tar.gz nor a valid zip file.")


def copy_clean_distribution(dist_root: Path, target_dir: Path) -> None:
    """Copy src/, docs/html/, compat/, and license/release docs into target_dir."""
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    for entry in sorted(dist_root.iterdir()):
        low = entry.name.lower()
        if entry.is_dir():
            if low == "src" or low == "compat":
                shutil.copytree(entry, target_dir / entry.name)
            elif low == "docs":
                html_dir = entry / "html"
                if html_dir.is_dir():
                    shutil.copytree(html_dir, target_dir / "docs" / "html")
                else:
                    shutil.copytree(entry, target_dir / "docs")
        elif entry.is_file():
            if any(low.startswith(pref) for pref in KEEP_FILE_PREFIXES) or low.endswith((".md", ".txt")):
                shutil.copy2(entry, target_dir / entry.name)

    # Strip any hidden VCS dirs if copied accidentally
    for hidden in (".git", ".github"):
        hp = target_dir / hidden
        if hp.exists():
            shutil.rmtree(hp)


def verify_version_dir(ver_cfg: Dict[str, Any]) -> Dict[str, Any]:
    ver_id = ver_cfg["id"]
    src_root = BASE_DIR / ver_cfg["sourceDir"]
    uvm_pkg = src_root / "src" / "uvm_pkg.sv"
    if not uvm_pkg.is_file():
        raise FileNotFoundError(f"[{ver_id}] Missing {uvm_pkg}")

    sv_files = 0
    total_bytes = 0
    for scan_sub in ("src", "compat"):
        sub_dir = src_root / scan_sub
        if not sub_dir.is_dir():
            continue
        for p in sub_dir.rglob("*"):
            if p.is_file():
                total_bytes += p.stat().st_size
                if p.suffix.lower() in (".sv", ".svh", ".c", ".h"):
                    sv_files += 1

    has_compat = (src_root / "compat").is_dir() or (src_root / "src" / "compat").is_dir()
    has_docs_html = (src_root / "docs" / "html").is_dir()
    has_deviations = (src_root / "DEVIATIONS.md").is_file()
    notice_files = [p.name for p in src_root.iterdir() if p.is_file() and "notice" in p.name.lower()]

    if sv_files < 50:
        raise RuntimeError(f"[{ver_id}] Unexpectedly low source file count: {sv_files}")

    return {
        "id": ver_id,
        "sourceDir": ver_cfg["sourceDir"],
        "sv_files": sv_files,
        "size_mb": round(total_bytes / (1024 * 1024), 2),
        "has_compat": has_compat,
        "has_docs_html": has_docs_html,
        "has_deviations": has_deviations,
        "notice_files": notice_files,
    }


def fetch_single_version(
    ver_cfg: Dict[str, Any],
    from_dir: Optional[Path] = None,
    force: bool = False,
) -> Dict[str, Any]:
    ver_id = ver_cfg["id"]
    target_dir = BASE_DIR / ver_cfg["sourceDir"]
    if target_dir.exists() and (target_dir / "src" / "uvm_pkg.sv").is_file() and not force:
        print(f"  [SKIP] {ver_id}: already installed at {ver_cfg['sourceDir']}")
        return verify_version_dir(ver_cfg)

    dl = ver_cfg.get("download") or {}
    if dl.get("type") == "local":
        return verify_version_dir(ver_cfg)

    url = dl.get("url", "")
    github_tag = dl.get("githubTag")

    raw_bytes: Optional[bytes] = None
    if from_dir:
        # Match local tarball in from_dir by version id or filename
        expected_name = url.rsplit("/", 1)[-1].replace("%20", " ")
        candidates = [
            from_dir / expected_name,
            from_dir / f"{ver_id}.tar.gz",
            from_dir / f"uvm-{ver_id}.tar.gz",
        ]
        for cand in candidates:
            if cand.is_file():
                print(f"  [LOCAL] {ver_id} <- {cand}")
                raw_bytes = cand.read_bytes()
                break

    if raw_bytes is None:
        urls_to_try: List[str] = []
        if url:
            urls_to_try.append(url)
        if github_tag:
            urls_to_try.append(
                f"https://github.com/accellera-official/uvm-core/archive/refs/tags/{github_tag}.tar.gz"
            )
        last_err: Optional[Exception] = None
        for candidate_url in urls_to_try:
            try:
                print(f"  [DOWNLOAD] {ver_id} <- {candidate_url}")
                raw_bytes = download_bytes(candidate_url)
                break
            except Exception as exc:
                last_err = exc
                print(f"  [WARN] Failed {candidate_url}: {exc}")
        if raw_bytes is None:
            raise RuntimeError(f"[{ver_id}] All download sources failed: {last_err}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        extract_archive_bytes(raw_bytes, tmp_path)
        dist_root = find_distribution_root(tmp_path)
        copy_clean_distribution(dist_root, target_dir)

    stats = verify_version_dir(ver_cfg)
    print(
        f"  [OK] {ver_id}: {stats['sv_files']} SV/C files ({stats['size_mb']:.2f} MB), "
        f"compat={stats['has_compat']}, docs_html={stats['has_docs_html']}, deviations={stats['has_deviations']}"
    )
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch and verify official UVM distributions.")
    parser.add_argument("--version", help="Single version ID to fetch/verify (e.g. 2020-3.2)")
    parser.add_argument("--all", action="store_true", help="Fetch/verify all registered versions")
    parser.add_argument("--verify-only", action="store_true", help="Only verify installed source trees")
    parser.add_argument("--from-dir", type=Path, help="Optional local folder containing pre-downloaded tarballs")
    parser.add_argument("--force", action="store_true", help="Re-download and overwrite existing uvm-versions/<id>")
    args = parser.parse_args()

    reg = load_registry()
    versions = reg.get("versions", [])
    if args.version:
        targets = [v for v in versions if v["id"] == args.version]
        if not targets:
            print(f"Error: Unknown version '{args.version}' in {REGISTRY_PATH}", file=sys.stderr)
            return 1
    else:
        targets = versions

    if not args.all and not args.version and not args.verify_only:
        args.all = True

    all_stats = []
    for ver in targets:
        if args.verify_only:
            st = verify_version_dir(ver)
            print(
                f"  [VERIFIED] {st['id']:<10} | {st['sv_files']:>4} SV/C files | {st['size_mb']:>5.2f} MB | "
                f"compat={str(st['has_compat']):<5} | docs={str(st['has_docs_html']):<5} | dev={st['has_deviations']}"
            )
            all_stats.append(st)
        else:
            st = fetch_single_version(ver, from_dir=args.from_dir, force=args.force)
            all_stats.append(st)

    print(f"\nSummary: {len(all_stats)}/{len(targets)} version(s) verified successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
