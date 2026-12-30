# Horizon Browser & Web Engine

[English](README.md) · [简体中文](README.zh-CN.md)

Standalone pure-Xu web browser and embeddable WebView engine (`github.com/nouoxu/horizon`) with zero external repository dependencies and multi-platform support across **macOS** (`arm64` / `x64`), **Linux** (`x64`), **Windows** (`x64`), **XUOS** (`xuos-x64` / `xuos-arm64`), and chrome-free **Headless / Mobile / Embedded WebView** targets.

## Multi-Platform & Multi-End Matrix

| Target / Form Factor | Window / Display | Audio | Profile / Cache Paths | Modifier Keys | Verification Status |
|---|---|---|---|---|---|
| `macos-arm64` / `macos-x64` | `#window` (pure-Xu AppKit/Metal) | `#audio/stream` | `~/Library/Application Support/Horizon`, `~/Library/Caches/Horizon` | `Cmd` | Compiled, unit-tested, native GUI/headless smoke + `.app` bundle |
| `linux-x64` | `#window` (pure-Xu X11) / headless | `#audio/stream` | `$XDG_DATA_HOME/horizon` / `~/.local/share/horizon` | `Ctrl` | 6-target cross-checked, `horizon.desktop` packaging, CI verified |
| `windows-x64` | `#window` (pure-Xu Win32) / headless | `#audio/stream` | `%LOCALAPPDATA%\Horizon`, `%USERPROFILE%\Downloads` | `Ctrl` | 6-target cross-checked, `Horizon-*-windows-*-setup.exe` (`xu setup` / `XUPACK02`) + `.zip`, CI verified |
| `xuos-x64` / `xuos-arm64` | Ring-3 `XuosRingHeader` + framebuffer VMO | `SYS_SOUND_PLAY` ABI | `/tmp` + VFS `/etc/*.ttf` | `Ctrl` | Compiled to `.xex`, zero external `../xuos` dependency |
| Headless / Mobile / Tablet / Embedded | Software rasterizer + PNG export (`--viewport-only`) | Optional (`--no-audio`) | Default or `--profile-dir <dir>` | Unified mouse/touch/key | Full automated tests + runnable `examples/*.xu` |

## Layered Architecture (13 Acyclic Packages)

See [ARCHITECTURE.md](ARCHITECTURE.md) for full dependency DAG, security boundaries, HA design, and subsystem internals.

- `core/` (`primitives.xu`, `util.xu`, `color.xu`, `html_util.xu`, `bitmap_font.xu`, `url.xu`, `bidi.xu`, `encoding.xu`, `gbk_table.xu`, `theme_css.xu`): Shared constants, structs, URL/SOP/color/CSS utilities, HTML dark-mode detection, GBK/UTF-8 decoding tables, and dual-mode CSS token sheets.
- `i18n/` (`i18n.xu`): UI localization dictionary (`en-US` / `zh-CN` / `ja-JP`).
- `platform/` (`caps.xu`, `paths.xu`, `desktop.xu`, `gpu_desktop.xu`, `framebuffer.xu`, `cancel.xu`, `hosted_stubs.xu`, `macos_arm64.xu`, `wasm_jit_stub_macos_x64.xu`, `wasm_jit_stub_non_macos.xu`, `xuos.xu`, `xuos_abi.xu`): Unified `PlatformCaps`, `platform_warm_desktop_stack()`, OS-native profile/cache/downloads directories, crash-safe atomic file writes (`atomic_write_file`), OS-adaptive shortcuts & pan-Unicode system script/fallback font discovery, `#window` + `#audio/stream` + Metal swapchain presenter with software fallback (`$hosted`), self-contained XUOS Ring-3/XuRing ABI (`$xuos`).
- `gfx/` (`batch2d.xu`, `canvas2d_shapes.xu`, `canvas2d_text.xu`, `canvas2d_effects.xu`): Software 2D rasterizer, 2D command batcher, gradients, shadows, vector primitives, TTF/CJK typography.
- `dom/` (`dom.xu`, `html_parser.xu`, `selector.xu`, `serialize.xu`, `inline_style.xu`, `forms.xu`, `shadow.xu`, `a11y.xu`): Live DOM tree, HTML5 foreign SVG/MathML/form state/validation/template parsing, Declarative Shadow DOM & `getHTML`/`setHTMLUnsafe`/`parseHTMLUnsafe`, Invoker Commands (`command`/`commandfor`), `ElementInternals` & `:state(...)`, atomic `moveBefore`, exclusive `<details name>`, `<dialog closedby>`, `inert` subtrees, geometry & event dispatch, and selector matching (`querySelector` / `matches`).
- `img/` (`blit.xu`, `codec.xu`, `svg.xu`, `cache.xu`, `vp8.xu`): PNG/JPEG/GIF (including animated GIF)/ICO/WebP (lossless `VP8L` + pure-Xu RFC 6386 lossy `VP8 ` & RFC 9649 `VP8X`/`ALPH`)/BMP/SVG (with CSS clipping) decoder and rasterizer.
- `media/` (`media.xu`): HTML5 `<audio>`/`<video>` with HLS/WebVTT tracks, `canPlayType`, `TimeRanges`, per-origin isolation, WebAudio DSP state, and `#media/xumbridge` codec reporting.
- `wasm/` (`types.xu`, `decode.xu`, `validate.xu`, `compile.xu`, `exec.xu`, `playground.xu`, `wasi.xu`, `simd.xu`, `jit.xu`): Wasm 2.0 + Fixed-Width SIMD128 (236 `0xFD` ops) validator, pure-Xu interpreter, AArch64 baseline JIT, and full JS API (`Memory`, multi-table `Table` with `funcref`/`externref`, `Global`, `compileStreaming`/`instantiateStreaming`, re-entrant host calls).
- `net/` (`url_ua.xu`, `cookies.xu`, `storage.xu`, `http_codec.xu`, `transport.xu`, `prefetch.xu`, `woff.xu`, `parallel.xu`, `resilience.xu`, `cache.xu`, `csp.xu`, `woff2.xu`): Pure-Xu TLS 1.3/1.2, HTTP/1.1 framing + `PATCH` + HTTP/2, coroutine-parallel subresource prefetch (`parallel.xu`, `prefetch.xu`), HTTP/HTTPS proxy (`HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY`/`NO_PROXY` + `CONNECT`), idempotent retry backoff, bounded RFC-7234 `ETag`/`Last-Modified`/`Cache-Control` 304 cache, cookie/CORS/CSP/SSRF guards, WOFF2→TTF webfont decoding, gzip/brotli/zstd/deflate, and origin-scoped `localStorage`/`IndexedDB` persistence (zero `net/ -> img/` coupling).
- `style/` (`types.xu`, `asset_loader.xu`, `css_values.xu`, `css_decls.xu`, `css_decls_visual.xu`, `css_decls_layout.xu`, `css_merge.xu`, `css_media.xu`, `css_sheet.xu`, `css_supports_resolve.xu`, `anim.xu`, `layout_types.xu`, `layout_cascade.xu`, `layout_box_tree.xu`, `layout_ifc.xu`, `layout_flex_grid.xu`, `layout_table_bfc.xu`, `layout_emit.xu`, `layout_entry_dyn.xu`, `mathml.xu`): CSS3/4 cascade (`calc()`/`min()`/`max()`/`clamp()`, `var()`, multi-level `@layer`, `@import`, `:has()`/`:is()`/`:where()`/`:state()`, complex `@media` range queries, `@supports selector(...)`), cached image/webfont loading (`asset_loader.xu`), CSS Scroll-Driven Animations (`scroll()`, `view()`, named timelines, `animation-range`), View Transitions (`view-transition-name`), `field-sizing`/`interpolate-size`, BFC/IFC/Flexbox/Grid (`subgrid`/`auto-fit`/`minmax`)/Table layout, anchor positioning, stacking-context compositing, `object-fit`/`background-repeat`, 2D/3D CSS transforms & hit-testing, MathML Core 2D formula layout (`mathml.xu`), and zero-relayout inner scroll.
- `js/` (`value.xu`, `parse.xu`, `stdlib.xu`, `canvas.xu`, `webgl_*.xu`, `webgl2.xu`, `wgsl.xu`, `webgpu.xu`, `webaudio.xu`, `urlpattern.xu`, `vm.xu`, `vm_init.xu`, `vm_computed_style.xu`, `vm_dom_props.xu`, `builtins_core.xu`, `builtins_object.xu`, `builtins_array_str.xu`, `builtins_promise_iter.xu`, `builtins_date.xu`, `builtins_web_helpers.xu`, `webapi.xu`, `web_*.xu`, `async_net.xu`, `streams.xu`, `gc.xu`, `worker.xu`, `service_worker.xu`, `webrtc_*.xu`, `websocket.xu`, `bc.xu`, `eval.xu`, `eval_*.xu`): ES2025/2026 VM with synchronous bytecode compiler/VM (`bc.xu`), object shape tree (`JsShape`), decomposed `JsVm` sub-structs (`JsVmIme`/`JsVmImportMap`/`JsVmWebPlatform`), and monomorphic shape/env inline caches (`JsBcIc`) with transparent AST fallback, strict mode, TDZ, execution budget, ESM live bindings/re-exports/`import.meta`/dynamic `import()`/TLA/Import Attributes `with { type: 'json' }`/Import Maps, mark-sweep GC + weak ephemerons, internal-slot security hardening, non-blocking async `fetch`+`AbortController`/`AbortSignal.timeout`/XHR2/`EventSource`, `URLPattern`, `Document.prototype.startViewTransition`, Drag & Drop (`DataTransfer`/`DragEvent`/`FileList`), Async `ClipboardItem`, AOM/ARIA reflection, WAAPI (`KeyframeEffect`/`Animation`/`DocumentTimeline`), modern `Intl` (`Segmenter`/`PluralRules`/`ListFormat`/`DisplayNames`), `CookieStore`, Brotli/Zstd `CompressionStream`, real `MutationObserver`/`IntersectionObserver`/`ResizeObserver`/`PerformanceObserver`, RGBA Canvas 2D (`Path2D`) + `OffscreenCanvas` + `ImageBitmap`/`createImageBitmap`, software WebGL 1.0/2.0 + GLSL ES 1.00/3.00, software WebGPU + WGSL compute/render engine, WebAudio DSP graph, WebCrypto (`HMAC`/`AES-GCM`), `CacheStorage`/`Cache`, persistent `IndexedDB`, isolated JS `Worker`, same-origin `SharedWorker` & `BroadcastChannel`, WebRTC 1.0 & WebSocket stacks.
- `engine/` (`config.xu`, `ext.xu`, `manifest.xu`, `doc_fetch.xu`, `doc_init.xu`, `doc_scripts.xu`, `health.xu`, `input.xu`, `fonts.xu`, `storage.xu`, `context.xu`, `rpc.xu`, `rpc_horizon.xu`, `rpc_cdp.xu`, `rpc_bidi.xu`, `webview.xu`, `webview_nav.xu`, `webview_input.xu`, `webview_query.xu`, `render_dl.xu`, `render_paint.xu`, `render_tiles.xu`, `surface_texture.xu`, `perception_view.xu`): Chrome-free multi-end `WebView` API (`engine_config_mobile`/`tablet`/`headless`/`set_form_factor`) sharing unified HTTP/form fetch (`doc_fetch.xu`), HTML5/CSS/WebFont/iframe bootstrap (`doc_init.xu`), and two-stage script execution (`doc_scripts.xu`) with `browser/`, external GPU surface texture bridge (`surface_texture.xu`), declarative extension bundles (`load_extension_dir`, `set_extension_enabled`, `reload_extension`, `unload_extension`, `manifest.json` with `content_scripts`, `net_rules`, `routes` and path-traversal guards), `EngineContext` multi-tab sessions, atomic TSV cookie/localStorage/extension persistence (`storage.xu`), URL block/header policy engine, `DOC_START`/`DOC_END` user scripts & user styles, opt-in `window.horizon.postMessage` host bridge, unified touch/mouse/wheel/key input, DOM selector actions & observability (`click_selector`, `fill_selector`, `query_selector_all_json`, `wait_for_selector`, `wait_for_js`, `console_logs_json`, `cookies_json`, `local_storage_json`, `screenshot_png_base64`), HAR export, multi-context/multi-page NDJSON stdio RPC daemon ([RPC_PROTOCOL.md](RPC_PROTOCOL.md)), circuit breaker (`OK -> DEGRADED -> TRIPPED -> recover()`), and single-line JSON diagnostics (`diagnostics_json()`).
- `browser/` (`state.xu`, `theme.xu`, `chrome_layout.xu`, `components.xu`, `command_palette.xu`, `page_shell.xu`, `builtin_pages.xu`, `prefs.xu`, `tab_manager.xu`, `navigation.xu`, `chrome_render.xu`, `devtools.xu`, `input_mouse.xu`, `input_key.xu`, `viewport_interact.xu`): Multi-tab browser shell with synchronized **Obsidian Dark** / **Warm Titanium Paper Light** themes ([DESIGN.md](DESIGN.md)), `Cmd/Ctrl+K` Command Palette, Quiet Horizon Capsule & layered Site/Engine popover, DevTools 2.0 (live viewport box-model highlight overlay, DOM tree indentation/`[hidden]` badges, clickable Network request details), built-in `horizon://` pages (`home`, `net`, `extensions`, `settings`, `bookmarks`, `history`, `downloads`, `docs`, `html5test` 66/66 verified), shared `BrHttpCache`, atomic persistent `cookies.tsv` & `extensions.tsv` (`--profile-dir`), `--offline` & `--user-agent` parity, top-level & subresource policy enforcement, per-tab JS circuit breaker, and chrome UI rendering.
- `tests/` (`browser_test.xu`, `xuui_webview_test.xu`, `suites/{harness,core_net_dom,style_layout,js_runtime,js_webapis,wasm_media,engine_browser}.xu`): Thin `@main` test runner dispatching 122 modular test suites across domain files plus embedded `xuui` WebView verification.
- `examples/` (`embed_webview.xu`, `headless_audit.xu`, `test_extensions.py`, `rpc_client.py`, `rpc_client.mjs`, `sample_extension/`): Runnable WebView embedding, mobile/policy/host-bridge automation examples, end-to-end extension CLI/RPC/browser-shell test suite, sample declarative extension bundle, and zero-dependency Python & Node.js stdio RPC client SDKs.
- `scripts/` (`check_version.py`, `install_xu_sdk.py`, `package.py`): Version alignment + standalone boundary checker, SHA-256 verified Xu SDK installer, and cross-platform distribution/macOS `.app` packager.

## Prerequisites

- **Xu Toolchain** (`../xu/bin/xu` or `xu` in `PATH`, pinned to `xu.xun`; zero external SDL3 dependency).

## Quick Start & CLI Options

```bash
# Build native binary and inspect capabilities
make build
./build/horizon --version
./build/horizon --caps
./build/horizon --smoke
./build/horizon self-update --check          # SHA-256 verified (+ optional Ed25519)
./build/horizon self-update --rollback       # Restore previous binary/.app from .prev backup

# Launch GUI (desktop) or built-in WebRTC demo
./build/horizon
./build/horizon horizon://webrtc

# Headless / Multi-End WebView, Automation CLI & Stdio RPC SDK
./build/horizon --headless --viewport-only --mobile --dump-diag-json "data:text/html,<h1>Mobile</h1>"
./build/horizon --headless --viewport-only --block-url "*://tracker.test/*" --dump-diag-json "https://tracker.test/ad"
./build/horizon --headless --viewport-only --wait-selector "#ready" --eval-js "document.title" --dump-dom "data:text/html,<h1 id=ready>OK</h1>"
./build/horizon --headless --viewport-only --dump-har "data:text/html,<h1>Trace</h1>"
./build/horizon --headless --viewport-only --load-extension examples/sample_extension --dump-diag-json "app://ext-demo/index.html"
./build/horizon --serve-stdio   # Multi-context/multi-page NDJSON stdio RPC server (see RPC_PROTOCOL.md)
./build/horizon --headless --viewport-only --tablet --user-agent "CustomApp/1.0" --screenshot build/tablet.png "https://xulang.org/"
./build/horizon --headless --profile-dir /tmp/my-profile horizon://settings

# Examples, tests, static cross-checks, standalone verification, and packaging
make example
make audit-example
make ext-test
make rpc-test
make rpc-node-test
make test
make check
make all-targets
make verify-version
make verify-standalone
make xuos-x64 xuos-arm64
make package
make package-macos-app   # on macOS
```

## Embedding `horizon/engine`

```xu
@main

hplat #"github.com/nouoxu/horizon/platform"
hengine #"github.com/nouoxu/horizon/engine"

fn main() int {
    $fonts := hengine.engine_fonts_load(false) >>> (err) { << 1 }
    hengine.engine_fonts_bind_svg($&fonts)

    $cfg := hengine.engine_config_mobile()
    cfg.enable_host_bridge = true
    $wv := hengine.webview_new(cfg)
    wv.add_net_policy("*://ads.example/*", hengine.ENG_ACT_BLOCK, "", "")
    wv.add_user_script("app://*", "window.horizon.postMessage('boot', 'ok');", hengine.ENG_RUN_DOC_START)
    wv.register_route("app://home", "text/html", "<html><body><h1>Hello Horizon</h1></body></html>")

    _ := wv.navigate("app://home")
    _ := wv.send_touch(hengine.ENG_TOUCH_START, 1, 120, 400)
    _ := wv.send_touch(hengine.ENG_TOUCH_END, 1, 120, 400)
    println(wv.diagnostics_json())
    wv.close()
    << 0
}
```


## References & Acknowledgments

See [REFERENCES.md](REFERENCES.md) for the academic papers, technical specifications, and standards cited by this repository (audited and updated before every release).

## License

MIT License — see [LICENSE](LICENSE).
