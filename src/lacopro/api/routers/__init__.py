"""API 路由导出。"""

from .alerts import router as alerts
from .commands import router as commands

__all__ = ["alerts", "commands"]
