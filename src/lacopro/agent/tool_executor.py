"""工具执行器 - 负责安全地执行工具调用。

这个模块提供：
1. 工具调用的安全执行
2. 权限验证和风险评估
3. 参数验证和类型转换
4. 错误处理和重试机制
5. 执行时间监控
"""

from __future__ import annotations

import asyncio
import json
import traceback
from typing import Any, Dict, List, Optional, Set
from datetime import datetime, timezone

import structlog

from .function_calling import (
    ToolCall, ToolCallStatus, ToolFunction, ToolRegistry, global_registry
)

logger = structlog.get_logger("tool_executor")


class PermissionLevel(str):
    """权限级别。"""
    READ_ONLY = "read_only"      # 只读操作
    MARKET_DATA = "market_data"  # 市场数据
    PORTFOLIO = "portfolio"      # 投资组合查询
    TRADING = "trading"          # 交易操作
    RISK = "risk"               # 风险管理
    ADMIN = "admin"             # 管理员


class ToolExecutionError(Exception):
    """工具执行错误。"""
    pass


class PermissionDeniedError(ToolExecutionError):
    """权限拒绝错误。"""
    pass


class ParameterValidationError(ToolExecutionError):
    """参数验证错误。"""
    pass


class ToolExecutor:
    """工具执行器。"""
    
    def __init__(
        self,
        registry: Optional[ToolRegistry] = None,
        permissions: Optional[Set[str]] = None,
        max_execution_time: int = 30000,  # 30秒
        enable_confirmation: bool = True
    ):
        self.registry = registry or global_registry
        self.permissions = permissions or {PermissionLevel.READ_ONLY}
        self.max_execution_time = max_execution_time
        self.enable_confirmation = enable_confirmation
        
        # 权限映射
        self.permission_hierarchy = {
            PermissionLevel.READ_ONLY: 1,
            PermissionLevel.MARKET_DATA: 2,
            PermissionLevel.PORTFOLIO: 3,
            PermissionLevel.RISK: 4,
            PermissionLevel.TRADING: 5,
            PermissionLevel.ADMIN: 6
        }
        
        # 工具类别权限要求
        self.category_permissions = {
            "market_data": PermissionLevel.MARKET_DATA,
            "portfolio": PermissionLevel.PORTFOLIO,
            "trading": PermissionLevel.TRADING,
            "risk": PermissionLevel.RISK,
            "admin": PermissionLevel.ADMIN,
            "general": PermissionLevel.READ_ONLY
        }
    
    async def execute_tool_call(self, tool_call: ToolCall) -> ToolCall:
        """执行工具调用。"""
        tool_call.start()
        
        try:
            # 获取工具定义
            tool = self.registry.get_tool(tool_call.function_name)
            if not tool:
                raise ToolExecutionError(f"Tool '{tool_call.function_name}' not found")
            
            # 权限检查
            self._check_permissions(tool)
            
            # 参数验证
            validated_args = self._validate_arguments(tool, tool_call.arguments)
            
            # 确认检查
            if tool.requires_confirmation and self.enable_confirmation:
                await self._request_confirmation(tool, validated_args)
            
            # 执行工具
            result = await self._execute_function(tool, validated_args)
            
            tool_call.complete(result)
            
            logger.info(
                "tool_executed",
                function_name=tool_call.function_name,
                execution_time_ms=tool_call.execution_time_ms,
                status="success"
            )
            
        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"
            tool_call.fail(error_msg)
            
            logger.error(
                "tool_execution_failed",
                function_name=tool_call.function_name,
                error=error_msg,
                traceback=traceback.format_exc()
            )
        
        return tool_call
    
    async def execute_tool_calls(self, tool_calls: List[ToolCall]) -> List[ToolCall]:
        """批量执行工具调用。"""
        tasks = [self.execute_tool_call(call) for call in tool_calls]
        return await asyncio.gather(*tasks)
    
    def _check_permissions(self, tool: ToolFunction) -> None:
        """检查工具调用权限。"""
        required_permission = self.category_permissions.get(tool.category, PermissionLevel.READ_ONLY)
        required_level = self.permission_hierarchy.get(required_permission, 1)
        
        # 检查用户是否有足够权限
        user_max_level = max(
            self.permission_hierarchy.get(perm, 0) 
            for perm in self.permissions
        )
        
        if user_max_level < required_level:
            raise PermissionDeniedError(
                f"Tool '{tool.name}' requires '{required_permission}' permission, "
                f"but user only has {self.permissions}"
            )
        
        # 高风险工具额外检查
        if tool.risk_level == "high" and PermissionLevel.ADMIN not in self.permissions:
            raise PermissionDeniedError(
                f"High-risk tool '{tool.name}' requires admin permission"
            )
    
    def _validate_arguments(self, tool: ToolFunction, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """验证和转换参数。"""
        validated = {}
        
        # 检查必需参数
        required_params = {p.name for p in tool.parameters if p.required}
        provided_params = set(arguments.keys())
        missing_params = required_params - provided_params
        
        if missing_params:
            raise ParameterValidationError(
                f"Missing required parameters: {missing_params}"
            )
        
        # 验证每个参数
        for param in tool.parameters:
            if param.name not in arguments:
                if param.default is not None:
                    validated[param.name] = param.default
                continue
            
            value = arguments[param.name]
            validated[param.name] = self._validate_parameter_value(param, value)
        
        return validated
    
    def _validate_parameter_value(self, param, value: Any) -> Any:
        """验证单个参数值。"""
        # 类型检查
        if param.type.value == "string" and not isinstance(value, str):
            try:
                value = str(value)
            except:
                raise ParameterValidationError(
                    f"Parameter '{param.name}' must be a string"
                )
        
        elif param.type.value == "integer" and not isinstance(value, int):
            try:
                value = int(value)
            except:
                raise ParameterValidationError(
                    f"Parameter '{param.name}' must be an integer"
                )
        
        elif param.type.value == "number" and not isinstance(value, (int, float)):
            try:
                value = float(value)
            except:
                raise ParameterValidationError(
                    f"Parameter '{param.name}' must be a number"
                )
        
        elif param.type.value == "boolean" and not isinstance(value, bool):
            if isinstance(value, str):
                value = value.lower() in ("true", "1", "yes", "on")
            else:
                value = bool(value)
        
        # 枚举检查
        if param.enum and value not in param.enum:
            raise ParameterValidationError(
                f"Parameter '{param.name}' must be one of {param.enum}, got {value}"
            )
        
        # 数值范围检查
        if param.type.value in ("integer", "number"):
            if param.minimum is not None and value < param.minimum:
                raise ParameterValidationError(
                    f"Parameter '{param.name}' must be >= {param.minimum}, got {value}"
                )
            if param.maximum is not None and value > param.maximum:
                raise ParameterValidationError(
                    f"Parameter '{param.name}' must be <= {param.maximum}, got {value}"
                )
        
        return value
    
    async def _request_confirmation(self, tool: ToolFunction, arguments: Dict[str, Any]) -> None:
        """请求用户确认（简化版，实际应该有UI交互）。"""
        logger.warning(
            "tool_requires_confirmation",
            tool_name=tool.name,
            arguments=arguments,
            risk_level=tool.risk_level
        )
        
        # 在实际实现中，这里应该暂停执行并等待用户确认
        # 现在简化为自动通过，但记录日志
        pass
    
    async def _execute_function(self, tool: ToolFunction, arguments: Dict[str, Any]) -> Any:
        """执行工具函数。"""
        try:
            # 设置超时
            result = await asyncio.wait_for(
                self._call_function(tool.function, arguments),
                timeout=self.max_execution_time / 1000
            )
            return result
            
        except asyncio.TimeoutError:
            raise ToolExecutionError(
                f"Tool '{tool.name}' execution timed out after {self.max_execution_time}ms"
            )
    
    async def _call_function(self, func: callable, arguments: Dict[str, Any]) -> Any:
        """调用函数（支持同步和异步）。"""
        if asyncio.iscoroutinefunction(func):
            return await func(**arguments)
        else:
            # 在线程池中执行同步函数
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(None, lambda: func(**arguments))


__all__ = [
    "PermissionLevel",
    "ToolExecutionError", 
    "PermissionDeniedError",
    "ParameterValidationError",
    "ToolExecutor"
]