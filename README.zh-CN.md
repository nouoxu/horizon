# Horizon 观澜 — 轻量网页浏览器与可嵌入浏览组件

[English](README.md) · [简体中文](README.zh-CN.md)

一款清爽轻快的跨平台网页浏览器，支持 **macOS**、**Linux**、**Windows** 与 **XUOS** —— 同时也可作为轻量网页组件嵌入你自己的应用，或以无界面模式用于网页自动化测试与批量截图。

## 主要用途与优点

- **清爽省心的日常浏览**：启动快、内存占用低，支持深浅双色主题、书签、历史记录、下载管理、扩展插件、`Cmd/Ctrl+K` 命令面板与内置开发者工具。
- **轻松给应用嵌入网页界面**：无需打包臃肿的外部浏览器内核，即可在桌面、移动、平板或嵌入式应用中显示现代网页内容。
- **自动化检查与批量截图**：支持后台无界面加载网页、拦截指定网址或追踪器、等待元素出现、执行脚本、导出 PNG 截图与网络记录，也可供 Python、Node.js 或 AI 智能体直接调用。
- **安全与隐私保护**：默认限制不安全请求、按站点隔离本地存储，支持代理与离线浏览，Cookie 与设置独立保存。
- **多平台体验一致**：覆盖 macOS、Linux、Windows 与 XUOS，自动适配快捷键（macOS 使用 `Cmd`，其他平台使用 `Ctrl`），中日英排版清晰。

完整的内部模块结构、安全边界与子系统设计请参阅 [ARCHITECTURE.zh-CN.md](ARCHITECTURE.zh-CN.md)。

## 多平台与多端运行矩阵

| 目标平台 / 形态 | 窗口 / 显示 | 音频 | 配置 / 缓存路径 | 修饰键 | 验证状态 |
|---|---|---|---|---|---|
| `macos-arm64` / `macos-x64` | `#window`（纯 Xu AppKit/Metal） | `#audio/stream` | `~/Library/Application Support/Horizon`、`~/Library/Caches/Horizon` | `Cmd` | 已编译、单元测试、原生 GUI/无头冒烟测试 + `.app` 打包 |
| `linux-x64` | `#window`（纯 Xu X11）/ 无头模式 | `#audio/stream` | `$XDG_DATA_HOME/horizon` / `~/.local/share/horizon` | `Ctrl` | 6 目标交叉校验、`horizon.desktop` 打包、CI 验证 |
| `windows-x64` | `#window`（纯 Xu Win32）/ 无头模式 | `#audio/stream` | `%LOCALAPPDATA%\Horizon`、`%USERPROFILE%\Downloads` | `Ctrl` | 6 目标交叉校验、`Horizon-*-windows-*-setup.exe`（`xu setup` / `XUPACK02`）+ `.zip` 打包、CI 验证 |
| `xuos-x64` / `xuos-arm64` | Ring-3 `XuosRingHeader` + 帧缓冲 VMO | `SYS_SOUND_PLAY` ABI | `/tmp` + VFS `/etc/*.ttf` | `Ctrl` | 已编译为 `.xex`，零外部 `../xuos` 依赖 |
| Headless / 移动端 / 平板 / 嵌入式 | 软件光栅化器 + PNG 导出（`--viewport-only`） | 可选（`--no-audio`） | 默认或 `--profile-dir <dir>` | 统一鼠标/触摸/按键 | 完整自动化测试 + 可运行 `examples/*.xu` |

## 目录结构概览

完整的架构分层与控制协议详见 [ARCHITECTURE.zh-CN.md](ARCHITECTURE.zh-CN.md) 与 [RPC_PROTOCOL.zh-CN.md](RPC_PROTOCOL.zh-CN.md)：

- `browser/` 与 `engine/` — 桌面浏览器界面、内置 `horizon://` 页面、开发者工具、嵌入式 WebView 接口、扩展支持与自动化服务。
- `dom/`、`style/`、`gfx/`、`img/`、`media/` — 网页解析、排版布局、样式动画、图形文字绘制、图片与音视频支持。
- `js/`、`wasm/`、`net/` — 网页脚本与 WebAssembly 执行、安全网络请求、缓存代理与按站点隔离的本地存储。
- `core/`、`i18n/`、`platform/` — 公共工具、中/英/日界面词典、系统目录与窗口/显示适配。
- `tests/`、`examples/`、`scripts/` — 自动化测试、嵌入与自动化示例（含 Python / Node.js 客户端）及打包脚本。

## 前置条件

- **Xu 工具链**（`../xu/bin/xu` 或 `PATH` 中的 `xu`，版本锁定在 `xu.xun`；零外部 SDL3 依赖）。

## 快速开始与 CLI 选项

```bash
# 编译原生二进制并查看平台能力
make build
./build/horizon --version
./build/horizon --caps
./build/horizon --smoke

# 启动图形界面（桌面端）或内置 WebRTC 演示页
./build/horizon
./build/horizon horizon://webrtc

# 无头 / 多端 WebView、自动化 CLI 与 Stdio RPC SDK
./build/horizon --headless --viewport-only --mobile --dump-diag-json "data:text/html,<h1>Mobile</h1>"
./build/horizon --headless --viewport-only --block-url "*://tracker.test/*" --dump-diag-json "https://tracker.test/ad"
./build/horizon --headless --viewport-only --wait-selector "#ready" --eval-js "document.title" --dump-dom "data:text/html,<h1 id=ready>OK</h1>"
./build/horizon --headless --viewport-only --dump-har "data:text/html,<h1>Trace</h1>"
./build/horizon --headless --viewport-only --load-extension examples/sample_extension --dump-diag-json "app://ext-demo/index.html"
./build/horizon --serve-stdio   # 多上下文/多页面 NDJSON stdio RPC 服务（见 RPC_PROTOCOL.zh-CN.md）
./build/horizon --headless --viewport-only --tablet --user-agent "CustomApp/1.0" --screenshot build/tablet.png "https://xulang.org/"
./build/horizon --headless --profile-dir /tmp/my-profile horizon://settings
./build/horizon self-update --check          # SHA-256 校验更新（支持可选 Ed25519 签名）
./build/horizon self-update --rollback       # 从 .prev 备份回滚上一版本

# 示例、测试、静态交叉检查、独立性校验与打包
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
make package-macos-app   # 仅在 macOS 上运行
```

## 嵌入 `horizon/engine`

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


## 参考文献与致谢

本仓库涉及的学术论文、技术规范与开放标准完整致谢清单见 [REFERENCES.md](REFERENCES.md)（每次正式发布前强制核对并更新）。

## 许可证

MIT License — 详见 [LICENSE](LICENSE)。
