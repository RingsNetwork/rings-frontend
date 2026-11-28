# Rings Frontend

Zero-Server Static Architecture for Rings: the landing page, interactive runtime
guide, browser node console, Onion WebView, engineering blog (`/blog/`), paper
reader (`/papers/`), and Chrome MV3 extension all build from this standalone
repository and deploy to any static CDN or GitHub Pages (`https://rings.rs`).

The implementation is Rust/Yew. Browser APIs for WebCrypto, MetaMask, and Phantom
are called from Rust through `js_sys` and `wasm_bindgen`; the core application has
no JavaScript source. Extension packaging uses strict TypeScript for the MV3
service worker, wallet bridge, node bridge, and packaging scripts. The build emits
the JavaScript files Chrome and Node load at runtime into ignored generated output
directories; JavaScript is not checked in as source.

The TypeScript gate runs Biome plus `tsc`: Biome enforces formatting, import
organization, `noExplicitAny`, unused-symbol checks, `noVar`, and no non-null
assertions; `tsc` runs strict type checks with no implicit `any`, unchecked
index access, unused locals/parameters, and no emit on error. The docs check
also requires file-level docs and top-level type, interface, function, class, or
enum declarations to have JSDoc.

## Upstream Release Synchronization (`RingsNetwork/rings`)

`rings-frontend` tracks tagged releases of [`RingsNetwork/rings`](https://github.com/RingsNetwork/rings):

- `Cargo.toml` pins `rings-node`, `rings-webview`, and `rings-test-support` by Git `tag`.
- `rings-upstream.json` records the pinned upstream repository, `release_tag`, and `site_ref`
  used by `scripts/ensure_upstream_rings.py` to fetch a sparse checkout of `docs/`, `papers/`,
  `crates/webview/`, `llms.txt`, and `install.sh` into `.upstream-rings/` (overridable via
  `RINGS_UPSTREAM_DIR`).
- `.github/workflows/sync-rings-release.yml` listens for `repository_dispatch` (`rings_released`
  from `RingsNetwork/rings`'s `auto-release.yml`), polls every 6 hours as a fallback, and supports
  manual `workflow_dispatch`. Run locally with:

```sh
python3 scripts/sync_rings_release.py --tag v1.0.0-pre.14
```

## Run as a Web App

```sh
python3 scripts/ensure_upstream_rings.py
trunk serve --release true
```

Then open the Trunk URL. The shell is hash-routed: the landing page is the root, the
guide is `#guide`, and the node console (`#node`) holds the connection, onion proxy,
and custom-message workflows.

## Deploy to rings.rs

The site is published by `.github/workflows/deploy-pages.yml`:

1. `npm run build:web` builds the Trunk + Yew frontend into `dist/`.
2. `mdbook build .upstream-rings/docs --dest-dir dist/docs` renders the upstream documentation book.
3. `.upstream-rings/llms.txt` and `.upstream-rings/install.sh` are copied to the site root, and
   `dist/index.html` is copied to `dist/404.html` as the SPA fallback for path-routed WebView URLs.
4. `python3 scripts/finish_site.py dist` renders `/papers/` (from `.upstream-rings/papers/`) and
   `/blog/` (from `article/`), composes `/index.md`, `/llms-full.txt`, and `/sitemap.xml`, and
   annotates book chapters with canonical URLs and JSON-LD.

## Package as a Chrome Extension

```sh
npm ci --ignore-scripts
npm run package:extension
```

The extension is written to `dist-extension/`. Load that directory from
`chrome://extensions` with developer mode enabled.

## Check

```sh
npm ci --ignore-scripts
npx playwright install chromium
cargo +nightly-2026-07-02 fmt --all -- --check
taplo format --check
npm run package:extension
npm run test:static-shell
npm run test:papers-reader
npm run test:extension-wallet
npm run test:extension-webview
cargo clippy --locked --target wasm32-unknown-unknown --all-targets -- -D warnings
cargo test --locked --release --target wasm32-unknown-unknown
```
