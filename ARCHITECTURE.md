# Horizon Architecture

Horizon is structured as a standalone, strictly acyclic pure-Xu codebase (`github.com/xu-language/horizon`) designed for both full desktop/OS browser shells and chrome-free embedded headless/mobile WebViews.

## 1. Layering & Acyclic Package DAG

Packages strictly depend downward with zero cycles and zero external sibling checkout assumptions:

```
                       main.xu / cli.xu / run_headless.xu / run_gui.xu (CLI / event loops)
                          |
                       browser (tabs, horizon:// pages, window chrome)
                          |
                       engine (WebView, presets, policies, user scripts/styles, HA, unified input)
                     /    |     \
                   js   style   fonts/render
                  /  \   /   \
               dom   net   img  media  wasm
                      |     |     |     |
                      +-----+--+--+-----+
                               |
                      gfx   platform   i18n
                       \       |       /
                        +------+------+
                               |
                             core
```

- **Chrome vs Engine Separation**: `engine/` (`WebView`, `EngineConfig`, `EngineFonts`, `render_to_raster`, `save_screenshot_png`) contains zero browser chrome dependencies (`browser/` imports `engine/` or lower layers, never the reverse).
- **Standalone Boundary**: `platform/xuos_abi.xu` and `platform/xuos.xu` embed the Ring-3 XuRing & VFS/net/audio syscall ABI directly in-repo. `scripts/check_version.py` enforces zero `../xuos` references.

## 2. Multi-Platform Abstraction (`platform/`)

- **Capabilities (`platform/caps.xu`)**: `platform_caps()` exposes OS identity (`PLAT_MACOS`, `PLAT_LINUX`, `PLAT_WINDOWS`, `PLAT_XUOS`), window control side, HiDPI support, Wasm AArch64 baseline JIT availability, keyboard modifier label (`platform_mod_label()` -> `Cmd` vs `Ctrl`), stack warming (`platform_warm_desktop_stack()`), and asset discovery (`platform_find_asset()` with `HORIZON_ASSETS`, executable-relative `assets/`, pan-Unicode system script fonts via `platform_system_script_fonts()`, and OS symbol/fallback TTFs via `platform_system_fallback_fonts()`).
- **Native Paths (`platform/paths.xu`)**: `platform_resolve_data_dir`, `platform_resolve_cache_dir`, and `platform_resolve_downloads_dir` map persistent state (bookmarks, history, prefs, session, downloads, `horizon_ls.txt`, `cookies.tsv`) to native OS directories (`~/Library/...` on macOS, XDG dirs on Linux, `%LOCALAPPDATA%` / `%APPDATA%` / `%USERPROFILE%\Downloads` on Windows, `/tmp` on XUOS), with runtime override via `--profile-dir` / `HORIZON_PROFILE_DIR`. All persistent browser and engine writes use `atomic_write_file`.
- **Desktop & OS Backends**:
  - `platform/desktop.xu` & `platform/gpu_desktop.xu`: `#window` + `#audio/stream` pure-Xu OS desktop integration (macOS AppKit/Metal, Linux X11/Vulkan, Windows Win32/D3D12) with Metal swapchain presenter and software fallback (zero external SDL3 dependency).
  - `platform/hosted_stubs.xu`, `platform/wasm_jit_stub_non_macos.xu`, `platform/wasm_jit_stub_macos_x64.xu`, and `platform/framebuffer.xu`: consolidated hosted stubs, Wasm JIT platform stubs, and shared framebuffer/glyph conversion utilities.
  - `platform/cancel.xu`: Crash-safe `atomic_write_file` (`.tmp` write + atomic rename on hosted systems) and cancellation polling.

## 3. Networking, Security & Resilience (`net/`, `core/`, `js/`, `wasm/`)

- **Security Redlines**:
  - Strict origin/cookie isolation (Domain anti-public-suffix matching, Path prefix matching, `Secure` & `HttpOnly` enforcement, `net/csp.xu` CSP/CORS origin verification).
  - HTTP header CRLF sanitization (`br_sanitize_hdr_part`), SSRF prevention on redirect chains, restricted `file://` path traversal checks, and URL userinfo stripping from diagnostics logs.
  - Hardened Wasm 1.0 structural/type validator (`wasm/validate.xu`, alongside `wasm/{types,decode,wasi,compile,exec,playground,simd}.xu`) prior to execution, full Wasm JS API (`Memory`/`Table`/`Global`/streaming/re-entrant host calls), and isolated HJS internal slots (`js_is_internal_non_sym_key`) + `JsEnv.is_isolated` Worker/PaintWorklet scoping.
  - Modern web platform APIs (`js/web_dnd_a11y.xu`, `js/web_cssom.xu`, `js/web_storage_fs.xu`, `js/web_dom_ext.xu`, `js/web_media_ext.xu`, `js/web_geometry_intl.xu`, `js/web_platform_ext.xu`, `js/webcrypto.xu`): Drag & Drop, `ClipboardItem`, WAI-ARIA 1.2 AX tree, WAAPI, `Intl.Segmenter`, `CookieStore`, OPFS (`navigator.storage.getDirectory` + Worker `createSyncAccessHandle`), Web Locks (`navigator.locks`), Navigation API (`window.navigation`), `URL.parse`/`canParse`, CSS Typed OM, CSS Custom Highlights, CSS Houdini Paint Worklet (`paint()`), `MediaRecorder`, WebCodecs (`VideoFrame`/`AudioData`/`ImageDecoder`/`VideoColorSpace`), `MediaCapabilities`, Permissions, Wake Lock, Screen Orientation, HTML Sanitizer (`Sanitizer`, `el.setHTML`, `Document.parseHTML`), Trusted Types (`window.trustedTypes`), `ReportingObserver`, Asymmetric WebCrypto (`Ed25519`, `ECDSA` P-256/P-384/P-521, `ECDH`, `X25519`/`X448` + OKP JWK), WebAuthn Level 3 virtual passkeys, responsive `<img>` `currentSrc`/`decode`, `CloseWatcher`, Picture-in-Picture, Web Speech Synthesis, Gamepad, Notifications, Battery, Geolocation, Prioritized Task Scheduling (`scheduler.postTask`/`yield`, `TaskController`/`TaskSignal`), `requestIdleCallback`, `VisualViewport`, WebCrypto `PBKDF2`/`HKDF`/`AES-CBC`/`AES-CTR`/`AES-KW`/`wrapKey`/`unwrapKey`/`JWK`, live CSSOM grouping & keyframes mutation, `URL.revokeObjectURL`, Push/Sync/Payment/DeviceOrientation/DeviceMotion, Web Share, Badging, typed Web Vitals & Performance Timing (`PerformanceNavigationTiming`, `PerformanceResourceTiming`, `FP`/`FCP`/`LCP`/`CLS`/`INP`), WebCrypto RSA (`RSA-OAEP`, `RSASSA-PKCS1-v1_5`, `RSA-PSS`, RSA JWK), `ByteLengthQueuingStrategy`/`CountQueuingStrategy`/`ReadableStream.from`, XPath 1.0 (`document.evaluate`, `XPathResult`, `XPathEvaluator`), live `FontFace`/`FontFaceSet`, Fullscreen API (`:fullscreen`/`::backdrop`), live `MediaQueryList` changes, CSSOM View (`checkVisibility`, `caretPositionFromPoint`, `scrollend`), Page Visibility, Media Session, EyeDropper, Keyboard Map, Geometry Interfaces (`DOMPoint`/`DOMRect`/`DOMQuad`/`DOMMatrix`), ECMA-402 `Intl.Locale`/`Intl.DurationFormat`/`getCanonicalLocales`/`supportedValuesOf`, `SpeechRecognition`, Client Hints (`userAgentData`), `NetworkInformation`, `VirtualKeyboard`, `WindowControlsOverlay`, Document PiP, `ScrollTimeline`/`ViewTimeline`, `CSSPositionTryRule`, `CSSViewTransitionRule` (`@view-transition`), `PressureObserver`/`PressureRecord`, `IdleDetector`, `window.getScreenDetails()` (`ScreenDetails`/`ScreenDetailed`), `EditContext`/`TextUpdateEvent`, `WebSocketStream`, `ChaCha20-Poly1305`/`Ed448`/`SHA-3`/`Argon2id`, File System Access Pickers (`showOpenFilePicker`/`showSaveFilePicker`/`showDirectoryPicker`), CSS Typed OM Transforms & Math (`CSSTransformValue`, `CSSMath*`), `WebTransport`, Pointer Lock 2.0, `StaticRange`, SW extensions (`periodicSync`/`backgroundFetch`/`navigationPreload`/`index`), Post-Quantum WebCrypto (`ML-KEM-768`/`1024`, `ML-DSA-65`, `KMAC128`/`256`, `SHAKE128`/`256`), Speculation Rules/Prerendering, `isEqualNode`/`normalize`, `AudioWorklet`/`ConstantSource`/`ChannelSplitter`/`Merger`, `PasswordCredential`/`FederatedCredential`, Presentation API, Contact Picker, and standard platform Event constructors.
  - Real WebCrypto (`js/webcrypto.xu`: `crypto.getRandomValues` + `crypto.subtle` `HMAC`/`AES-GCM`/`SHA-*`), GBK/UTF-8 charset sniffing (`core/encoding.xu`, `core/gbk_table.xu`), and origin-scoped persistent `localStorage` & `IndexedDB` (`net/storage.xu`).
- **Proxy, Retries, WebFonts & Caching**:
  - `net/resilience.xu`: Resolves `HTTPS_PROXY`, `HTTP_PROXY`, `ALL_PROXY`, and `NO_PROXY` wildcard/suffix rules, performing HTTP forward requests or TLS `CONNECT` tunnels plus bounded idempotent (`GET`/`HEAD`/`OPTIONS`) retry with exponential backoff (`150ms`..`1200ms`).
  - `net/cache.xu`: Bounded RFC-7234 LRU HTTP cache supporting `Cache-Control` (`no-store`, `no-cache`, `must-revalidate`, `max-age`), `ETag` (`If-None-Match`), `Last-Modified` (`If-Modified-Since`), HTTP `304` revalidation, `PATCH`/HTTP/2 framing, and private-session opt-out.
  - `net/woff2.xu` & `net/woff.xu`: Pure-Xu WOFF/WOFF2→TTF table/Brotli decoders backing `@font-face` and SVG webfont binding.
  - `net/url_ua.xu`, `net/cookies.xu`, `net/http_codec.xu`, `net/transport.xu`, `net/prefetch.xu`, & `net/parallel.xu`: Split networking layer with zero `net/ -> img/` reverse dependency (enforced by `scripts/check_version.py`), unified cross-platform coroutine-parallel subresource prefetching, and cached asset/webfont loading delegated to `style/asset_loader.xu`.

## 4. Extensibility, Multi-End Input & High Availability (`engine/`)

- **Extensibility (`engine/ext.xu`, `engine/manifest.xu`, `engine/webview.xu`)**:
  - Network policy engine (`add_net_policy` with `ENG_ACT_BLOCK` and `ENG_ACT_ADD_HEADER`, evaluated across top-level navigations, redirects, external scripts, and CSS/image subresources).
  - Declarative extension bundles (`manifest.xu`, `--load-extension <dir>`, `load_extension_dir`, `set_extension_enabled`, `reload_extension`, `unload_extension`) loading owner-scoped `content_scripts` (`js`/`css`/`run_at`), `net_rules`, and `routes` (virtual `app://` assets resolved as cached stylesheets/images with strict path-traversal rejection and atomic `extensions.tsv` profile persistence).
  - `add_user_script` (`ENG_RUN_DOC_START` / `ENG_RUN_DOC_END`) and `add_user_style` matched against wildcard URL patterns.
  - Opt-in sandboxed bidirectional host bridge (`enable_host_bridge`): injects `window.horizon.postMessage(ch, payload)` into JS, drained via `drain_host_messages()`, and `emit_host_event(name, json)` dispatches `CustomEvent` back to page listeners. Disabled by default.
- **Multi-End Presets & Input (`engine/config.xu`, `engine/input.xu`)**:
  - `engine_config_default()`, `engine_config_mobile()` (`390x844@2x`, touch), `engine_config_tablet()` (`820x1180@2x`, touch), `engine_config_headless()`.
  - Unified `send_touch` (gesture move/swipe scrolling + tap-to-click), `send_mouse` (hover/focus/click), `send_wheel`, `send_key` (DOM `keydown` dispatch + scroll key fallbacks), `set_dark_mode`, and `set_zoom`.
- **High Availability (`engine/health.xu`)**:
  - Consecutive JS/DOM-budget error tracker transitions `ENG_HEALTH_OK -> ENG_HEALTH_DEGRADED -> ENG_HEALTH_TRIPPED`, short-circuiting runaway scripts until explicit host recovery (`wv.recover()`).
  - `wv.diagnostics_json()` emits single-line escaped JSON telemetry (`url`, `status_code`, `form_factor`, `touch_enabled`, `dom_nodes`, `health`, `trip_count`, `cache_hits`, `cache_misses`, `last_err`).
- **Session Context, Storage, Query & Stdio RPC (`engine/storage.xu`, `engine/context.xu`, `engine/rpc.xu`)**:
  - `EngineContext` shares cookie jars, `BrHttpCache`, network policy rules, and user scripts/styles across isolated child `WebView` instances.
  - `storage.xu` persists cookies and `localStorage` via crash-safe atomic TSV files (`atomic_write_file`) and exposes MIME mapping (`eng_mime_for_path`).
  - `webview.xu` provides `query_selector_*`, `query_selector_all_json`, `wait_for_selector`, `wait_for_js`, `click_selector`, `fill_selector`, `set_form_factor`, `reload`, `register_route_file`, `console_logs_json`, `cookies_json`, `local_storage_json`/`set_local_storage`/`clear_local_storage`, `set_cookie`, `screenshot_png_base64`, and `export_har_json`.
  - `engine/rpc.xu` (with protocol handlers `engine/rpc_horizon.xu`, `engine/rpc_cdp.xu`, `engine/rpc_bidi.xu`) provides `EngineRpcSession` for multi-context (`<= 16`), multi-page (`<= 32`) NDJSON stdio RPC automation (`horizon --serve-stdio`, [RPC_PROTOCOL.md](RPC_PROTOCOL.md)) with shared slot reuse and context sync across native Horizon, **Chrome DevTools Protocol (CDP)**, and **W3C WebDriver BiDi** JSON-RPC adapters, lazy font loading, and Python/Node.js SDK clients (`examples/rpc_client.py`, `examples/rpc_client.mjs`).
  - `engine/surface_texture.xu` provides the external GPU surface texture bridge for embedders.

## 5. Browser Shell UI Architecture & HA Parity (`browser/`)

- **Modular Browser UI** (zero mutable globals across `browser/`):
  - `theme.xu`: Dual-mode **Obsidian Dark** & **Warm Titanium Paper Light** semantic palette (`HorizonTheme`, `br_theme_resolve`, WCAG AA light-mode `sem_ok`/`sem_warn`, private frame tinting, and `XuIcons` internal page icon mapping — documented in [DESIGN.md](DESIGN.md)).
  - `chrome_layout.xu`: Single-source-of-truth geometry (`ChromeLayout`, `br_compute_chrome_layout`, smart `bookmarks_bar_mode` auto-collapse, quiet bottom defaults, `--width 320` responsive omnibox clamp, and dynamic Quiet Horizon Capsule state/width via `br_capsule_state`).
  - `components.xu`: Shared surface cards (`ui_draw_surface_card`), icon buttons (`ui_draw_icon_btn`), Horizon Brand Line (`ui_draw_horizon_line`), ellipsized floating link hover pill (`ui_draw_hover_link_pill`), UTF-8-safe tab title ellipsis (`br_ellipsize_text`), and wall-clock-timed HUD toasts (positioned above DevTools when open).
  - `command_palette.xu`: `Cmd/Ctrl+K` / `Cmd/Ctrl+Shift+P` Command Palette (`br_palette_items`, `br_palette_scroll_off`, `br_palette_exec`, `ui_draw_command_palette`) surfacing open tabs on empty query, supporting scroll windowing (`<= 24` matched items), paste, caret display, and right-aligned muted category subtitles across `en-US`, `zh-CN`, and `ja-JP`.
  - `page_shell.xu` & `core/theme_css.xu`: Single-source dual-mode CSS token system (`hz_design_tokens_css` + `hz_lab_page_css`) powering both `browser/` shells (`hz_render_app_shell`, `hz_render_start_shell`, `hz_render_notice_shell`, `hz_render_reader_shell`) and lower-layer `js/` + `wasm/` pages while keeping the DAG strictly acyclic. Multi-platform runtime locale switching (`en-US`, `zh-CN`, `ja-JP`) is wired via `--locale`, `HORIZON_LOCALE`, `horizon://settings?locale=`, and `i18n/i18n.xu`.
- `AqBrowserState` shares a bounded LRU `BrHttpCache`, `EngineNetPolicyRule` rules (enforced across navigations, external scripts, and `<link rel="stylesheet">` CSS subresources), `EngineUserScript` (`DOC_START`/`DOC_END`), `EngineUserStyle`, `EngineRouteRule`, and `EngineExtensionInfo` bundles (`--block-url`, `--user-script`, `--user-style`, `--load-extension`, `--offline`, `--user-agent`).
- Persistent cookies (`cookies.tsv`) and extensions (`extensions.tsv`) load/save atomically per `--profile-dir` via `horizon://settings?cookies=save|load`, `horizon://extensions?save=1|load=1`, and startup/shutdown hooks.
- Each `AqBrowserTab` tracks an independent `EngineHealthState` circuit breaker across deferred scripts, timers, and RAF frames, short-circuiting tripped tabs without affecting sibling tabs.
- `horizon://net` surfaces live `HTTP Cache`, `Policy Rules`, `Offline Mode` toggle (`?offline=0|1`), and `Tab Health` tables with one-click `horizon://net?recover=<idx>` recovery; `horizon://extensions` surfaces loaded extension bundles (enable/disable/reload/remove/save/load), virtual routes, active policy rules, user scripts, and user styles with clear controls; DevTools 2.0 adds a live viewport box-model highlight overlay, DOM tree indentation with `[hidden]` badges, and clickable Network request details (`browser/builtin_pages.xu`, `browser/devtools.xu`, `browser/chrome_render.xu`).
- Browser shell modules are organized by domain: `browser/{builtin_pages,prefs,tab_manager,navigation,chrome_render,devtools,input_mouse,input_key,viewport_interact}.xu` alongside `theme.xu`, `chrome_layout.xu`, `components.xu`, `command_palette.xu`, `page_shell.xu`, and `state.xu`.

## 6. Web Platform & Engine Unification (`engine/doc_init.xu`, `style/`, `js/`, `img/`, `media/`)

- **Unified Document Bootstrap & Pipelines (`engine/doc_fetch.xu`, `engine/doc_init.xu`, `engine/doc_scripts.xu`, `engine/config.xu`, `engine/storage.xu`, `engine/manifest.xu`, `engine/webview{,_nav,_input,_query}.xu`, `engine/render_{dl,paint,tiles}.xu`, `xuui/mod.xu`)**: `WebView`, `xuui/mod.xu` (via `WebView.{hit_test,inject_css,ime_caret_rect}`), and the desktop/OS shell (`browser/navigation.xu`, `browser/viewport_interact.xu`, `browser/tab_manager.xu`, `browser/chrome_render.xu`) share unified HTTP/POST fetch (`eng_http_fetch_doc`, `eng_parse_data_uri_doc`, `eng_parse_form_submission`, `submit_post`, `eng_drain_pending_form_sub`), stylesheet & iframe sync (`eng_sync_doc_stylesheets`, `eng_sync_doc_iframes`), two-stage script runner (`eng_run_doc_scripts`, `eng_finish_deferred_doc_scripts`), media sync & tick (`eng_sync_vm_media_ex`, `eng_tick_vm_media`), layout rect sync (`eng_sync_layout_rects`), sticky offset (`eng_sticky_dy`), display-list cursor hit-testing (`eng_hit_test_compiled_display_list` + `br_line_cursor_hit`), iframe compiled display-list painting, cookie upsert (`eng_cookie_set`), policy/route cloning (`eng_clone_*`), and form-factor presets (`engine_config_for_form_factor`). All internal tab-creation, restore, download, deferred JS, and POST paths enforce `net_rules`, `routes`, `offline_mode`, `user_scripts`, and `user_styles`.
- **Modularized Rendering & CSS3 Subsystems (`core/`, `style/`, `gfx/`, `img/`)**:
  - `style/` splits cascade/layout into `layout_{types,cascade,box_tree,ifc,flex_grid,table_bfc,emit,entry_dyn}.xu`, `asset_loader.xu`, `css_{values,decls,decls_visual,decls_layout,merge,media,sheet,supports_resolve}.xu`, `types.xu` (`AqCssRule` with `BrCssAnchor`/`BrCssTimeline`/`BrCss3dTransform` sub-structs), and `mathml.xu`.
  - `gfx/` splits 2D rasterization into `batch2d.xu` and `canvas2d_{shapes,text,effects}.xu`.
  - `core/` splits primitives into `{util,color,html_util,bitmap_font,url,bidi,encoding,gbk_table,theme_css}.xu`; `img/` into `{blit,codec,svg,cache,vp8}.xu`.
- **Modularized ES2025 Runtime (`js/`, `dom/`)**:
  - `js/` splits core engine subsystems into `builtins_{core,object,array_str,promise_iter,date,web_helpers}.xu`, `vm.xu`/`vm_{init,computed_style,dom_props}.xu` (`JsVm` with `JsVmIme`/`JsVmImportMap`/`JsVmWebPlatform` sub-structs and leak-free `js_vm_release`), `eval.xu`/`eval_{coro,modules,events}.xu`, `webapi.xu`/`web_{subdoc_forms,editing_range,fetch_buffers,collections,ctors}.xu`, `webgl_{types,glsl_parse,glsl_eval,raster,api}.xu`, and `webrtc_{types_crypto,ice_dtls,sctp_srtp,media_sdp,api}.xu`, alongside specialized modules (`observers`, `perf`, `media_api`, `wasm_api`, `dom_dispatch`, `webcrypto`, `web_dnd_a11y`, `web_cssom`, `web_storage_fs`, `web_dom_ext`, `web_media_ext`, `web_geometry_intl`, `web_platform_ext`, `async_net`, `streams`, `gc`, `worker`, `canvas`, `parse`, `value`, `stdlib`, `service_worker`).
- **Modularized Browser Shell & Tests (`browser/`, `tests/`)**:
  - `AqBrowserTab` replaces legacy cull/elevated CSR arrays and 13 parallel iframe slices with `EngDisplayList` (`br_build_tab_display_list`) and `[]AqTabIframe`; `chrome_render.xu`, `input_mouse.xu`, and `input_key.xu` decompose rendering/input into domain-focused methods.
  - `tests/browser_test.xu` is a thin `@main` runner invoking 122 suites split across `tests/suites/{harness,core_net_dom,style_layout,js_runtime,js_webapis,wasm_media,engine_browser}.xu`.

## 7. Completed Architecture Milestones & Future Work

- **Completed**: Unified HTTP fetch loop & two-stage deferred script runner (`engine/doc_fetch.xu`, `engine/doc_scripts.xu`), `pending_form_sub` / `submit_post` wired into `WebView`, `net/ -> img/` reverse dependency broken (enforced by `scripts/check_version.py`), `net/net.xu` split into 7 domain modules, `engine/webview.xu` (4 files) & `engine/render.xu` (3 files) split, `AqBrowserTab` legacy cull/elevated CSR arrays retired & iframe slices unified into `AqTabIframe`, `JsVm` (359 → 275 fields) & `AqCssRule` (399 → 377 fields) cold sub-structs extracted, mega-functions decomposed across `style/`, `js/`, and `browser/`, and `tests/browser_test.xu` (21kL) modularized into `tests/suites/*.xu`.
- **Future Work**: Continue shrinking remaining large `AqCssRule` / `JsVm` hot fields into domain structs and further subdivide `js/web_cssom.xu` / `js/web_platform_ext.xu` as Web API coverage grows.
