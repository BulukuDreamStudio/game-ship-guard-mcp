"""MCP 层：把 core.py 的三个函数包成 MCP 工具，走 stdio。"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from . import core

mcp = FastMCP(
    "game-ship-guard-mcp",
    instructions=(
        "本地 HTML5 游戏发布前的体检与打包。"
        "audit_game_build 查 index.html、断链、体积上限、垃圾档；"
        "package_game_zip 打干净 zip；"
        "get_commercial_quality_checklist 返回商业级自检清单。"
    ),
    log_level="WARNING",
)


# license_key 目前只是占位：v1 不做授权服务器，传什么都放行。
# 以后要收费时，在这里加一次远程校验（例如 POST license_key 到授权接口），失败就抛错。


@mcp.tool()
def audit_game_build(
    project_dir: str,
    target_platform: str = "default",
    license_key: str = "",
) -> dict[str, Any]:
    """体检一个本地 HTML5 游戏目录：index.html、本地断链、体积上限、垃圾档。

    Args:
        project_dir: 游戏项目根目录的绝对路径（里面应该有 index.html）。
        target_platform: default(20MB) / itch.io(500MB) / crazygames(250MB) / poki(20MB)。
        license_key: 预留参数，v1 不校验，随便填或留空。
    """
    return core.audit_build(project_dir, target_platform)


@mcp.tool()
def package_game_zip(
    project_dir: str,
    output_zip_path: str,
    license_key: str = "",
) -> dict[str, Any]:
    """把游戏目录打成干净 zip：自动排除 .git / node_modules / .DS_Store 等垃圾档。

    Args:
        project_dir: 游戏项目根目录的绝对路径（必须有 index.html）。
        output_zip_path: 输出 zip 的路径，父目录不存在会自动建。
        license_key: 预留参数，v1 不校验。
    """
    return core.package_zip(project_dir, output_zip_path)


@mcp.tool()
def get_commercial_quality_checklist(license_key: str = "") -> str:
    """返回商业级 HTML5 游戏自检清单（视觉排版 / 音效反馈 / 跨装置操作）。"""
    return core.quality_checklist()


def main() -> None:
    mcp.run()  # 默认就是 stdio


if __name__ == "__main__":
    main()
