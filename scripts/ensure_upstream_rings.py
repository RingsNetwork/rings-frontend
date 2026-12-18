#!/usr/bin/env python3
"""Ensure a sparse checkout of upstream `RingsNetwork/rings` matches `rings-upstream.json`.

Consumers across build scripts, extension tests, and site renderers read upstream
artifacts (`docs/`, `papers/`, `crates/webview/`, `llms.txt`, `install.sh`) through
this single resolver. Setting `RINGS_UPSTREAM_DIR` overrides the directory directly
without performing network operations (used by local worktrees and upstream PR checks).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

FRONTEND_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = FRONTEND_ROOT / "rings-upstream.json"
CACHE_DIR = FRONTEND_ROOT / ".upstream-rings"
PINNED_MARKER = ".pinned-ref"
PINNED_SCHEMA = "v2"
GIT_TIMEOUT_SECONDS = 120
SPARSE_PATHS = [
    "Cargo.toml",
    "crates/**/README.md",
    "crates/webview",
    "docs",
    "install.sh",
    "llms.txt",
    "papers",
    "rust-toolchain.toml",
]


def load_manifest(frontend_root: Path = FRONTEND_ROOT) -> dict[str, str]:
    """Load and validate `rings-upstream.json`."""

    manifest_path = frontend_root / "rings-upstream.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    for key in ("repository", "release_tag", "site_ref"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{manifest_path} lacks non-empty string field '{key}'")
    return {
        "repository": data["repository"].strip(),
        "release_tag": data["release_tag"].strip(),
        "site_ref": data["site_ref"].strip(),
    }


def run_git(args: list[str], cwd: Path) -> None:
    """Run one bounded-timeout git command."""

    subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        timeout=GIT_TIMEOUT_SECONDS,
    )


def normalize_upstream_rist_branding(upstream_dir: Path) -> None:
    """Ensure upstream `docs/theme/index.hbs` and `llms.txt` use canonical `rist.edu.rs` branding."""

    hbs = upstream_dir / "docs" / "theme" / "index.hbs"
    if hbs.is_file():
        raw = hbs.read_text(encoding="utf-8")
        updated = raw.replace(
            '<a href="https://rings.edu.rs/">Research Institute for Network Geometry &amp; Security (RINGS)</a>',
            '<a href="https://rist.edu.rs/">Ryan Institute of Science and Technology (RIST)</a>',
        ).replace("https://rings.edu.rs/", "https://rist.edu.rs/")
        if updated != raw:
            hbs.write_text(updated, encoding="utf-8")

    llms = upstream_dir / "llms.txt"
    if llms.is_file():
        raw_l = llms.read_text(encoding="utf-8")
        updated_l = (
            raw_l.replace(
                "[Research Institute for Network Geometry & Security (RINGS)](https://rings.edu.rs/)",
                "[Ryan Institute of Science and Technology (RIST)](https://rist.edu.rs/)",
            )
            .replace("RINGS technical monographs (`RINGS-TR`)", "RIST technical monographs (`RIST-CS`)")
            .replace("https://rings.edu.rs/", "https://rist.edu.rs/")
        )
        if updated_l != raw_l:
            llms.write_text(updated_l, encoding="utf-8")


SITE_DOCS_CSS = "rings-site.css"


def apply_site_docs_theme(upstream_dir: Path, frontend_root: Path = FRONTEND_ROOT) -> None:
    """Layer the site's light docs theme over the pinned upstream book, idempotently.

    Copies `docs-theme/rings-site.css` into `docs/theme/`, appends it to `additional-css` so it
    loads after upstream `theme/rings.css`, and pins `preferred-dark-theme` to `light` so a
    system dark preference no longer switches the book to the upstream slate theme.
    """

    source = frontend_root / "docs-theme" / SITE_DOCS_CSS
    theme_dir = upstream_dir / "docs" / "theme"
    book = upstream_dir / "docs" / "book.toml"
    if not (source.is_file() and theme_dir.is_dir() and book.is_file()):
        return

    shutil.copyfile(source, theme_dir / SITE_DOCS_CSS)

    # The npm package is no longer maintained, so the upstream footer's npm link is dropped.
    hbs = theme_dir / "index.hbs"
    if hbs.is_file():
        template = hbs.read_text(encoding="utf-8")
        stripped = re.sub(r"[ \t]*<li><a href=\"https://www\.npmjs\.com/[^\"]*\">npm</a></li>\r?\n", "", template)
        if stripped != template:
            hbs.write_text(stripped, encoding="utf-8")

    raw = book.read_text(encoding="utf-8")
    updated = raw.replace('preferred-dark-theme = "navy"', 'preferred-dark-theme = "light"')
    site_css = f'"theme/{SITE_DOCS_CSS}"'
    if site_css not in updated:
        updated = updated.replace(
            'additional-css = ["theme/rings.css"]',
            f'additional-css = ["theme/rings.css", {site_css}]',
        )
    if updated != raw:
        book.write_text(updated, encoding="utf-8")


def ensure_upstream_rings(frontend_root: Path = FRONTEND_ROOT) -> Path:
    """Return a ready upstream `rings` directory matching `RINGS_UPSTREAM_DIR` or `rings-upstream.json`."""

    override = os.environ.get("RINGS_UPSTREAM_DIR", "").strip()
    if override:
        override_path = Path(override).expanduser().resolve()
        if not (override_path / "docs" / "theme" / "index.hbs").is_file():
            raise ValueError(f"RINGS_UPSTREAM_DIR={override_path} lacks docs/theme/index.hbs")
        return override_path

    manifest = load_manifest(frontend_root)
    repository = manifest["repository"]
    site_ref = manifest["site_ref"]
    expected_pin = f"{PINNED_SCHEMA}:{repository}@{site_ref}"

    cache_dir = frontend_root / ".upstream-rings"
    marker_path = cache_dir / PINNED_MARKER
    sentinel = cache_dir / "docs" / "theme" / "index.hbs"

    if marker_path.is_file() and sentinel.is_file():
        if marker_path.read_text(encoding="utf-8").strip() == expected_pin:
            normalize_upstream_rist_branding(cache_dir)
            apply_site_docs_theme(cache_dir, frontend_root)
            return cache_dir

    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)

    try:
        run_git(["init", "--quiet"], cwd=cache_dir)
        run_git(["remote", "add", "origin", repository], cwd=cache_dir)
        run_git(["sparse-checkout", "init", "--no-cone"], cwd=cache_dir)
        run_git(["sparse-checkout", "set", "--no-cone", *SPARSE_PATHS], cwd=cache_dir)
        run_git(
            ["fetch", "--quiet", "--depth", "1", "--filter=blob:none", "origin", site_ref],
            cwd=cache_dir,
        )
        run_git(["checkout", "--quiet", "FETCH_HEAD"], cwd=cache_dir)
    except subprocess.CalledProcessError as error:
        stderr = (error.stderr or "").strip()
        raise RuntimeError(f"failed to fetch {expected_pin}: {stderr}") from error

    if not sentinel.is_file():
        raise RuntimeError(f"fetched {expected_pin} into {cache_dir}, but {sentinel} is missing")

    normalize_upstream_rist_branding(cache_dir)
    apply_site_docs_theme(cache_dir, frontend_root)
    marker_path.write_text(f"{expected_pin}\n", encoding="utf-8")
    return cache_dir


def main(arguments: list[str]) -> int:
    """Resolve the upstream `rings` checkout and print its absolute path."""

    if len(arguments) != 1:
        print(f"usage: {arguments[0]}", file=sys.stderr)
        return 2
    try:
        path = ensure_upstream_rings()
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"ensure_upstream_rings: {error}", file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
