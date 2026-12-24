#!/usr/bin/env python3
"""用官方 MCP SDK 的 stdio 客户端，真的起一次服务、真的调三个工具，再解压核对 zip。

用法：
    python test/stdio_client_test.py [项目根目录]
默认项目根目录 = 这个文件的上一级（game-ship-guard-mcp）。

先跑 test/make_test_package.py 生成两个测试包（有问题的 / 干净的）。
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
import zipfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "test" / "sample-game"
CLEAN = ROOT / "test" / "sample-game-clean"
OUT_DIR = ROOT / "test" / "out"
ZIP_OUT = OUT_DIR / "star-harbor.zip"
UNZIP_DIR = OUT_DIR / "unzipped"
JUNK_NAMES = {".git", "node_modules", "__pycache__", ".vscode", ".DS_Store", ".env"}


def show(title: str, result) -> None:
    print(f"\n===== {title} =====")
    if getattr(result, "isError", False):
        print("[工具返回错误]")
    for item in result.content:
        text = getattr(item, "text", None)
        if text is None:
            print(f"[{item.type} 内容]")
            continue
        try:
            print(json.dumps(json.loads(text), ensure_ascii=False, indent=2))
        except (json.JSONDecodeError, TypeError):
            print(text)


def unzip_and_check() -> None:
    print("\n===== 4) 解压核对 zip 内容 =====")
    if UNZIP_DIR.exists():
        shutil.rmtree(UNZIP_DIR)
    UNZIP_DIR.mkdir(parents=True)
    with zipfile.ZipFile(ZIP_OUT) as zf:
        names = zf.namelist()
        zf.extractall(UNZIP_DIR)
    print(f"zip 内条目 {len(names)} 个：")
    for n in names:
        print(f"  {n}")
    junk = [n for n in names if any(part in JUNK_NAMES for part in Path(n).parts)]
    print(f"垃圾档残留：{junk if junk else '无'}")
    print(f"index.html 在根目录：{(UNZIP_DIR / 'index.html').is_file()}")
    print(f"解压后总大小：{round(sum(f.stat().st_size for f in UNZIP_DIR.rglob('*') if f.is_file()) / 1024 / 1024, 2)}MB")


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "run_server.py")],
        cwd=str(ROOT),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print(f"已连接：{init.serverInfo.name} {init.serverInfo.version}")

            tools = await session.list_tools()
            print("工具列表：")
            for t in tools.tools:
                print(f"  - {t.name}: {(t.description or '').splitlines()[0]}")

            show(
                "1) audit_game_build(默认平台 default，20MB)",
                await session.call_tool("audit_game_build", {"project_dir": str(SAMPLE)}),
            )
            show(
                "2) audit_game_build(target_platform=crazygames，250MB)",
                await session.call_tool(
                    "audit_game_build",
                    {"project_dir": str(SAMPLE), "target_platform": "crazygames"},
                ),
            )
            show(
                "3) package_game_zip -> test/out/star-harbor.zip",
                await session.call_tool(
                    "package_game_zip",
                    {"project_dir": str(SAMPLE), "output_zip_path": str(ZIP_OUT)},
                ),
            )

            unzip_and_check()

            show(
                "5) audit_game_build(解压出来的那份，验证包是干净的)",
                await session.call_tool("audit_game_build", {"project_dir": str(UNZIP_DIR)}),
            )
            show(
                "6) audit_game_build(干净对照包，应该 ok = true)",
                await session.call_tool("audit_game_build", {"project_dir": str(CLEAN)}),
            )
            show(
                "7) audit_game_build(目录里没有 index.html)",
                await session.call_tool(
                    "audit_game_build", {"project_dir": str(ROOT / "test" / "no-index")}
                ),
            )
            show(
                "8) 错误路径：project_dir 不存在",
                await session.call_tool("audit_game_build", {"project_dir": "/tmp/not-a-game"}),
            )
            show(
                "9) 错误路径：target_platform 写错",
                await session.call_tool(
                    "audit_game_build",
                    {"project_dir": str(SAMPLE), "target_platform": "steam"},
                ),
            )
            show(
                "10) get_commercial_quality_checklist()",
                await session.call_tool("get_commercial_quality_checklist", {}),
            )


if __name__ == "__main__":
    asyncio.run(main())
