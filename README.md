# Horizon (观澜) — Lightweight Web Browser & Embeddable WebView

[English](README.md) · [简体中文](README.zh-CN.md)

A clean, lightweight web browser for everyday browsing on **macOS**, **Linux**, **Windows**, and **XUOS** — plus an embeddable WebView for adding web pages inside your own apps, and a scriptable headless mode for automated testing and screenshots.

## What It's For & Key Benefits

- **Clean, distraction-free daily browser**: Fast startup, low memory usage, dark & light themes, bookmarks, browsing history, downloads, extensions, a `Cmd/Ctrl+K` command palette, and built-in developer tools.
- **Embed web content in your own apps**: Drop a lightweight, self-contained browser view into desktop, mobile, tablet, or embedded apps without bundling a huge external browser engine.
- **Automate checks & screenshots effortlessly**: Load pages headlessly, block unwanted URLs or trackers, wait for content, run JavaScript, export PNG screenshots or HAR traces, and control multiple tabs from Python, Node.js, or AI agents.
- **Privacy & safety built in**: Blocks unsafe requests, isolates site storage per origin, supports proxies and offline mode, and keeps cookies and settings cleanly stored in your profile folder.
- **Cross-platform consistency**: Runs across macOS, Linux, Windows, and XUOS with native shortcuts (`Cmd` on macOS, `Ctrl` elsewhere) and crisp Chinese/Japanese/English text.

For internal module layout, security boundaries, and subsystem design, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Multi-Platform & Multi-End Matrix

| Target / Form Factor | Window / Display | Audio | Profile / Cache Paths | Modifier Keys | Verification Status |
|---|---|---|---|---|---|
| `macos-arm64` / `macos-x64` | `#window` (pure-Xu AppKit/Metal) | `#audio/stream` | `~/Library/Application Support/Horizon`, `~/Library/Caches/Horizon` | `Cmd` | Compiled, unit-tested, native GUI/headless smoke + `.app` bundle |
| `linux-x64` | `#window` (pure-Xu X11) / headless | `#audio/stream` | `$XDG_DATA_HOME/horizon` / `~/.local/share/horizon` | `Ctrl` | 6-target cross-checked, `horizon.desktop` packaging, CI verified |
| `windows-x64` | `#window` (pure-Xu Win32) / headless | `#audio/stream` | `%LOCALAPPDATA%\Horizon`, `%USERPROFILE%\Downloads` | `Ctrl` | 6-target cross-checked, `Horizon-*-windows-*-setup.exe` (`xu setup` / `XUPACK02`) + `.zip`, CI verified |
| `xuos-x64` / `xuos-arm64` | Ring-3 `XuosRingHeader` + framebuffer VMO | `SYS_SOUND_PLAY` ABI | `/tmp` + VFS `/etc/*.ttf` | `Ctrl` | Compiled to `.xex`, zero external `../xuos` dependency |
| Headless / Mobile / Tablet / Embedded | Software rasterizer + PNG export (`--viewport-only`) | Optional (`--no-audio`) | Default or `--profile-dir <dir>` | Unified mouse/touch/key | Full automated tests + runnable `examples/*.xu` |

## Project Structure (Summary)

Full subsystem details and dependency rules live in [ARCHITECTURE.md](ARCHITECTURE.md) and [RPC_PROTOCOL.md](RPC_PROTOCOL.md):

- `browser/` & `engine/` — Desktop browser interface, built-in `horizon://` pages, developer tools, embeddable WebView API, extensions, and automation server.
- `dom/`, `style/`, `gfx/`, `img/`, `media/` — Page parsing, layout, styling, vector/bitmap graphics, images, audio, and video support.
- `js/`, `wasm/`, `net/` — Scripting, WebAssembly, secure networking, caching, proxies, and isolated site storage.
- `core/`, `i18n/`, `platform/` — Shared utilities, localization (`en-US` / `zh-CN` / `ja-JP`), OS integration, and window/display backends.
- `tests/`, `examples/`, `scripts/` — Automated test suites, embedding & automation examples (including Python/Node.js clients), and packaging scripts.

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
