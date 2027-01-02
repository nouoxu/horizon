# Horizon 架构设计

Horizon 采用独立、严格无环的纯 Xu 代码库架构（`github.com/nouoxu/horizon`），同时面向完整的桌面/操作系统浏览器外壳以及无外壳嵌入式无头/移动端 WebView 场景设计。

## 1. 分层结构与无环包依赖图（DAG）

所有包严格向下游单向依赖，零循环依赖，也不假设存在外部同级检出目录：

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

- **外壳与引擎分离**：`engine/`（`WebView`、`EngineConfig`、`EngineFonts`、`render_to_raster`、`save_screenshot_png`）对浏览器外壳保持零依赖（仅 `browser/` 导入 `engine/` 或更底层模块，绝不反向依赖）。
- **独立性边界**：`platform/xuos_abi.xu` 与 `platform/xuos.xu` 直接在仓库内部内嵌 Ring-3 XuRing 及 VFS/网络/音频系统调用 ABI。`scripts/check_version.py` 强制校验不存在任何 `../xuos` 引用。

## 2. 多平台抽象层（`platform/`）

- **能力探测（`platform/caps.xu`）**：`platform_caps()` 暴露操作系统标识（`PLAT_MACOS`、`PLAT_LINUX`、`PLAT_WINDOWS`、`PLAT_XUOS`）、窗口控制按钮方位、HiDPI 支持、Wasm AArch64 基线 JIT 可用性、键盘修饰键标签（`platform_mod_label()` -> `Cmd` 或 `Ctrl`）、栈预热（`platform_warm_desktop_stack()`），以及资源发现（`platform_find_asset()`，依次查找 `HORIZON_ASSETS`、可执行文件相对路径 `assets/`、`platform_system_script_fonts()` 多语系字体与 `platform_system_fallback_fonts()` 符号/全局回退 TTF）。
- **原生路径（`platform/paths.xu`）**：`platform_resolve_data_dir`、`platform_resolve_cache_dir` 与 `platform_resolve_downloads_dir` 将持久化状态（书签、历史、偏好设置、会话、下载、`horizon_ls.txt`、`cookies.tsv`）映射至原生系统目录（macOS 上为 `~/Library/...`，Linux 上为 XDG 目录，Windows 上为 `%LOCALAPPDATA%` / `%APPDATA%` / `%USERPROFILE%\Downloads`，XUOS 上为 `/tmp`），并支持通过 `--profile-dir` / `HORIZON_PROFILE_DIR` 在运行时覆盖。所有浏览器和引擎的持久化写入均使用 `atomic_write_file`。
- **桌面与系统后端**：
  - `platform/desktop.xu` 与 `platform/gpu_desktop.xu`：`#window` + `#audio/stream` 纯 Xu 桌面原生集成（macOS AppKit/Metal、Linux X11/Vulkan、Windows Win32/D3D12），内置 Metal 交换链呈现器与软件回退，零外部 SDL3 依赖。
  - `platform/hosted_stubs.xu`、`platform/wasm_jit_stub_non_macos.xu`、`platform/wasm_jit_stub_macos_x64.xu` 与 `platform/framebuffer.xu`：合并后的宿主平台桩、Wasm JIT 桩与共享帧缓冲/字形转换工具。
  - `platform/cancel.xu`：防崩溃 `atomic_write_file`（在宿主系统上先写 `.tmp` 再原子重命名）与取消信号轮询。

## 3. 网络、安全与弹性机制（`net/`、`core/`、`js/`、`wasm/`）

- **安全红线**：
  - 严格同源/Cookie 隔离（Domain 反公共后缀匹配、Path 前缀匹配、`Secure` 与 `HttpOnly` 强制约束、`net/csp.xu` CSP/CORS 源校验）。
  - HTTP 请求头 CRLF 净化（`br_sanitize_hdr_part`）、重定向链 SSRF 防护、受限 `file://` 路径穿越检查，以及诊断日志中的 URL 用户信息脱敏。
  - 执行前先经由加固的 Wasm 1.0 结构/类型校验器（`wasm/validate.xu`，与 `wasm/{types,decode,wasi,compile,exec,playground,simd}.xu` 协同）验证，提供完整 Wasm JS API（`Memory`/`Table`/`Global`/流式编译/可重入宿主调用），并具备隔离的 HJS 内部槽（`js_is_internal_non_sym_key`）与 `JsEnv.is_isolated` Worker/PaintWorklet 作用域隔离。
  - 现代 Web 平台 API（`js/web_dnd_a11y.xu`、`js/web_cssom.xu`、`js/web_storage_fs.xu`、`js/web_dom_ext.xu`、`js/web_media_ext.xu`、`js/web_geometry_intl.xu`、`js/web_platform_ext.xu`、`js/webcrypto.xu`）：拖放、`ClipboardItem`、WAI-ARIA 1.2 无障碍树、WAAPI、`Intl.Segmenter`、`CookieStore`、OPFS（`navigator.storage.getDirectory` 与 Worker `createSyncAccessHandle`）、Web Locks（`navigator.locks`）、Navigation API（`window.navigation`）、`URL.parse`/`canParse`、CSS Typed OM、CSS Custom Highlights、CSS Houdini Paint Worklet（`paint()`）、`MediaRecorder`、WebCodecs（`VideoFrame`/`AudioData`/`ImageDecoder`/`VideoColorSpace`）、`MediaCapabilities`、Permissions、Wake Lock、Screen Orientation、HTML Sanitizer（`Sanitizer`、`el.setHTML`、`Document.parseHTML`）、Trusted Types（`window.trustedTypes`）、`ReportingObserver`、非对称 WebCrypto（`Ed25519`、`ECDSA` P-256/P-384/P-521、`ECDH`、`X25519`/`X448` 与 OKP JWK）、WebAuthn Level 3 虚拟通行密钥、响应式 `<img>` `currentSrc`/`decode`、`CloseWatcher`、画中画（PiP）、Web Speech 语音合成、Gamepad 手柄、Notifications、Battery、Geolocation、Prioritized Task Scheduling（`scheduler.postTask`/`yield`、`TaskController`/`TaskSignal`）、`requestIdleCallback`、`VisualViewport`、WebCrypto `PBKDF2`/`HKDF`/`AES-CBC`/`AES-CTR`/`AES-KW`/`wrapKey`/`unwrapKey`/`JWK`、实时 CSSOM 分组与关键帧规则变更、`URL.revokeObjectURL`、Push/Sync/Payment/DeviceOrientation/DeviceMotion、Web Share、Badging、类型化 Web Vitals 与 Performance Timing（`PerformanceNavigationTiming`、`PerformanceResourceTiming`、`FP`/`FCP`/`LCP`/`CLS`/`INP`）、WebCrypto RSA（`RSA-OAEP`、`RSASSA-PKCS1-v1_5`、`RSA-PSS`、RSA JWK）、`ByteLengthQueuingStrategy`/`CountQueuingStrategy`/`ReadableStream.from`、XPath 1.0（`document.evaluate`、`XPathResult`、`XPathEvaluator`）、实时 `FontFace`/`FontFaceSet`、Fullscreen API（`:fullscreen`/`::backdrop`）、实时 `MediaQueryList` 变更事件、CSSOM View（`checkVisibility`、`caretPositionFromPoint`、`scrollend`）、Page Visibility、Media Session、EyeDropper、Keyboard Map、Geometry Interfaces（`DOMPoint`/`DOMRect`/`DOMQuad`/`DOMMatrix`）、ECMA-402 `Intl.Locale`/`Intl.DurationFormat`/`getCanonicalLocales`/`supportedValuesOf`、`SpeechRecognition`、Client Hints（`userAgentData`）、`NetworkInformation`、`VirtualKeyboard`、`WindowControlsOverlay`、Document PiP、`ScrollTimeline`/`ViewTimeline`、`CSSPositionTryRule`、`CSSViewTransitionRule`（`@view-transition`）、`PressureObserver`/`PressureRecord`、`IdleDetector`、`window.getScreenDetails()`（`ScreenDetails`/`ScreenDetailed`）、`EditContext`/`TextUpdateEvent`、`WebSocketStream`、`ChaCha20-Poly1305`/`Ed448`/`SHA-3`/`Argon2id`、File System Access 选择器（`showOpenFilePicker`/`showSaveFilePicker`/`showDirectoryPicker`）、CSS Typed OM 变换与数学值（`CSSTransformValue`、`CSSMath*`）、`WebTransport`、Pointer Lock 2.0、`StaticRange`、Service Worker 扩展（`periodicSync`/`backgroundFetch`/`navigationPreload`/`index`）、后量子 WebCrypto（`ML-KEM-768`/`1024`、`ML-DSA-65`、`KMAC128`/`256`、`SHAKE128`/`256`）、Speculation Rules/Prerendering、`isEqualNode`/`normalize`、`AudioWorklet`/`ConstantSource`/`ChannelSplitter`/`Merger`、`PasswordCredential`/`FederatedCredential`、Presentation API、Contact Picker 与标准平台事件构造函数。
  - 真实 WebCrypto（`js/webcrypto.xu`：`crypto.getRandomValues` + `crypto.subtle` `HMAC`/`AES-GCM`/`SHA-*`）、GBK/UTF-8 字符集嗅探（`core/encoding.xu`、`core/gbk_table.xu`），以及按源持久化存储的 `localStorage` 与 `IndexedDB`（`net/storage.xu`）。
- **代理、重试、Web 字体与缓存**：
  - `net/resilience.xu`：解析 `HTTPS_PROXY`、`HTTP_PROXY`、`ALL_PROXY` 及 `NO_PROXY` 通配符/后缀规则，执行 HTTP 转发请求或 TLS `CONNECT` 隧道，并提供带指数退避（`150ms`..`1200ms`）的有界幂等（`GET`/`HEAD`/`OPTIONS`）重试。
  - `net/cache.xu`：有界 RFC-7234 LRU HTTP 缓存，支持 `Cache-Control`（`no-store`、`no-cache`、`must-revalidate`、`max-age`）、`ETag`（`If-None-Match`）、`Last-Modified`（`If-Modified-Since`）、HTTP `304` 重验证、`PATCH`/HTTP/2 分帧以及隐私会话豁免。
  - `net/woff2.xu` 与 `net/woff.xu`：纯 Xu WOFF/WOFF2→TTF 字体表与 Brotli 解码器，为 `@font-face` 与 SVG Web 字体绑定提供底层支持。
  - `net/url_ua.xu`、`net/cookies.xu`、`net/http_codec.xu`、`net/transport.xu`、`net/prefetch.xu` 与 `net/parallel.xu`：拆分后的网络层保持零 `net/ -> img/` 反向依赖（由 `scripts/check_version.py` 强制校验），统一跨平台协程并发子资源预取，并将带缓存图像/Web 字体加载下沉至 `style/asset_loader.xu`。

## 4. 可扩展性、多端输入与高可用（`engine/`）

- **可扩展性（`engine/ext.xu`、`engine/manifest.xu`、`engine/webview.xu`）**：
  - 网络策略引擎（`add_net_policy`，支持 `ENG_ACT_BLOCK` 与 `ENG_ACT_ADD_HEADER`，在顶层导航、重定向、外部脚本以及 CSS/图像子资源加载时统一求值）。
  - 声明式扩展包（`manifest.xu`、`--load-extension <dir>`、`load_extension_dir`、`set_extension_enabled`、`reload_extension`、`unload_extension`），加载按所属扩展隔离的 `content_scripts`（`js`/`css`/`run_at`）、`net_rules` 与 `routes`（将虚拟 `app://` 资源解析为缓存的样式表/图像，配备严格路径穿越拒绝与原子化 `extensions.tsv` 配置文件持久化）。
  - `add_user_script`（`ENG_RUN_DOC_START` / `ENG_RUN_DOC_END`）与 `add_user_style`，基于通配符 URL 模式进行匹配注入。
  - 按需启用的沙箱化双向宿主桥（`enable_host_bridge`）：向 JS 注入 `window.horizon.postMessage(ch, payload)` 并由 `drain_host_messages()` 读取，同时 `emit_host_event(name, json)` 可向页面监听器派发 `CustomEvent`。默认禁用。
- **多端预设与输入（`engine/config.xu`、`engine/input.xu`）**：
  - `engine_config_default()`、`engine_config_mobile()`（`390x844@2x`，触摸）、`engine_config_tablet()`（`820x1180@2x`，触摸）、`engine_config_headless()`。
  - 统一的 `send_touch`（手势移动/滑动滚动与轻触点击）、`send_mouse`（悬停/聚焦/点击）、`send_wheel`、`send_key`（DOM `keydown` 分发与方向键滚动回退）、`set_dark_mode` 以及 `set_zoom`。
- **高可用（`engine/health.xu`）**：
  - 连续 JS/DOM 预算错误追踪器实现状态迁移 `ENG_HEALTH_OK -> ENG_HEALTH_DEGRADED -> ENG_HEALTH_TRIPPED`，熔断失控脚本直到宿主显式调用 `wv.recover()` 恢复。
  - `wv.diagnostics_json()` 输出单行转义 JSON 遥测数据（`url`、`status_code`、`form_factor`、`touch_enabled`、`dom_nodes`、`health`、`trip_count`、`cache_hits`、`cache_misses`、`last_err`）。
- **会话上下文、存储、查询与 Stdio RPC（`engine/storage.xu`、`engine/context.xu`、`engine/rpc.xu`）**：
  - `EngineContext` 在相互隔离的子 `WebView` 实例之间共享 Cookie 罐、`BrHttpCache`、网络策略规则及用户脚本/样式。
  - `storage.xu` 通过防崩溃原子 TSV 文件（`atomic_write_file`）持久化 Cookie 与 `localStorage`，并提供 MIME 类型映射（`eng_mime_for_path`）。
  - `webview.xu` 提供 `query_selector_*`、`query_selector_all_json`、`wait_for_selector`、`wait_for_js`、`click_selector`、`fill_selector`、`set_form_factor`、`reload`、`register_route_file`、`console_logs_json`、`cookies_json`、`local_storage_json`/`set_local_storage`/`clear_local_storage`、`set_cookie`、`screenshot_png_base64` 与 `export_har_json`。
  - `engine/rpc.xu`（含协议分发模块 `engine/rpc_horizon.xu`、`engine/rpc_cdp.xu`、`engine/rpc_bidi.xu`）提供 `EngineRpcSession`，用于多上下文（`<= 16`）、多页面（`<= 32`）的 NDJSON stdio RPC 自动化控制（`horizon --serve-stdio`，参见 [RPC_PROTOCOL.zh-CN.md](RPC_PROTOCOL.zh-CN.md)），在原生 Horizon、**Chrome DevTools Protocol（CDP）** 与 **W3C WebDriver BiDi** 适配层间共享槽位复用与上下文同步，具备延迟字体加载机制及 Python/Node.js SDK 客户端（`examples/rpc_client.py`、`examples/rpc_client.mjs`）。
  - `engine/surface_texture.xu` 为宿主嵌入提供外部 GPU 表面纹理桥。

## 5. 浏览器外壳 UI 架构与高可用对齐（`browser/`）

- **模块化浏览器 UI**（`browser/` 内零可变全局变量）：
  - `theme.xu`：双模 **Obsidian Dark（曜石黑）** 与 **Warm Titanium Paper Light（宣纸白）** 语义色板（`HorizonTheme`、`br_theme_resolve`、浅色模式 WCAG AA 对比度 `sem_ok`/`sem_warn`、隐私窗口着色以及 `XuIcons` 内置页图标映射——详见 [DESIGN.zh-CN.md](DESIGN.zh-CN.md)）。
  - `chrome_layout.xu`：单一事实来源的几何计算（`ChromeLayout`、`br_compute_chrome_layout`、智能 `bookmarks_bar_mode` 自动折叠、静默底部默认布局、`--width 320` 窄窗口地址栏保底以及基于 `br_capsule_state` 的动态 Quiet Horizon Capsule 状态与宽度）。
  - `components.xu`：共享卡片容器（`ui_draw_surface_card`）、图标按钮（`ui_draw_icon_btn`）、Horizon 品牌线（`ui_draw_horizon_line`）、超长截断浮动链接悬停胶囊（`ui_draw_hover_link_pill`）、UTF-8 安全的标签页标题省略（`br_ellipsize_text`）以及基于墙钟计时且避让 DevTools 的 HUD 轻提示。
  - `command_palette.xu`：`Cmd/Ctrl+K` / `Cmd/Ctrl+Shift+P` 命令面板（`br_palette_items`、`br_palette_scroll_off`、`br_palette_exec`、`ui_draw_command_palette`），空查询优先展示已打开标签页、支持滚动窗口（最多 24 条匹配）、粘贴、空态光标以及右对齐弱化分类副标题，全面覆盖 `en-US`、`zh-CN`、`ja-JP`。
  - `page_shell.xu` 与 `core/theme_css.xu`：单一来源双模 CSS Token 体系（`hz_design_tokens_css` + `hz_lab_page_css`），同时驱动 `browser/` 外壳页（`hz_render_app_shell`、`hz_render_start_shell`、`hz_render_notice_shell`、`hz_render_reader_shell`）与底层 `js/` + `wasm/` 实验页，并保持包依赖 DAG 严格无环。多平台运行时语言切换（`en-US`、`zh-CN`、`ja-JP`）通过 `--locale`、`HORIZON_LOCALE`、`horizon://settings?locale=` 与 `i18n/i18n.xu` 贯通。
- `AqBrowserState` 共享有界 LRU `BrHttpCache`、`EngineNetPolicyRule` 规则（统一覆盖顶层导航、外部脚本与 `<link rel="stylesheet">` CSS 子资源）、`EngineUserScript`（`DOC_START`/`DOC_END`）、`EngineUserStyle`、`EngineRouteRule` 以及 `EngineExtensionInfo` 扩展包（`--block-url`、`--user-script`、`--user-style`、`--load-extension`、`--offline`、`--user-agent`）。
- 持久化 Cookie（`cookies.tsv`）与扩展（`extensions.tsv`）按 `--profile-dir` 通过 `horizon://settings?cookies=save|load`、`horizon://extensions?save=1|load=1` 以及启动/退出钩子进行原子加载与保存。
- 每个 `AqBrowserTab` 跨延迟脚本、定时器与 RAF 帧维护独立的 `EngineHealthState` 熔断器，对异常熔断的标签页执行短路隔离，且不影响同级标签页。
- `horizon://net` 实时呈现 `HTTP Cache`、`Policy Rules`、`Offline Mode` 开关（`?offline=0|1`）及 `Tab Health` 表格，支持一键 `horizon://net?recover=<idx>` 恢复；`horizon://extensions` 展示已加载扩展包（启用/禁用/重载/移除/保存/加载）、虚拟路由、生效策略规则、用户脚本及用户样式，并提供直观控制入口；DevTools 2.0 新增实时视口盒模型高亮叠加层、DOM 树缩进与 `[hidden]` 徽章、以及可点击网络请求详情（`browser/builtin_pages.xu`、`browser/devtools.xu`、`browser/chrome_render.xu`）。
- **v0.22.0 交互、排版与异步架构升级**：
  - `async_tasks.xu`：基于二进制长度前缀 `chan string` 通道（`BrAsyncNavEvent` / `BrAsyncDownloadEvent`）实现非阻塞后台导航与文件下载工作协程，联动工具栏停止/刷新按钮切换及单调递增的 `2px` 进度条（宿主 GUI 默认开启 `d.async_nav_enabled = true`，无头与单测默认保持同步确定性）。
  - 支持 64 个可横向滚动标签页（`BR_MAX_TABS = 64`、`tab_scroll_x` 与滚轮横滑）、256 条书签存储上限、多源智能地址栏（打开标签页、书签及历史标题、历史记录、内置页与搜索回退）、1px 连续滚轮与指数阻尼惯性滚动、地址栏/查找栏/命令面板/DevTools 内联 IME 预编辑，以及 1Hz 后台标签页定时器与媒体心跳。
  - `gfx/canvas2d_text.xu`：支持 OpenType `GPOS`/`kern` 字偶间距、比例字体 ASCII 空格保底（`>= 0.245em`）、`<= 32px` 水平 1/256px 亚像素相位重采样，以及带单色回退的 `COLR`/`CPAL` 彩色字形渲染。
- 浏览器外壳模块按职责拆分为：`browser/{builtin_pages,prefs,tab_manager,navigation,async_tasks,chrome_render,devtools,input_mouse,input_key,viewport_interact}.xu`，与 `theme.xu`、`chrome_layout.xu`、`components.xu`、`command_palette.xu`、`page_shell.xu`、`state.xu` 协作。

## 6. Web 平台与引擎统一（`engine/doc_init.xu`、`style/`、`js/`、`img/`、`media/`）

- **统一文档引导与共享管线（`engine/doc_fetch.xu`、`engine/doc_init.xu`、`engine/doc_scripts.xu`、`engine/config.xu`、`engine/storage.xu`、`engine/manifest.xu`、`engine/webview{,_nav,_input,_query}.xu`、`engine/render_{dl,paint,tiles}.xu`、`xuui/mod.xu`）**：`WebView`、`xuui/mod.xu`（通过 `WebView.{hit_test,inject_css,ime_caret_rect}`）与桌面/OS 浏览器外壳（`browser/navigation.xu`、`browser/viewport_interact.xu`、`browser/tab_manager.xu`、`browser/chrome_render.xu`）共享同一套 HTTP/POST 抓取（`eng_http_fetch_doc`、`eng_parse_data_uri_doc`、`eng_parse_form_submission`、`submit_post`、`eng_drain_pending_form_sub`）、样式表与 `iframe` 同步（`eng_sync_doc_stylesheets`、`eng_sync_doc_iframes`）、两阶段脚本执行（`eng_run_doc_scripts`、`eng_finish_deferred_doc_scripts`）、媒体同步与滴答（`eng_sync_vm_media_ex`、`eng_tick_vm_media`）、布局矩形同步（`eng_sync_layout_rects`）、粘性偏移（`eng_sticky_dy`）、基于编译显示列表的光标命中检测（`eng_hit_test_compiled_display_list` + `br_line_cursor_hit`）、`iframe` 编译显示列表绘制、Cookie 写入（`eng_cookie_set`）、策略/路由克隆（`eng_clone_*`）以及多端形态预设（`engine_config_for_form_factor`）。所有内部新建标签页、会话恢复、下载、延迟 JS 与 POST 提交通路均强制执行 `net_rules`、`routes`、`offline_mode`、`user_scripts` 与 `user_styles`。
- **模块化渲染与 CSS3 子系统（`core/`、`style/`、`gfx/`、`img/`）**：
  - `style/` 拆分为 `layout_{types,cascade,box_tree,ifc,flex_grid,table_bfc,emit,entry_dyn}.xu`、`asset_loader.xu`、`css_{values,decls,decls_visual,decls_layout,merge,media,sheet,supports_resolve}.xu`、`types.xu`（`AqCssRule` 拆出 `BrCssAnchor`/`BrCssTimeline`/`BrCss3dTransform` 子结构体）与 `mathml.xu`。
  - `gfx/` 拆分为 `batch2d.xu` 与 `canvas2d_{shapes,text,effects}.xu`。
  - `core/` 拆分为 `{util,color,html_util,bitmap_font,url,bidi,encoding,gbk_table,theme_css}.xu`；`img/` 拆分为 `{blit,codec,svg,cache,vp8}.xu`。
- **模块化 ES2025 运行时（`js/`、`dom/`）**：
  - `js/` 拆分为 `builtins_{core,object,array_str,promise_iter,date,web_helpers}.xu`、`bc.xu`（支持 ES2020 可选链 `?.`、逻辑赋值 `&&=`/`||=`/`??=`、闭包、嵌套 `FunctionDeclaration` 提升、`try..finally`、Catch 参数解构、`arguments`、`new.target` 与标签模板字节码编译）、`vm.xu`/`vm_{init,computed_style,dom_props}.xu`（`JsVm` 拆出 `JsVmIme`/`JsVmImportMap`/`JsVmWebPlatform` 子结构体，并提供无泄漏的完整 `js_vm_release` 重置）、`eval.xu`/`eval_{coro,modules,events}.xu`、`webapi.xu`/`web_{subdoc_forms,editing_range,fetch_buffers,collections,ctors}.xu`、`webgl_{types,glsl_parse,glsl_eval,raster,api}.xu` 与 `webrtc_{types_crypto,ice_dtls,sctp_srtp,media_sdp,api}.xu`，并与 `observers`、`perf`、`media_api`、`wasm_api`、`dom_dispatch`、`webcrypto`、`web_dnd_a11y`、`web_cssom`、`web_storage_fs`、`web_dom_ext`、`web_media_ext`、`web_geometry_intl`、`web_platform_ext`、`async_net`、`streams`、`gc`、`worker`、`canvas`、`parse`、`value`、`stdlib`、`service_worker` 协同。
- **DevTools 5.0、最近关闭标签会话恢复、Find 2.0 与 `DOM_DIRTY_PAINT` 局部脏带快路径（`v0.23.0–v0.26.0`）**：支持可拖拽调整高度的底部面板（`devtools_h`、顶边 `AQ_CUR_NS_RESIZE` 把手与动态 `vis_rows`）、第 5 个 `Styles`（样式）实时内联 CSS 编辑页签与缓存计算样式快照（`br_devtools_refresh_computed`）、交互式元素拾取器（`Cmd/Ctrl+Shift+C` / `拾取` 按钮、`AQ_CUR_CROSSHAIR`、`Esc` 取消）、可折叠 DOM 树（`devtools_collapsed`、折叠箭头、键盘 `↑`/`↓`/`←`/`→`/`Enter` 导航 `br_devtools_dom_on_key` 与二次点击跳转 `Styles`）、Console `$0`/不覆盖宿主的 `$` 与 `$$`/`copy()`/`copyCurl()`/`clear()`、Storage `sessionStorage` 与点击复制、Network `[cURL]` 导出按钮（`br_devtools_format_curl`）、保留 URL/历史/滚动/静音状态的 `BrClosedTab` 关闭栈（联动 `Cmd/Ctrl+Shift+T`、`horizon://history` 与命令面板）、Find 2.0 全词匹配（`[W]` 按钮、`Alt+W`/`Alt+C` 与精确大小写/全词高亮 `hcore.br_index_of_find`）、标签页音频三柱均衡器与一键静音按钮（`br_tab_is_playing_audio`、`Ctrl+M`/`Cmd+Shift+M`）、页内查找滚动条匹配刻度、`horizon://downloads` 实时 `dl_items` 状态跟踪/体积格式化/失败重试，以及覆盖具体 `background-color` / `border-color` / `opacity` / 单值 `border-radius` / 叶子 `color` / 单阴影 `box-shadow` 的零重排 `br_try_patch_paint_only` 局部脏带快路径（`paint_fast_y0`..`paint_fast_y1`，`dom/inline_style.xu`、`browser/navigation.xu`、`run_gui.xu`）。
- **Omnibox 作用域/计算器、标签悬停预览与工具栏扩展快捷浮层（`v0.25.0`）**：地址栏支持 `@tab`/`@bm`/`@hist`/`@ext` 作用域过滤与内联 `= <expr>` 计算器（提交时经 `br_omnibox_commit` 复制到剪贴板）；基于 `tt_tracker` 的双行标签页悬停预览卡片（`browser/chrome_render.xu`）；以及仅在已安装扩展且 `w.w >= 420` 时显示的工具栏扩展快捷浮层（`ext_menu_open`）。
- **OpenType `GSUB` 连字、Unicode 组合符/标签块、色彩字形缓存与 WebExtensions MV3（`v0.23.0–v0.25.0`）**：`gfx/canvas2d_text.xu` 与 `style/layout_types.xu` 支持 `GSUB` LookupType 4 标准连字（`fi`/`fl`/`ff`/`ffi`/`ffl`）、变体选择符/双向隔离符/Tag 块（`U+E0000..U+E007F`）零宽过滤、排版宽度与渲染一致的零步进组合重音符号，以及桌面端 64 槽 RGBA8 色彩字形缓存（XUOS 零静态内存占用）；`engine/manifest.xu` 与 `engine/ext.xu` 支持 MV3 `declarative_net_request`、`web_accessible_resources`、`_locales` `__MSG_*__`、`<all_urls>`/`||domain^` 匹配、`chrome-extension://` 路由、`action.default_popup`/`default_title`（兼容 MV2 `browser_action`）与相对子资源挂载，以及 `chrome.*`/`browser.*` content-script 垫片；`js/bc.xu` 扩展堆环境闭包捕获（含箭头词法 `this`）、剩余/默认参数、展开/解构、同步 `for..of`/`for..in`（含 `IteratorClose`）、`try..finally`、`arguments`、`new.target` 与标签模板字节码编译。
- **模块化浏览器外壳与测试套件（`browser/`、`tests/`）**：
  - `AqBrowserTab` 以 `EngDisplayList`（`br_build_tab_display_list`）与 `[]AqTabIframe` 取代遗留裁剪/高层 CSR 数组及 13 个并行 `iframe_*` 切片；`chrome_render.xu`、`input_mouse.xu` 与 `input_key.xu` 按职责拆分渲染与输入处理方法。
  - `tests/browser_test.xu` 精简为 `@main` 入口，按原顺序调用拆分到 `tests/suites/{harness,core_net_dom,style_layout,js_runtime,js_webapis,wasm_media,engine_browser}.xu` 的 128 个测试套件。

## 7. 已完成架构里程碑与后续工作

- **已完成**：统一 HTTP 抓取循环与两阶段延迟脚本执行器（`engine/doc_fetch.xu`、`engine/doc_scripts.xu`）；将 `pending_form_sub` / `submit_post` 接入 `WebView`；断开 `net/ -> img/` 反向依赖（由 `scripts/check_version.py` 强制校验）；将 `net/net.xu` 拆分为 7 个模块、`engine/webview.xu` 拆为 4 个文件、`engine/render.xu` 拆为 3 个文件；下线 `AqBrowserTab` 遗留裁剪/高层 CSR 数组并收敛 `AqTabIframe`；拆分 `JsVm`（359 → 275 字段）与 `AqCssRule`（399 → 377 字段）冷子结构体；拆解 `style/`、`js/`、`browser/` 中的超大函数；并将 `tests/browser_test.xu`（21kL）模块化为 `tests/suites/*.xu`。
- **后续工作**：随着 Web API 演进，持续将 `AqCssRule` / `JsVm` 中的剩余字段收敛为领域子结构体，并进一步细分 `js/web_cssom.xu` 与 `js/web_platform_ext.xu`。
