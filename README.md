# game-ship-guard-mcp

<!-- mcp-name: io.github.BulukuDreamStudio/game-ship-guard-mcp -->

给 AI 客户端（Claude Desktop / Cursor）用的本地 MCP 服务。游戏上传平台前先体检一遍，再打成干净 zip。

三个工具：

| 工具 | 干什么 |
| --- | --- |
| `audit_game_build` | 查 `index.html` 在不在、本地断链、总大小对上平台上限、垃圾档 |
| `package_game_zip` | 打成干净 zip，自动排除 `.git` / `node_modules` / `.DS_Store` 等 |
| `get_commercial_quality_checklist` | 返回商业级 HTML5 游戏自检清单（视觉排版 / 音效反馈 / 跨装置操作） |

不做的事：不改你的游戏代码、不压缩图片音频、不上传、不发布、不校验授权码。

## 环境

- Python 3.10 或以上（实测 3.10.12）
- 依赖：`mcp`（用其中的 FastMCP），实测版本 1.30.0
- 运行方式：stdio

## 安装

已经发布在 PyPI：

```bash
pip install game-ship-guard-mcp
```

或者从源码装：

```bash
cd game-ship-guard-mcp
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Windows：

```bat
.venv\Scripts\pip install -r requirements.txt
```

`requirements.txt` 里写的是 `mcp>=1.9,<2`。原因：mcp 2.x 把 FastMCP 改名成 MCPServer，接口变了，这份代码按 1.x 的 FastMCP 写，所以锁 1.x。以后要升级到 2.x 得改 `game_ship_guard_mcp/server.py` 里的 import 和初始化那几行。

## 接到 Claude Desktop

配置文件一般在这两个位置（以官方文档为准）：

- macOS：`~/Library/Application Support/Claude/claude_desktop_config.json`
- Windows：`%APPDATA%\Claude\claude_desktop_config.json`

加一段（路径换成你自己的绝对路径）：

```json
{
  "mcpServers": {
    "game-ship-guard": {
      "command": "/绝对路径/game-ship-guard-mcp/.venv/bin/python",
      "args": ["/绝对路径/game-ship-guard-mcp/run_server.py"]
    }
  }
}
```

Windows 的 `command` 用 `C:\\绝对路径\\game-ship-guard-mcp\\.venv\\Scripts\\python.exe`。

改完要把 Claude Desktop 完全退出再打开（只关窗口不算重启）。启动后对话里能看到三个工具，就接上了。

## 接到 Cursor

全局配置在 `~/.cursor/mcp.json`，也可以在项目里放 `.cursor/mcp.json`，结构一样：

```json
{
  "mcpServers": {
    "game-ship-guard": {
      "command": "/绝对路径/game-ship-guard-mcp/.venv/bin/python",
      "args": ["/绝对路径/game-ship-guard-mcp/run_server.py"]
    }
  }
}
```

保存后在 Cursor 的 MCP 面板里看到 `game-ship-guard` 为绿色即可。

另一种启动方式：`python -m game_ship_guard_mcp`（要在项目根目录跑，或者装成包）。两种入口都实测过。

## 工具一：audit_game_build

```
audit_game_build(project_dir, target_platform="default", license_key="")
```

| 参数 | 说明 |
| --- | --- |
| `project_dir` | 游戏项目根目录。绝对路径、相对路径都行 |
| `target_platform` | `default` / `itch.io` / `crazygames` / `poki`，默认 `default` |
| `license_key` | 预留，v1 不校验，留空就行 |

平台上限（写死在 `core.py` 的 `PLATFORM_LIMITS_MB`）：

| target_platform | 上限 |
| --- | --- |
| default | 20MB |
| itch.io | 500MB |
| crazygames | 250MB |
| poki | 20MB |

检查四项：

1. 根目录有没有 `index.html`（没有就进 `issues`）
2. 解析 `index.html` 里所有 `src` / `href`，跳过 `http://` `https://` `data:` `#` `//` `mailto:` `tel:` `javascript:`，把本地路径逐个查文件是否存在，缺的报断链，带行号
3. 算总大小（已排除垃圾档），和平台上限比，超了报超了多少 MB
4. 侦测 `.git` `node_modules` `.DS_Store` `__pycache__` `.vscode` `.env`，进 `warnings`

返回字段：

```json
{
  "ok": false,
  "platform": "default",
  "total_size_mb": 21.97,
  "max_limit_mb": 20,
  "platform_notes": "…这一档的说明…",
  "issues": ["必须修的问题，一条一行"],
  "warnings": ["建议处理，不拦你"]
}
```

`ok` 的含义：`issues` 为空才是 `true`。断链、缺 `index.html`、超上限都会让 `ok` 变 `false`。垃圾档只进 `warnings`，不拦发布（打包时反正会被排除）。

`project_dir` 不存在、`target_platform` 写错，会直接返回工具错误，不是 `ok: false`。

## 工具二：package_game_zip

```
package_game_zip(project_dir, output_zip_path, license_key="")
```

- 自动排除：`.git/` `node_modules/` `__pycache__/` `.vscode/` `.DS_Store` `.env`
- `output_zip_path` 的父目录不存在会自动建
- 项目根目录没有 `index.html` 会报错（打出来的包平台用不了）
- `output_zip_path` 不允许放在 `project_dir` 里面（防止把旧包打进新包）

返回：

```json
{
  "ok": true,
  "output_zip": "/绝对路径/star-harbor.zip",
  "files_packed": 7,
  "zip_size_kb": 156.1
}
```

注意：zip 里文件是原样存的，只做 deflate 压缩，不做图片/音频优化。体积超了要自己先压资源，工具不会帮你转 WebP。

## 工具三：get_commercial_quality_checklist

```
get_commercial_quality_checklist(license_key="")
```

返回一段 Markdown 清单，三面各 10 条，最后加 3 条交付前确认。直接贴进对话让 AI 逐条对照你手上的游戏，或者自己勾。

## 真实跑出来的输出

下面是实跑记录，不是编的示例。完整原文在 `samples/stdio-test-output.txt`。

```text
已连接：game-ship-guard-mcp 1.30.0
工具列表：
  - audit_game_build: 体检一个本地 HTML5 游戏目录：index.html、本地断链、体积上限、垃圾档。
  - package_game_zip: 把游戏目录打成干净 zip：自动排除 .git / node_modules / .DS_Store 等垃圾档。
  - get_commercial_quality_checklist: 返回商业级 HTML5 游戏自检清单（视觉排版 / 音效反馈 / 跨装置操作）。

===== 1) audit_game_build(默认平台 default，20MB) =====
{
  "ok": false,
  "platform": "default",
  "total_size_mb": 21.97,
  "max_limit_mb": 20,
  "platform_notes": "通用档：本工具按 20MB 上限检查。没指定平台、或者要自托管时用这一档。 平台规则随时会调整，最终以上传平台的官方文档为准。",
  "issues": [
    "断链：assets/missing-boss.png（index.html 第 21 行引用了它，文件不存在）",
    "总大小 21.97MB 超过 default 上限 20MB，超出 1.97MB。先压图片（转 WebP、降分辨率）、音频（降码率、换 ogg/m4a）、删没用的素材。"
  ],
  "warnings": [
    "发现 .git/（2 个文件，0.0MB）：不是游戏内容，package_game_zip 会自动排除，别手动压缩上传。",
    "发现 .vscode/（1 个文件，0.0MB）：不是游戏内容，package_game_zip 会自动排除，别手动压缩上传。",
    "发现 __pycache__/（1 个文件，0.0MB）：不是游戏内容，package_game_zip 会自动排除，别手动压缩上传。",
    "发现 node_modules/（3 个文件，0.0MB）：不是游戏内容，package_game_zip 会自动排除，别手动压缩上传。",
    "发现 .DS_Store（1 个文件，0.0MB）：不是游戏内容，package_game_zip 会自动排除，别手动压缩上传。",
    "发现 .env（28 字节）：可能写着密钥。打包时会自动排除，同时确认 index.html / js 里没有硬编码的 key。"
  ]
}

===== 2) audit_game_build(target_platform=crazygames，250MB) =====
{
  "ok": false,
  "platform": "crazygames",
  "total_size_mb": 21.97,
  "max_limit_mb": 250,
  "platform_notes": "本工具按 250MB 上限检查。体积合规只是第一关，审核还会看加载速度和首屏体验。 平台规则随时会调整，最终以上传平台的官方文档为准。",
  "issues": [
    "断链：assets/missing-boss.png（index.html 第 21 行引用了它，文件不存在）"
  ],
  "warnings": [
    "发现 .git/（2 个文件，0.0MB）：不是游戏内容，package_game_zip 会自动排除，别手动压缩上传。",
    "发现 .vscode/（1 个文件，0.0MB）：不是游戏内容，package_game_zip 会自动排除，别手动压缩上传。",
    "发现 __pycache__/（1 个文件，0.0MB）：不是游戏内容，package_game_zip 会自动排除，别手动压缩上传。",
    "发现 node_modules/（3 个文件，0.0MB）：不是游戏内容，package_game_zip 会自动排除，别手动压缩上传。",
    "发现 .DS_Store（1 个文件，0.0MB）：不是游戏内容，package_game_zip 会自动排除，别手动压缩上传。",
    "发现 .env（28 字节）：可能写着密钥。打包时会自动排除，同时确认 index.html / js 里没有硬编码的 key。"
  ]
}

===== 3) package_game_zip -> test/out/star-harbor.zip =====
{
  "ok": true,
  "output_zip": "/Users/jimmy/game-ship-guard-mcp/test/out/star-harbor.zip",
  "files_packed": 7,
  "zip_size_kb": 156.1
}

===== 4) 解压核对 zip 内容 =====
zip 内条目 7 个：
  index.html
  assets/background.png
  assets/bgm.wav
  assets/icon.png
  assets/sprites.png
  css/style.css
  js/game.js
垃圾档残留：无
index.html 在根目录：True
解压后总大小：21.97MB

===== 5) audit_game_build(解压出来的那份，验证包是干净的) =====
{
  "ok": false,
  "platform": "default",
  "total_size_mb": 21.97,
  "max_limit_mb": 20,
  "platform_notes": "通用档：本工具按 20MB 上限检查。没指定平台、或者要自托管时用这一档。 平台规则随时会调整，最终以上传平台的官方文档为准。",
  "issues": [
    "断链：assets/missing-boss.png（index.html 第 21 行引用了它，文件不存在）",
    "总大小 21.97MB 超过 default 上限 20MB，超出 1.97MB。先压图片（转 WebP、降分辨率）、音频（降码率、换 ogg/m4a）、删没用的素材。"
  ],
  "warnings": []
}

===== 6) audit_game_build(干净对照包，应该 ok = true) =====
{
  "ok": true,
  "platform": "default",
  "total_size_mb": 0.69,
  "max_limit_mb": 20,
  "platform_notes": "通用档：本工具按 20MB 上限检查。没指定平台、或者要自托管时用这一档。 平台规则随时会调整，最终以上传平台的官方文档为准。",
  "issues": [],
  "warnings": [
    "index.html 里 4 个本地引用全部能找到对应文件。"
  ]
}

===== 7) audit_game_build(目录里没有 index.html) =====
{
  "ok": false,
  "platform": "default",
  "total_size_mb": 0.0,
  "max_limit_mb": 20,
  "platform_notes": "通用档：本工具按 20MB 上限检查。没指定平台、或者要自托管时用这一档。 平台规则随时会调整，最终以上传平台的官方文档为准。",
  "issues": [
    "根目录没有 index.html：上传平台要求入口文件必须在项目根目录。"
  ],
  "warnings": []
}

===== 8) 错误路径：project_dir 不存在 =====
[工具返回错误]
Error executing tool audit_game_build: project_dir 不存在或不是目录：/tmp/not-a-game

===== 9) 错误路径：target_platform 写错 =====
[工具返回错误]
Error executing tool audit_game_build: 不认识的 target_platform: 'steam'。可用值：default, itch.io, crazygames, poki

===== 10) get_commercial_quality_checklist() =====
# 商业级 HTML5 游戏自检清单

三项都要过才算能发。每一条都能当场验证，不能靠“感觉差不多”。

## 一、视觉排版

- [ ] 1. 首屏 3 秒内看得懂这是什么游戏、要按哪里开始。
- [ ] 2. 美术是真正的素材（图、精灵图、矢量），不是 emoji 或纯 CSS 色块凑数。
- [ ] 3. 手机竖屏不留黑边、不 letterbox；关键按钮不被刘海和圆角切掉。
- [ ] 4. UI 字号在 6 寸屏上不用眯眼，重要数字（分数、血量、金币）一眼能读。
- [ ] 5. 同一屏里不超过 3 种主色，按钮、提示、危险状态颜色不互相打架。
- [ ] 6. 动画有过渡（缓动、缩放、粒子），不是整张贴图硬摇晃或翻牌。
- [ ] 7. 加载时有进度或动画，不是白屏干等。
- [ ] 8. 像素/矢量风格全游戏统一，不混用两套画风。
- [ ] 9. 文字排版对齐、留白一致；没有文字压到边缘、没有截断。
- [ ] 10. 截图放商店页也拿得出手：至少一张能当封面的画面。

## 二、音效反馈

- [ ] 1. 有 BGM，并且能循环不断层。
- [ ] 2. 关键动作都有音效：点击、发射、命中、得分、失败、通关。
- [ ] 3. 音效和画面对得上（同帧或差 1 帧内），不能延迟半秒才响。
- [ ] 4. 移动端第一次点击后再解锁音频（iOS/Safari 不允许自动播放）。
- [ ] 5. 有静音/音量开关，并且设置能记住（localStorage）。
- [ ] 6. 音频文件体积可控（优先 ogg/m4a，不要整段 24MB 的 wav）。
- [ ] 7. 有正反馈强化：连击、升级、金币入袋的声音有层次，不只是同一个音。
- [ ] 8. 失败音效不刺耳，重开有鼓励感，不劝退。
- [ ] 9. 切到后台再回来，音频不叠加、不继续偷偷播。
- [ ] 10. 整体音量平衡：BGM 不盖过音效，音效不炸耳。

## 三、跨装置操作

- [ ] 1. 触控和鼠标键盘都能玩，操作说明在游戏内看得到。
- [ ] 2. 手指点击热区够大（至少 44×44 px），不会点空。
- [ ] 3. 横屏/竖屏切换（或锁定）时有提示，界面不崩。
- [ ] 4. 适配安全区（iPhone 刘海、底部横条），按钮不贴着系统手势区。
- [ ] 5. iPhone Safari 与 Android Chrome 都真机跑过，不只是桌面浏览器。
- [ ] 6. 低端机帧率能接受（30fps 以上），没有明显卡顿和内存暴涨。
- [ ] 7. 切后台、接电话、锁屏回来，游戏能继续或能安全重开。
- [ ] 8. 存档/进度能刷新后保留，不会一刷新就清零。
- [ ] 9. 全屏体验：地址栏和工具栏尽量收起，可以加到主屏幕。
- [ ] 10. 加载失败、资源 404 时有兜底提示，不是黑屏。

## 交付前最后确认

- [ ] audit_game_build 返回 ok = true（无断链、体积在上限内）。
- [ ] package_game_zip 打出来的 zip 解压后 index.html 在根目录。
- [ ] 真机（至少一台 iPhone、一台 Android）从头玩到一次通关或失败。
```

## 自己复跑一遍

```bash
# 1. 造两个测试包：一个有问题（断链 + 23MB 音频 + 垃圾档），一个干净
python3 test/make_test_package.py

# 2. 起服务、真的调 10 次、再解压核对 zip
.venv/bin/python test/stdio_client_test.py
```

`make_test_package.py` 会生成：

- `test/sample-game/`：真的能玩的游戏（canvas + 指针拖动 + 自动开火），故意埋了断链 `assets/missing-boss.png`、23MB 的 `bgm.wav`、`node_modules`/`.git`/`.vscode`/`__pycache__`/`.DS_Store`/`.env`
- `test/sample-game-clean/`：同款游戏，没断链、没垃圾档、0.7MB，用来验证 `ok: true` 这条路

`stdio_client_test.py` 用官方 MCP SDK 的 stdio 客户端连服务，调完 10 次会打印全部结果，并把 zip 解压到 `test/out/unzipped/` 核对内容。

## 实测到什么程度

测过的：

- Python 3.10.12 + mcp 1.30.0，真起 stdio 服务，SDK 客户端连上，10 次调用全部有返回
- 断链抓到了（`assets/missing-boss.png`，带行号）
- 超重抓到了（21.97MB > 20MB，超出 1.97MB）；同一个包切到 crazygames（250MB）就不报超重，只报断链
- 六种垃圾档全部侦测到，`.env` 单独提示可能含密钥
- 没有 `index.html` 的目录、不存在的目录、写错的平台名，三种错误路径都试了
- 干净包返回 `ok: true`
- 打包：7 个文件、156.1KB zip；解压核对：无垃圾档残留、`index.html` 在根目录、解压后 21.97MB；对解压出来的那份再跑一次 audit，结论和原目录一致
- 两种启动入口（`run_server.py` 和 `python -m game_ship_guard_mcp`）、绝对路径和相对路径都跑通了
- 测试包本身在 Chrome headless 里真跑起来了，截图在 `samples/playtest-gameplay.png`
- 5002 个文件的项目：audit 0.05 秒，打包 0.22 秒，5002 个文件全部进包
- 从交付的 zip 重新解压、建全新 venv、照 README 装依赖、再跑一遍上面全部测试，结果一致

没测的（别当成已经验过）：

- **没在真的 Claude Desktop / Cursor 里挂载过。** 这台机器没有桌面环境，只有 MCP SDK 的 stdio 客户端。协议层通了，但客户端 UI 上显示成什么样没看过。上面的配置写法是标准写法，实际以客户端官方文档为准
- Windows 完全没测（路径分隔符、venv 目录结构都按标准来，但没实跑）
- 超大包没测：5002 个文件的目录测过（audit 0.05 秒、打包 0.22 秒），但几 GB 的包没压过
- `index.html` 是用正则抓 `src`/`href`，不是完整 HTML 解析器。`srcset`、CSS 里的 `url()`、JS 里动态拼的资源路径，都查不到
- 只查 `index.html` 一层，子页面 HTML 里的引用不查
- 不查重复文件、不查未使用素材、不做 Lighthouse 那类评分
- 平台上限是写死的数字，平台改规则要改代码。真实上限以平台官网为准
- `license_key` 不校验：传空、传错、传随便一串都放行。这是 v1 的设计（代码里 `server.py` 留了一行注释说明以后要接授权服务器），不是漏洞修复项。真要收费，本地 Python 工具靠这个拦不住，得靠线上服务

## 目录结构

```
game-ship-guard-mcp/
├── game_ship_guard_mcp/
│   ├── __init__.py
│   ├── __main__.py        # python -m 入口
│   ├── core.py            # 审计/打包/清单的实际逻辑，不依赖 MCP
│   └── server.py          # MCP 工具定义，很薄的一层
├── run_server.py          # python run_server.py 启动
├── requirements.txt
├── README.md
├── samples/
│   ├── stdio-test-output.txt   # 实跑记录
│   └── playtest-gameplay.png   # 测试包在 Chrome 里的截图
└── test/
    ├── make_test_package.py    # 生成测试包（有问题的 + 干净的）
    ├── stdio_client_test.py    # 用 MCP SDK 真跑 10 次调用
    └── no-index/               # 故意缺 index.html 的目录
```

`core.py` 可以单独 import，不接 MCP 也能用：

```python
from game_ship_guard_mcp.core import audit_build, package_zip
print(audit_build("/path/to/game", "poki"))
```
