#!/usr/bin/env python3
"""Synchronize `rings-frontend` with a tagged `RingsNetwork/rings` release.

Used by `.github/workflows/sync-rings-release.yml` when `RingsNetwork/rings` publishes
a new `v*` release (via `repository_dispatch`, scheduled polling, or manual dispatch):
1. Updates `rings-upstream.json` (`release_tag` and `site_ref`) to the target `v*` tag.
2. Updates `Cargo.toml` so `rings-node`, `rings-webview`, and `rings-test-support` point
   at the target `v*` tag.
3. Fetches `.upstream-rings/` at the target tag and aligns `rust-toolchain.toml`,
   `wasm-bindgen` / `js-sys` / `web-sys` crate pins, and GitHub Actions workflow env pins.
4. Increments `rings-frontend`'s numeric patch version in `Cargo.toml` and `package.json`
   (preserving Chrome MV3 numeric version validity).
5. Refreshes `Cargo.lock` via `cargo update` so the tag resolves to an immutable commit SHA.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from ensure_upstream_rings import FRONTEND_ROOT, ensure_upstream_rings, load_manifest

SUBPROCESS_TIMEOUT_SECONDS = 300
TAG_PATTERN = re.compile(r"^v[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?$")
CHANNEL_PATTERN = re.compile(r'^channel\s*=\s*"([^"]+)"', re.M)
PACKAGE_VERSION_PATTERN = re.compile(r'(\[package\][\s\S]*?\nversion\s*=\s*")([0-9]+\.[0-9]+\.[0-9]+)(")')
RINGS_GIT_TAG_PATTERN = re.compile(
    r'((?:rings-node|rings-webview|rings-test-support)\s*=\s*\{[^\n}]*?\btag\s*=\s*")([^"]+)(")'
)


def parse_workspace_dep_version(cargo_toml: str, crate_name: str) -> str | None:
    """Extract `crate_name = "x.y.z"` from `[workspace.dependencies]` in upstream `Cargo.toml`."""

    in_section = False
    for raw_line in cargo_toml.splitlines():
        line = raw_line.strip()
        if line.startswith("["):
            in_section = line == "[workspace.dependencies]"
            continue
        if not in_section or line.startswith("#"):
            continue
        match = re.match(rf"^{re.escape(crate_name)}\s*=\s*\"([^\"]+)\"", line)
        if match:
            return match.group(1)
    return None


def bump_patch_version(version: str) -> str:
    """Increment the patch segment of an `X.Y.Z` version string."""

    parts = version.split(".")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        raise ValueError(f"expected pure X.Y.Z version for MV3 compatibility, got {version!r}")
    return f"{parts[0]}.{parts[1]}.{int(parts[2]) + 1}"


def update_workflow_env_pins(
    frontend_root: Path,
    rust_toolchain: str | None,
    wasm_bindgen_version: str | None,
) -> None:
    """Align `RUST_TOOLCHAIN` and `WASM_BINDGEN_CLI_VERSION` in `.github/workflows/*.yml`."""

    workflows_dir = frontend_root / ".github" / "workflows"
    if not workflows_dir.is_dir():
        return
    for workflow in sorted(workflows_dir.glob("*.yml")):
        original = workflow.read_text(encoding="utf-8")
        updated = original
        if rust_toolchain:
            updated = re.sub(
                r"(^\s*RUST_TOOLCHAIN:\s*)(\S+)",
                rf"\g<1>{rust_toolchain}",
                updated,
                flags=re.M,
            )
        if wasm_bindgen_version:
            updated = re.sub(
                r"(^\s*WASM_BINDGEN_CLI_VERSION:\s*)(\S+)",
                rf"\g<1>{wasm_bindgen_version}",
                updated,
                flags=re.M,
            )
        if updated != original:
            workflow.write_text(updated, encoding="utf-8")


def sync_release(tag: str, skip_cargo_update: bool = False) -> bool:
    """Synchronize `rings-frontend` to `tag`. Return True if any tracked file changed."""

    if not TAG_PATTERN.match(tag):
        raise ValueError(f"refusing non-semver release tag {tag!r} (expected vX.Y.Z or vX.Y.Z-pre.N)")

    manifest = load_manifest(FRONTEND_ROOT)
    if manifest["release_tag"] == tag and manifest["site_ref"] == tag:
        print(f"Already synchronized with {tag}")
        return False

    manifest_path = FRONTEND_ROOT / "rings-upstream.json"
    updated_manifest = {
        "repository": manifest["repository"],
        "release_tag": tag,
        "site_ref": tag,
    }
    manifest_path.write_text(json.dumps(updated_manifest, indent=2) + "\n", encoding="utf-8")

    upstream_dir = ensure_upstream_rings(FRONTEND_ROOT)
    upstream_toolchain_text = (upstream_dir / "rust-toolchain.toml").read_text(encoding="utf-8")
    upstream_cargo_text = (upstream_dir / "Cargo.toml").read_text(encoding="utf-8")

    toolchain_match = CHANNEL_PATTERN.search(upstream_toolchain_text)
    upstream_channel = toolchain_match.group(1) if toolchain_match else None
    if upstream_channel:
        local_toolchain_path = FRONTEND_ROOT / "rust-toolchain.toml"
        local_toolchain = local_toolchain_path.read_text(encoding="utf-8")
        local_toolchain_updated = CHANNEL_PATTERN.sub(f'channel = "{upstream_channel}"', local_toolchain, count=1)
        local_toolchain_path.write_text(local_toolchain_updated, encoding="utf-8")

    cargo_path = FRONTEND_ROOT / "Cargo.toml"
    cargo_text = cargo_path.read_text(encoding="utf-8")
    cargo_text, replaced_count = RINGS_GIT_TAG_PATTERN.subn(rf"\g<1>{tag}\g<3>", cargo_text)
    if replaced_count != 3:
        raise RuntimeError(f"expected 3 rings-* git tag entries in Cargo.toml, updated {replaced_count}")

    wasm_bindgen_ver = parse_workspace_dep_version(upstream_cargo_text, "wasm-bindgen")
    wasm_futures_ver = parse_workspace_dep_version(upstream_cargo_text, "wasm-bindgen-futures")
    wasm_test_ver = parse_workspace_dep_version(upstream_cargo_text, "wasm-bindgen-test")
    js_sys_ver = parse_workspace_dep_version(upstream_cargo_text, "js-sys")

    for crate, ver in [
        ("wasm-bindgen", wasm_bindgen_ver),
        ("wasm-bindgen-futures", wasm_futures_ver),
        ("wasm-bindgen-test", wasm_test_ver),
        ("js-sys", js_sys_ver),
    ]:
        if ver:
            cargo_text = re.sub(
                rf'(^{re.escape(crate)}\s*=\s*"=)([^"]+)(")',
                rf"\g<1>{ver}\g<3>",
                cargo_text,
                flags=re.M,
            )
    if js_sys_ver:
        cargo_text = re.sub(
            r'(^web-sys\s*=\s*\{\s*version\s*=\s*"=)([^"]+)(")',
            rf"\g<1>{js_sys_ver}\g<3>",
            cargo_text,
            flags=re.M,
        )

    pkg_match = PACKAGE_VERSION_PATTERN.search(cargo_text)
    if not pkg_match:
        raise RuntimeError("could not locate [package] version in Cargo.toml")
    next_frontend_version = bump_patch_version(pkg_match.group(2))
    cargo_text = PACKAGE_VERSION_PATTERN.sub(rf"\g<1>{next_frontend_version}\g<3>", cargo_text, count=1)
    cargo_path.write_text(cargo_text, encoding="utf-8")

    package_json_path = FRONTEND_ROOT / "package.json"
    package_json = json.loads(package_json_path.read_text(encoding="utf-8"))
    package_json["version"] = next_frontend_version
    package_json_path.write_text(json.dumps(package_json, indent=2) + "\n", encoding="utf-8")

    update_workflow_env_pins(FRONTEND_ROOT, upstream_channel, wasm_bindgen_ver)

    if not skip_cargo_update:
        subprocess.run(
            ["cargo", "update", "-p", "rings-node", "-p", "rings-webview", "-p", "rings-test-support"],
            cwd=str(FRONTEND_ROOT),
            check=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
        )

    print(f"Synchronized rings-frontend {next_frontend_version} with Rings {tag}")
    return True


def main(argv: list[str]) -> int:
    """CLI entrypoint for `sync_rings_release.py`."""

    parser = argparse.ArgumentParser(description="Sync rings-frontend to a Rings v* release tag.")
    parser.add_argument("--tag", required=True, help="Target Rings release tag (e.g. v1.0.0-pre.14)")
    parser.add_argument("--skip-cargo-update", action="store_true", help="Skip running cargo update")
    parser.add_argument("--github-output", help="Optional $GITHUB_OUTPUT file path")
    args = parser.parse_args(argv[1:])

    try:
        changed = sync_release(args.tag.strip(), skip_cargo_update=args.skip_cargo_update)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        print(f"sync_rings_release: {error}", file=sys.stderr)
        return 1

    if args.github_output:
        with Path(args.github_output).open("a", encoding="utf-8") as handle:
            handle.write(f"changed={'true' if changed else 'false'}\n")
            handle.write(f"tag={args.tag.strip()}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
