"""对话状态管理器 - 管理多轮对话状态和推理链。

这个模块提供：
1. 对话历史管理
2. 工具调用链追踪
3. 推理过程记录
4. 上下文状态保持
5. 对话分支和回滚
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Union
from uuid import uuid4

import structlog

from .function_calling import ConversationTurn, ToolCall

logger = structlog.get_logger("conversation_manager")


@dataclass
class ReasoningStep:
    """推理步骤。"""
    id: str = field(default_factory=lambda: str(uuid4()))
    step_type: str = "analysis"  # analysis, planning, tool_selection, execution, reflection
    content: str = ""
    confidence: float = 0.0
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConversationContext:
    """对话上下文。"""
    user_intent: str = ""
    current_task: str = ""
    market_context: Dict[str, Any] = field(default_factory=dict)
    portfolio_context: Dict[str, Any] = field(default_factory=dict)
    risk_context: Dict[str, Any] = field(default_factory=dict)
    constraints: List[str] = field(default_factory=list)
    preferences: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConversationState:
    """对话状态。"""
    id: str = field(default_factory=lambda: str(uuid4()))
    turns: List[ConversationTurn] = field(default_factory=list)
    reasoning_chain: List[ReasoningStep] = field(default_factory=list)
    context: ConversationContext = field(default_factory=ConversationContext)
    status: str = "active"  # active, completed, failed, paused
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    
    def update_timestamp(self) -> None:
        """更新时间戳。"""
        self.updated_at = datetime.now(timezone.utc)


class ConversationManager:
    """对话管理器。"""
    
    def __init__(self, max_turns: int = 50, max_reasoning_steps: int = 100):
        self.max_turns = max_turns
        self.max_reasoning_steps = max_reasoning_steps
        self._conversations: Dict[str, ConversationState] = {}
        self._current_conversation_id: Optional[str] = None
    
    def start_conversation(
        self,
        user_intent: str = "",
        initial_context: Optional[Dict[str, Any]] = None
    ) -> str:
        """开始新对话。"""
        conversation_id = str(uuid4())
        
        context = ConversationContext(user_intent=user_intent)
        if initial_context:
            context.market_context = initial_context.get("market_context", {})
            context.portfolio_context = initial_context.get("portfolio_context", {})
            context.risk_context = initial_context.get("risk_context", {})
            context.constraints = initial_context.get("constraints", [])
            context.preferences = initial_context.get("preferences", {})
        
        conversation = ConversationState(
            id=conversation_id,
            context=context
        )
        
        self._conversations[conversation_id] = conversation
        self._current_conversation_id = conversation_id
        
        logger.info(
            "conversation_started",
            conversation_id=conversation_id,
            user_intent=user_intent
        )
        
        return conversation_id
    
    def get_conversation(self, conversation_id: Optional[str] = None) -> Optional[ConversationState]:
        """获取对话状态。"""
        conv_id = conversation_id or self._current_conversation_id
        if not conv_id:
            return None
        return self._conversations.get(conv_id)
    
    def add_user_message(
        self,
        content: str,
        conversation_id: Optional[str] = None
    ) -> ConversationTurn:
        """添加用户消息。"""
        conversation = self.get_conversation(conversation_id)
        if not conversation:
            raise ValueError("No active conversation")
        
        turn = ConversationTurn(
            role="user",
            content=content
        )
        
        conversation.turns.append(turn)
        conversation.update_timestamp()
        
        # 清理旧的对话轮次
        self._cleanup_turns(conversation)
        
        logger.info(
            "user_message_added",
            conversation_id=conversation.id,
            turn_id=turn.id,
            content_length=len(content)
        )
        
        return turn
    
    def add_assistant_message(
        self,
        content: str,
        tool_calls: Optional[List[ToolCall]] = None,
        reasoning: Optional[str] = None,
        conversation_id: Optional[str] = None
    ) -> ConversationTurn:
        """添加助手消息。"""
        conversation = self.get_conversation(conversation_id)
        if not conversation:
            raise ValueError("No active conversation")
        
        turn = ConversationTurn(
            role="assistant",
            content=content,
            tool_calls=tool_calls or [],
            reasoning=reasoning
        )
        
        conversation.turns.append(turn)
        conversation.update_timestamp()
        
        # 清理旧的对话轮次
        self._cleanup_turns(conversation)
        
        logger.info(
            "assistant_message_added",
            conversation_id=conversation.id,
            turn_id=turn.id,
            tool_calls_count=len(turn.tool_calls),
            has_reasoning=bool(reasoning)
        )
        
        return turn
    
    def add_reasoning_step(
        self,
        step_type: str,
        content: str,
        confidence: float = 0.0,
        metadata: Optional[Dict[str, Any]] = None,
        conversation_id: Optional[str] = None
    ) -> ReasoningStep:
        """添加推理步骤。"""
        conversation = self.get_conversation(conversation_id)
        if not conversation:
            raise ValueError("No active conversation")
        
        step = ReasoningStep(
            step_type=step_type,
            content=content,
            confidence=confidence,
            metadata=metadata or {}
        )
        
        conversation.reasoning_chain.append(step)
        conversation.update_timestamp()
        
        # 清理旧的推理步骤
        self._cleanup_reasoning_steps(conversation)
        
        logger.debug(
            "reasoning_step_added",
            conversation_id=conversation.id,
            step_id=step.id,
            step_type=step_type,
            confidence=confidence
        )
        
        return step
    
    def update_context(
        self,
        updates: Dict[str, Any],
        conversation_id: Optional[str] = None
    ) -> None:
        """更新对话上下文。"""
        conversation = self.get_conversation(conversation_id)
        if not conversation:
            raise ValueError("No active conversation")
        
        context = conversation.context
        
        if "user_intent" in updates:
            context.user_intent = updates["user_intent"]
        if "current_task" in updates:
            context.current_task = updates["current_task"]
        if "market_context" in updates:
            context.market_context.update(updates["market_context"])
        if "portfolio_context" in updates:
            context.portfolio_context.update(updates["portfolio_context"])
        if "risk_context" in updates:
            context.risk_context.update(updates["risk_context"])
        if "constraints" in updates:
            context.constraints.extend(updates["constraints"])
        if "preferences" in updates:
            context.preferences.update(updates["preferences"])
        
        conversation.update_timestamp()
        
        logger.info(
            "context_updated",
            conversation_id=conversation.id,
            updates=list(updates.keys())
        )
    
    def get_recent_turns(
        self,
        count: int = 10,
        conversation_id: Optional[str] = None
    ) -> List[ConversationTurn]:
        """获取最近的对话轮次。"""
        conversation = self.get_conversation(conversation_id)
        if not conversation:
            return []
        
        return conversation.turns[-count:]
    
    def get_reasoning_chain(
        self,
        step_types: Optional[List[str]] = None,
        conversation_id: Optional[str] = None
    ) -> List[ReasoningStep]:
        """获取推理链。"""
        conversation = self.get_conversation(conversation_id)
        if not conversation:
            return []
        
        if step_types:
            return [
                step for step in conversation.reasoning_chain
                if step.step_type in step_types
            ]
        
        return conversation.reasoning_chain
    
    def get_tool_call_history(
        self,
        conversation_id: Optional[str] = None
    ) -> List[ToolCall]:
        """获取工具调用历史。"""
        conversation = self.get_conversation(conversation_id)
        if not conversation:
            return []
        
        tool_calls = []
        for turn in conversation.turns:
            tool_calls.extend(turn.tool_calls)
        
        return tool_calls
    
    def export_conversation(
        self,
        conversation_id: Optional[str] = None,
        include_reasoning: bool = True
    ) -> Dict[str, Any]:
        """导出对话数据。"""
        conversation = self.get_conversation(conversation_id)
        if not conversation:
            return {}
        
        data = {
            "id": conversation.id,
            "status": conversation.status,
            "created_at": conversation.created_at.isoformat(),
            "updated_at": conversation.updated_at.isoformat(),
            "context": {
                "user_intent": conversation.context.user_intent,
                "current_task": conversation.context.current_task,
                "market_context": conversation.context.market_context,
                "portfolio_context": conversation.context.portfolio_context,
                "risk_context": conversation.context.risk_context,
                "constraints": conversation.context.constraints,
                "preferences": conversation.context.preferences
            },
            "turns": [
                {
                    "id": turn.id,
                    "role": turn.role,
                    "content": turn.content,
                    "timestamp": turn.timestamp.isoformat(),
                    "tool_calls": [
                        {
                            "id": call.id,
                            "function_name": call.function_name,
                            "arguments": call.arguments,
                            "status": call.status,
                            "result": call.result,
                            "error": call.error
                        }
                        for call in turn.tool_calls
                    ],
                    "reasoning": turn.reasoning
                }
                for turn in conversation.turns
            ]
        }
        
        if include_reasoning:
            data["reasoning_chain"] = [
                {
                    "id": step.id,
                    "step_type": step.step_type,
                    "content": step.content,
                    "confidence": step.confidence,
                    "timestamp": step.timestamp.isoformat(),
                    "metadata": step.metadata
                }
                for step in conversation.reasoning_chain
            ]
        
        return data
    
    def _cleanup_turns(self, conversation: ConversationState) -> None:
        """清理旧的对话轮次。"""
        if len(conversation.turns) > self.max_turns:
            # 保留最近的轮次
            conversation.turns = conversation.turns[-self.max_turns:]
    
    def _cleanup_reasoning_steps(self, conversation: ConversationState) -> None:
        """清理旧的推理步骤。"""
        if len(conversation.reasoning_chain) > self.max_reasoning_steps:
            # 保留最近的步骤
            conversation.reasoning_chain = conversation.reasoning_chain[-self.max_reasoning_steps:]


__all__ = [
    "ReasoningStep",
    "ConversationContext", 
    "ConversationState",
    "ConversationManager"
]