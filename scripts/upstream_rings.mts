/**
 * Resolves the pinned upstream `RingsNetwork/rings` checkout directory for build and test scripts.
 */

import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join, resolve } from "node:path";

/**
 * Returns the absolute path to the upstream `RingsNetwork/rings` checkout matching `rings-upstream.json`
 * (or `RINGS_UPSTREAM_DIR` when explicitly provided by the caller).
 */
export function resolveUpstreamRingsRoot(frontendRoot: string): string {
  // biome-ignore lint/complexity/useLiteralKeys: tsconfig enables noPropertyAccessFromIndexSignature
  const override = process.env["RINGS_UPSTREAM_DIR"]?.trim();
  if (override) {
    return resolve(override);
  }
  const cached = resolve(frontendRoot, ".upstream-rings");
  if (existsSync(join(cached, "docs", "theme", "index.hbs"))) {
    return cached;
  }
  const stdout = execFileSync("python3", [join(frontendRoot, "scripts", "ensure_upstream_rings.py")], {
    cwd: frontendRoot,
    encoding: "utf8",
    timeout: 120_000,
  });
  return resolve(stdout.trim());
}
