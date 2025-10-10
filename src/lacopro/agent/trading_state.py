"""全局交易状态管理器。"""

from __future__ import annotations

from enum import Enum
from typing import Optional
import structlog

logger = structlog.get_logger("trading_state")


class TradingMode(str, Enum):
    """交易模式枚举。"""
    ACTIVE = "active"        # 正常交易模式
    PAUSED = "paused"        # 完全暂停（不触发、不推理、不交易）


class TradingStateManager:
    """全局交易状态管理器（单例模式）。"""

    _instance: Optional[TradingStateManager] = None

    def __init__(self) -> None:
        if TradingStateManager._instance is not None:
            raise RuntimeError("TradingStateManager is a singleton. Use get_instance().")

        self._mode: TradingMode = TradingMode.ACTIVE
        logger.info("trading_state.initialized", mode=self._mode.value)

    @classmethod
    def get_instance(cls) -> TradingStateManager:
        """获取单例实例。"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @property
    def mode(self) -> TradingMode:
        """获取当前交易模式。"""
        return self._mode

    @property
    def is_active(self) -> bool:
        """是否处于活跃交易状态。"""
        return self._mode == TradingMode.ACTIVE

    @property
    def is_paused(self) -> bool:
        """是否完全暂停。"""
        return self._mode == TradingMode.PAUSED

    @property
    def should_trigger_analysis(self) -> bool:
        """是否应该触发分析（仅ACTIVE模式）。"""
        return self._mode == TradingMode.ACTIVE

    def set_active(self) -> None:
        """设置为正常交易模式。"""
        old_mode = self._mode
        self._mode = TradingMode.ACTIVE
        logger.info("trading_state.mode_changed", old_mode=old_mode.value, new_mode=self._mode.value)

    def set_paused(self) -> None:
        """设置为完全暂停模式。"""
        old_mode = self._mode
        self._mode = TradingMode.PAUSED
        logger.info("trading_state.mode_changed", old_mode=old_mode.value, new_mode=self._mode.value)



def get_trading_state() -> TradingStateManager:
    """获取全局交易状态管理器实例。"""
    return TradingStateManager.get_instance()
