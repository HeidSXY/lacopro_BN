"""工具层基础类型。"""

from __future__ import annotations

from typing import Protocol


class AsyncTool(Protocol):
    """所有异步工具需实现 run/close 等接口。"""

    async def close(self) -> None:
        """释放底层资源。"""
        ...


__all__ = ["AsyncTool"]
