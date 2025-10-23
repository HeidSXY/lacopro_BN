"""API 路由导出。"""

from .alerts import router as alerts
from .commands import router as commands
from .dashboard import router as dashboard

__all__ = ["alerts", "commands", "dashboard"]
