"""核心逻辑：审计、打包、自检清单。

这一层不依赖 MCP，可以单独 import 或写脚本调用；server.py 只是把这三个函数
包成 MCP 工具。
"""

from __future__ import annotations

import os
import re
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 平台上限（单位 MB）。这是本工具里写死的配置，平台规则会变，以平台官网为准。
# ---------------------------------------------------------------------------
PLATFORM_LIMITS_MB: dict[str, int] = {
    "default": 20,
    "itch.io": 500,
    "crazygames": 250,
    "poki": 20,
}

PLATFORM_NOTES: dict[str, str] = {
    "default": "通用档：本工具按 20MB 上限检查。没指定平台、或者要自托管时用这一档。",
    "itch.io": "本工具按 500MB 上限检查。itch.io 允许较大的包，但包越大玩家首次加载越久，建议自己再压到 50MB 以内。",
    "crazygames": "本工具按 250MB 上限检查。体积合规只是第一关，审核还会看加载速度和首屏体验。",
    "poki": "本工具按 20MB 上限检查。Poki 对包体和加载速度要求严，20MB 是硬线，超了先压资源。",
}

PLATFORM_NOTE_SUFFIX = "平台规则随时会调整，最终以上传平台的官方文档为准。"

# 打包时一律排除的垃圾档 / 目录
JUNK_DIRS = {".git", "node_modules", "__pycache__", ".vscode"}
JUNK_FILES = {".DS_Store", ".env"}

ATTR_RE = re.compile(r"""(?P<attr>\bsrc|\bhref)\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)
SKIP_PREFIXES = (
    "http://",
    "https://",
    "data:",
    "#",
    "//",
    "mailto:",
    "tel:",
    "javascript:",
    "blob:",
    "about:",
)


def _norm_platform(target_platform: str) -> str:
    key = (target_platform or "default").strip().lower()
    aliases = {
        "itch": "itch.io",
        "itchio": "itch.io",
        "crazy": "crazygames",
        "crazygames.com": "crazygames",
        "poki.com": "poki",
    }
    key = aliases.get(key, key)
    if key not in PLATFORM_LIMITS_MB:
        raise ValueError(
            f"不认识的 target_platform: {target_platform!r}。"
            f"可用值：{', '.join(PLATFORM_LIMITS_MB)}"
        )
    return key


def _walk_files(root: Path):
    """遍历 root 下的文件，跳过垃圾目录。产出 (Path, 相对路径字符串)。"""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in JUNK_DIRS)
        for name in sorted(filenames):
            full = Path(dirpath) / name
            if full.is_symlink() and not full.exists():
                continue
            try:
                rel = full.relative_to(root).as_posix()
            except ValueError:
                continue
            yield full, rel


def _junk_inventory(root: Path) -> list[tuple[str, int, int]]:
    """找出项目里存在的垃圾档，返回 [(名字, 文件数, 字节数)]。"""
    found: list[tuple[str, int, int]] = []
    for name in sorted(JUNK_DIRS):
        d = root / name
        if d.is_dir():
            count = 0
            size = 0
            for dirpath, _dirnames, filenames in os.walk(d):
                for f in filenames:
                    count += 1
                    try:
                        size += (Path(dirpath) / f).stat().st_size
                    except OSError:
                        pass
            found.append((name + "/", count, size))
    for name in sorted(JUNK_FILES):
        f = root / name
        if f.is_file():
            try:
                size = f.stat().st_size
            except OSError:
                size = 0
            found.append((name, 1, size))
    return found


def _iter_local_refs(html: str):
    """从 index.html 里找出所有本地 src/href，产出 (原始值, 行号)。"""
    for lineno, line in enumerate(html.splitlines(), start=1):
        for m in ATTR_RE.finditer(line):
            raw = m.group(2) if m.group(2) is not None else m.group(3)
            if raw is None:
                continue
            yield raw.strip(), lineno


def _resolve_local_ref(root: Path, raw: str) -> str | None:
    """把本地引用转成相对项目根的路径；外部链接返回 None。"""
    low = raw.lower()
    if not low or low.startswith(SKIP_PREFIXES):
        return None
    if "{{" in raw or "${" in raw or "<%" in raw:  # 模板占位符，不是真路径
        return None
    path_part = raw.split("#", 1)[0].split("?", 1)[0]
    path_part = urllib.parse.unquote(path_part)
    if not path_part:
        return None
    return path_part.lstrip("/") or None


def audit_build(project_dir: str, target_platform: str = "default") -> dict[str, Any]:
    platform = _norm_platform(target_platform)
    limit_mb = PLATFORM_LIMITS_MB[platform]
    root = Path(project_dir).expanduser()

    if not root.exists() or not root.is_dir():
        raise ValueError(f"project_dir 不存在或不是目录：{project_dir}")
    root = root.resolve()

    issues: list[str] = []
    warnings: list[str] = []

    # 1. index.html
    index = root / "index.html"
    if not index.is_file():
        issues.append("根目录没有 index.html：上传平台要求入口文件必须在项目根目录。")
        html = ""
    else:
        try:
            html = index.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            issues.append(f"index.html 读取失败：{exc}")
            html = ""

    # 2. 本地断链
    if html:
        broken: list[str] = []
        seen: set[str] = set()
        checked = 0
        for raw, lineno in _iter_local_refs(html):
            rel = _resolve_local_ref(root, raw)
            if rel is None:
                continue
            checked += 1
            target = root / rel
            if not target.exists():
                key = f"{rel}@{lineno}"
                if key not in seen:
                    seen.add(key)
                    broken.append(f"断链：{rel}（index.html 第 {lineno} 行引用了它，文件不存在）")
        issues.extend(broken)
        if checked == 0:
            warnings.append("index.html 里没有找到任何本地 src/href 引用，确认素材是不是都内联了。")
        elif not broken:
            warnings.append(f"index.html 里 {checked} 个本地引用全部能找到对应文件。")

    # 3. 体积（排除垃圾档）
    total_bytes = 0
    file_count = 0
    for full, _rel in _walk_files(root):
        try:
            total_bytes += full.stat().st_size
        except OSError:
            continue
        file_count += 1
    total_mb = round(total_bytes / (1024 * 1024), 2)

    if total_mb > limit_mb:
        over = round(total_mb - limit_mb, 2)
        issues.append(
            f"总大小 {total_mb}MB 超过 {platform} 上限 {limit_mb}MB，超出 {over}MB。"
            f"先压图片（转 WebP、降分辨率）、音频（降码率、换 ogg/m4a）、删没用的素材。"
        )

    # 4. 垃圾档侦测
    for name, count, size in _junk_inventory(root):
        size_mb = round(size / (1024 * 1024), 2)
        if name == ".env":
            warnings.append(
                f"发现 .env（{size} 字节）：可能写着密钥。打包时会自动排除，"
                f"同时确认 index.html / js 里没有硬编码的 key。"
            )
        else:
            warnings.append(
                f"发现 {name}（{count} 个文件，{size_mb}MB）：不是游戏内容，"
                f"package_game_zip 会自动排除，别手动压缩上传。"
            )

    return {
        "ok": not issues,
        "platform": platform,
        "total_size_mb": total_mb,
        "max_limit_mb": limit_mb,
        "platform_notes": f"{PLATFORM_NOTES[platform]} {PLATFORM_NOTE_SUFFIX}",
        "issues": issues,
        "warnings": warnings,
    }


def package_zip(project_dir: str, output_zip_path: str) -> dict[str, Any]:
    root = Path(project_dir).expanduser()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"project_dir 不存在或不是目录：{project_dir}")
    root = root.resolve()
    if not (root / "index.html").is_file():
        raise ValueError("项目根目录没有 index.html，打出来的包平台用不了，先补上再打包。")

    out = Path(output_zip_path).expanduser()
    if not out.is_absolute():
        out = Path.cwd() / out
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.resolve().is_relative_to(root):
        raise ValueError(f"output_zip_path 不能放在 project_dir 里面：{out}")

    files_packed = 0
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for full, rel in _walk_files(root):
            if Path(rel).name in JUNK_FILES:
                continue
            zf.write(full, arcname=rel)
            files_packed += 1

    size_kb = round(out.stat().st_size / 1024, 1)
    return {
        "ok": True,
        "output_zip": str(out),
        "files_packed": files_packed,
        "zip_size_kb": size_kb,
    }


CHECKLIST_SECTIONS: list[tuple[str, list[str]]] = [
    (
        "一、视觉排版",
        [
            "首屏 3 秒内看得懂这是什么游戏、要按哪里开始。",
            "美术是真正的素材（图、精灵图、矢量），不是 emoji 或纯 CSS 色块凑数。",
            "手机竖屏不留黑边、不 letterbox；关键按钮不被刘海和圆角切掉。",
            "UI 字号在 6 寸屏上不用眯眼，重要数字（分数、血量、金币）一眼能读。",
            "同一屏里不超过 3 种主色，按钮、提示、危险状态颜色不互相打架。",
            "动画有过渡（缓动、缩放、粒子），不是整张贴图硬摇晃或翻牌。",
            "加载时有进度或动画，不是白屏干等。",
            "像素/矢量风格全游戏统一，不混用两套画风。",
            "文字排版对齐、留白一致；没有文字压到边缘、没有截断。",
            "截图放商店页也拿得出手：至少一张能当封面的画面。",
        ],
    ),
    (
        "二、音效反馈",
        [
            "有 BGM，并且能循环不断层。",
            "关键动作都有音效：点击、发射、命中、得分、失败、通关。",
            "音效和画面对得上（同帧或差 1 帧内），不能延迟半秒才响。",
            "移动端第一次点击后再解锁音频（iOS/Safari 不允许自动播放）。",
            "有静音/音量开关，并且设置能记住（localStorage）。",
            "音频文件体积可控（优先 ogg/m4a，不要整段 24MB 的 wav）。",
            "有正反馈强化：连击、升级、金币入袋的声音有层次，不只是同一个音。",
            "失败音效不刺耳，重开有鼓励感，不劝退。",
            "切到后台再回来，音频不叠加、不继续偷偷播。",
            "整体音量平衡：BGM 不盖过音效，音效不炸耳。",
        ],
    ),
    (
        "三、跨装置操作",
        [
            "触控和鼠标键盘都能玩，操作说明在游戏内看得到。",
            "手指点击热区够大（至少 44×44 px），不会点空。",
            "横屏/竖屏切换（或锁定）时有提示，界面不崩。",
            "适配安全区（iPhone 刘海、底部横条），按钮不贴着系统手势区。",
            "iPhone Safari 与 Android Chrome 都真机跑过，不只是桌面浏览器。",
            "低端机帧率能接受（30fps 以上），没有明显卡顿和内存暴涨。",
            "切后台、接电话、锁屏回来，游戏能继续或能安全重开。",
            "存档/进度能刷新后保留，不会一刷新就清零。",
            "全屏体验：地址栏和工具栏尽量收起，可以加到主屏幕。",
            "加载失败、资源 404 时有兜底提示，不是黑屏。",
        ],
    ),
]


def quality_checklist() -> str:
    lines = [
        "# 商业级 HTML5 游戏自检清单",
        "",
        "三项都要过才算能发。每一条都能当场验证，不能靠“感觉差不多”。",
        "",
    ]
    for title, items in CHECKLIST_SECTIONS:
        lines.append(f"## {title}")
        lines.append("")
        for i, item in enumerate(items, start=1):
            lines.append(f"- [ ] {i}. {item}")
        lines.append("")
    lines.append("## 交付前最后确认")
    lines.append("")
    lines.append("- [ ] audit_game_build 返回 ok = true（无断链、体积在上限内）。")
    lines.append("- [ ] package_game_zip 打出来的 zip 解压后 index.html 在根目录。")
    lines.append("- [ ] 真机（至少一台 iPhone、一台 Android）从头玩到一次通关或失败。")
    lines.append("")
    return "\n".join(lines)
