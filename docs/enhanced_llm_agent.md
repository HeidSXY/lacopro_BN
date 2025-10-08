# Enhanced LLM Agent 文档

## 概述

Enhanced LLM Agent 是 LacoPro 项目中的高级智能代理系统，它集成了大语言模型推理、工具调用、安全防护和决策链等功能，为投资决策提供全面的智能支持。

## 核心组件

### 1. EnhancedLLMReasoner (增强型LLM推理器)

**位置**: `src/lacopro/agent/enhanced_llm_reasoner.py`

**功能特性**:
- 🧠 **智能推理**: 基于大语言模型的高级推理能力
- 🔗 **决策链**: 支持多步骤决策流程
- 🛠️ **工具集成**: 无缝集成各种分析工具
- 📊 **上下文感知**: 基于市场数据和投资组合状态的智能决策

**主要方法**:
```python
async def plan(self, observation: Observation) -> ReasonerResult
async def reason_with_tools(self, query: str, context: Dict[str, Any]) -> Dict[str, Any]
```

### 2. ToolExecutor (工具执行器)

**位置**: `src/lacopro/agent/tool_executor.py`

**功能特性**:
- ⚡ **异步执行**: 支持并发工具调用
- 🔒 **权限控制**: 基于用户权限的工具访问控制
- 📝 **执行日志**: 详细的工具执行记录
- 🛡️ **错误处理**: 完善的异常处理机制

**主要方法**:
```python
async def execute_tool_call(self, tool_call: ToolCall) -> ToolCall
async def execute_tool_calls(self, tool_calls: List[ToolCall]) -> List[ToolCall]
```

### 3. SecurityGuard (安全防护)

**位置**: `src/lacopro/agent/safety_guards.py`

**功能特性**:
- 🛡️ **风险评估**: 实时评估工具调用风险
- 📋 **规则引擎**: 可配置的安全规则系统
- 🚨 **违规检测**: 自动检测和阻止违规操作
- 📊 **安全报告**: 生成详细的安全状态报告

**主要方法**:
```python
async def check_tool_call(self, tool_call: ToolCall) -> bool
async def assess_tool_call_risk(self, tool_function: ToolFunction, arguments: Dict[str, Any]) -> float
```

### 4. FunctionCalling (函数调用系统)

**位置**: `src/lacopro/agent/function_calling.py`

**功能特性**:
- 🔄 **自动注册**: 基于装饰器的工具自动注册
- 📋 **参数验证**: 自动参数类型检查和验证
- 🏷️ **元数据管理**: 完整的工具元数据支持
- 🔧 **灵活配置**: 支持多种参数类型和配置选项

## 使用示例

### 基础使用

```python
from lacopro.agent.enhanced_llm_reasoner import EnhancedLLMReasoner
from lacopro.agent.context import ContextBuilder, Observation
from lacopro.config.settings import get_settings

# 初始化组件
settings = get_settings()
reasoner = EnhancedLLMReasoner(settings=settings, provider="yunwu")

# 创建观察数据
observation = Observation(
    timestamp=datetime.now(),
    metrics={"btc_price": 45000, "portfolio_value": 10000},
    market_data={"symbol": "BTCUSDT", "price": 45000}
)

# 执行推理
result = await reasoner.plan(observation)
print(f"决策计划: {result.plan.summary}")
```

### 工具调用示例

```python
from lacopro.agent.tool_executor import ToolExecutor
from lacopro.agent.function_calling import ToolCall, auto_register_tool

# 定义工具函数
@auto_register_tool(
    name="analyze_market_trend",
    description="分析市场趋势",
    parameters={
        "symbol": {"type": "string", "description": "交易对符号"},
        "timeframe": {"type": "string", "description": "时间框架"}
    }
)
def analyze_market_trend(symbol: str, timeframe: str = "1h") -> Dict[str, Any]:
    # 市场分析逻辑
    return {
        "symbol": symbol,
        "trend": "bullish",
        "strength": 0.75,
        "timeframe": timeframe
    }

# 执行工具调用
tool_executor = ToolExecutor()
tool_call = ToolCall(
    id="call_001",
    function_name="analyze_market_trend",
    arguments={"symbol": "BTCUSDT", "timeframe": "4h"}
)

result = await tool_executor.execute_tool_call(tool_call)
print(f"分析结果: {result.result}")
```

### 安全防护示例

```python
from lacopro.agent.safety_guards import SecurityGuard

# 初始化安全防护
security_guard = SecurityGuard()

# 检查工具调用安全性
is_safe = await security_guard.check_tool_call(tool_call)
if is_safe:
    print("✅ 工具调用安全")
else:
    print("❌ 工具调用被阻止")

# 获取安全状态报告
status = security_guard.get_security_status()
print(f"安全状态: {status}")
```

## 完整投资决策流程

Enhanced LLM Agent 支持完整的投资决策流程：

### 1. 市场分析阶段
- 技术指标分析
- 基本面分析
- 情绪分析
- 风险评估

### 2. 投资组合评估
- 当前持仓分析
- 风险敞口计算
- 收益表现评估
- 资产配置优化

### 3. 决策生成
- 综合分析结果
- 生成投资建议
- 计算仓位大小
- 设定止损止盈

### 4. 安全检查
- 风险规则验证
- 权限检查
- 合规性审核
- 执行前确认

### 5. 执行监控
- 订单执行跟踪
- 实时风险监控
- 异常情况处理
- 结果反馈

## 配置选项

### LLM 提供商配置

```python
# 支持的提供商
providers = ["yunwu", "openai", "anthropic", "local"]

# 配置示例
settings = {
    "llm_provider": "yunwu",
    "llm_model": "gpt-4",
    "max_tokens": 2000,
    "temperature": 0.7
}
```

### 安全规则配置

```python
# 安全规则示例
security_rules = [
    {
        "name": "max_position_size",
        "type": "limit",
        "value": 0.1,  # 最大仓位10%
        "severity": "high"
    },
    {
        "name": "daily_loss_limit",
        "type": "threshold",
        "value": 0.05,  # 日损失限制5%
        "severity": "critical"
    }
]
```

## 性能优化

### 1. 异步处理
- 所有工具调用都是异步的
- 支持并发执行多个工具
- 优化的事件循环管理

### 2. 缓存机制
- LLM 响应缓存
- 市场数据缓存
- 计算结果缓存

### 3. 资源管理
- 连接池管理
- 内存使用优化
- 自动资源清理

## 错误处理

### 1. 工具执行错误
```python
try:
    result = await tool_executor.execute_tool_call(tool_call)
except ToolExecutionError as e:
    logger.error(f"工具执行失败: {e}")
    # 错误恢复逻辑
```

### 2. LLM 调用错误
```python
try:
    result = await reasoner.plan(observation)
except LLMError as e:
    logger.error(f"LLM 调用失败: {e}")
    # 降级处理逻辑
```

### 3. 安全检查错误
```python
try:
    is_safe = await security_guard.check_tool_call(tool_call)
except SecurityError as e:
    logger.error(f"安全检查失败: {e}")
    # 安全处理逻辑
```

## 扩展开发

### 1. 添加新工具

```python
@auto_register_tool(
    name="custom_analysis",
    description="自定义分析工具",
    parameters={
        "data": {"type": "object", "description": "分析数据"},
        "method": {"type": "string", "description": "分析方法"}
    }
)
def custom_analysis(data: Dict[str, Any], method: str) -> Dict[str, Any]:
    # 自定义分析逻辑
    return {"result": "analysis_complete"}
```

### 2. 添加安全规则

```python
class CustomSecurityRule(SecurityRule):
    def __init__(self):
        super().__init__(
            name="custom_rule",
            description="自定义安全规则",
            severity="medium"
        )
    
    async def check(self, tool_call: ToolCall) -> bool:
        # 自定义检查逻辑
        return True
```

### 3. 自定义推理器

```python
class CustomReasoner(EnhancedLLMReasoner):
    async def plan(self, observation: Observation) -> ReasonerResult:
        # 自定义推理逻辑
        result = await super().plan(observation)
        # 额外处理
        return result
```

## 最佳实践

### 1. 工具设计
- 保持工具功能单一和专注
- 提供清晰的参数描述
- 实现适当的错误处理
- 添加详细的日志记录

### 2. 安全考虑
- 始终验证输入参数
- 实施适当的权限检查
- 监控异常行为
- 定期审核安全规则

### 3. 性能优化
- 使用异步操作
- 实施适当的缓存
- 监控资源使用
- 优化数据库查询

### 4. 监控和调试
- 添加详细的日志
- 实施性能监控
- 设置告警机制
- 定期性能分析

## 故障排除

### 常见问题

1. **工具调用失败**
   - 检查工具注册状态
   - 验证参数格式
   - 查看错误日志

2. **LLM 响应异常**
   - 检查 API 配置
   - 验证网络连接
   - 查看提供商状态

3. **安全检查阻止**
   - 检查安全规则配置
   - 验证用户权限
   - 查看违规日志

4. **性能问题**
   - 检查资源使用
   - 优化查询逻辑
   - 调整缓存策略

## 更新日志

### v1.0.0 (2024-01-XX)
- ✨ 初始版本发布
- 🧠 集成 EnhancedLLMReasoner
- 🛠️ 完整的工具调用系统
- 🛡️ 安全防护机制
- 📊 投资决策流程支持

---

更多详细信息请参考源代码和示例文件。