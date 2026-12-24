#!/usr/bin/env python3
"""启动入口：python run_server.py（stdio 模式，给 Claude Desktop / Cursor 调用）。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from game_ship_guard_mcp.server import main  # noqa: E402

if __name__ == "__main__":
    main()
