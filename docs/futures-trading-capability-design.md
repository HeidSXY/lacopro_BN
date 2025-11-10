# 合约交易能力迭代 - 完整架构设计方案

> **文档版本**: v1.0
> **最后更新**: 2025-11-09
> **作者**: Claude Code 深度分析
> **状态**: 架构设计阶段（未实施）

---

## 📋 目录

1. [现状分析](#现状分析)
2. [现货 vs 合约交易本质区别](#现货-vs-合约交易本质区别)
3. [合约能力需求分析](#合约能力需求分析)
4. [系统优化设计方案](#系统优化设计方案)
5. [实施路线图](#实施路线图)
6. [关键架构决策](#关键架构决策)
7. [技术债务与成本评估](#技术债务与成本评估)
8. [核心设计原则](#核心设计原则)
9. [预期收益 vs 风险](#预期收益-vs-风险)
10. [推荐行动方案](#推荐行动方案)

---

## 现状分析

### 当前系统的交易能力评估

#### 现货交易 ✅ 完全支持
```
✅ 订单类型：市价单、限价单
✅ 支持币种：所有Binance现货对
✅ 执行方式：买入/卖出完整交易
✅ 风险等级：相对低（无杠杆）
✅ 当前状态：生产环境稳定运行
```

#### 期货交易 ⚠️ 部分支持
```
✅ 已支持：
   - 期货持仓查询（positionRisk API）
   - 期货权益计算
   - 保证金监控规则存在
   - 期货数据在portfolio中可见

❌ 未支持：
   - 市场上开新仓位（不能调用open_order）
   - 平仓现有仓位（不能调用close_order）
   - 杠杆倍数动态设置（set_leverage API）
   - 期货止损止盈自动执行
   - 保证金充足性自动调整
   - 双向头寸管理（LONG/SHORT并存）
```

### 核心问题

**系统能看到期货持仓，但不能主动操作它。** 这是一个单向的、被动的架构。

---

## 现货 vs 合约交易本质区别

### 交易流程对比

#### 现货交易流程（简单）
```
决策：BUY 1 BTC
   ↓
直接下单：ORDER SIDE=BUY
   ↓
持仓结果：+1 BTC （拥有资产）
```

#### 合约交易流程（复杂）
```
决策：用 2倍杠杆 开多 1 BTC
   ↓
检查条件：保证金 >= 1000 USDT (50%) ?
   ↓
设置杠杆：LEVERAGE = 2x
   ↓
开仓：POSITION_SIDE=LONG, QUANTITY=1
   ↓
持仓结果：
   - 可用保证金：-1000 USDT
   - 杠杆：2x
   - 仓位价值：2 BTC（等值）
   - 浮盈/浮亏：±1% = ±20 USDT 或 ±2000 USDT清液风险
   ↓
持续监控：
   - 保证金率 < 5% → 清液风险
   - 浮亏超过保证金 → 被强制平仓
   ↓
结束方式：
   - 主动平仓：POSITION_SIDE=CLOSE
   - 被动清液：保证金不足（极端情况）
```

### 关键差异维度

| 维度 | 现货 | 合约 |
|------|------|------|
| **本质** | 拥有资产 | 持有承诺 |
| **开仓** | 一步到位 | 需要准备保证金 |
| **平仓** | 卖出即可 | 必须回购平仓 |
| **杠杆** | 固定1倍 | 可配置1-125倍 |
| **风险** | 最多亏本金 | 可能爆仓清液 |
| **监控** | 定期检查 | 实时保证金 |
| **成本** | 手续费 | 手续费+资金费率 |
| **AI决策复杂度** | 低（只问买不买） | 高（问杠杆、保证金、何时平仓） |

### 币安API层面的差异

```
【现货API】
GET  /api/v3/account                  → 现货余额
POST /api/v3/order                    → 下单（BUY/SELL）

【期货API】
GET  /fapi/v2/account                 → 期货权益、保证金
GET  /fapi/v2/positionRisk            → 单个持仓详情
POST /fapi/v1/leverage                → 设置杠杆倍数
POST /fapi/v1/positionSide/dual       → 启用双向仓位（重要！）
POST /fapi/v1/order                   → 下单（LONG/SHORT）
                                         需要额外参数：
                                         - positionSide: LONG|SHORT
                                         - timeInForce
                                         - reduceOnly (平仓时必须设)
GET  /fapi/v1/openOrders              → 持仓订单
DELETE /fapi/v1/order                 → 撤销订单
```

---

## 合约能力需求分析

### 如果要支持合约交易，AI系统需要理解什么

#### 决策维度扩展

```
【现货决策】(简单)
"我应该买这个币吗？"
→ BUY / SELL / HOLD

【合约决策】(复杂)
1. "我应该开多还是开空？"
   → LONG / SHORT / HOLD / CLOSE_EXISTING

2. "用多少倍杠杆？"
   → 1x / 2x / 3x / 5x / 10x
   → 需要根据风险承受度和保证金充足度计算

3. "仓位大小应该是多少？"
   → 基于杠杆、保证金、波动率
   → 计算: 开仓名义价值 = 现货开仓数量 × 杠杆倍数

4. "保证金安全边际是多少？"
   → 当前保证金 / 所需保证金 = 安全系数
   → < 1.25x → 不能开新仓
   → < 1.05x → 必须立即平仓

5. "什么时候平仓？"
   → 时间止盈 (持仓超过N小时)
   → 价格止盈 (盈利达到5%)
   → 风险止损 (亏损达到2%)
   → 保证金告急 (安全系数 < 1.5x)
```

#### AI需要掌握的约束条件

```python
# 开仓约束
可开仓的充要条件：
  - 当前保证金 >= 所需保证金 × 安全系数(1.5)
  - 当前持仓数 <= 最大持仓数(比如10个)
  - 单仓风险 <= 总资金的5%
  - 总开仓风险 <= 总资金的20%

# 平仓约束
必须平仓的条件：
  - 保证金率 <= 5% (清液风险)
  - 浮亏达到止损
  - 持仓时间超过设定值

# 杠杆约束
  - 最大倍数 <= 10x (保守起见，不用125x)
  - 根据波动率调整 (高波动率 → 低倍数)
  - 不能持续加杠杆 (防止赌徒心理)
```

---

## 系统优化设计方案

本部分从五个维度展开系统升级方案。

### 维度1：决策模型的升级

#### 当前架构（不适合合约）

```json
{
  "action": "BUY",
  "symbol": "BTCUSDT",
  "quantity": 0.1,
  "reason": "...金叉信号"
}
```

**问题**：
- 没有杠杆信息
- 没有风险度量
- 没有平仓逻辑
- 没有保证金约束考虑

#### 升级方案：分离式TradingDecision

```python
class TradingDecision(BaseModel):
    """统一的交易决策格式"""

    # 基础信息
    decision_type: Literal["SPOT", "FUTURES"]  # 交易类型
    symbol: str                                 # BTCUSDT
    confidence: float                           # 0-1, LLM信心度
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    reason: str                                 # 决策理由

    # 现货特定
    if decision_type == "SPOT":
        action: Literal["BUY", "SELL", "HOLD"]
        quantity: float

    # 期货特定
    elif decision_type == "FUTURES":
        action: Literal["OPEN_LONG", "OPEN_SHORT", "CLOSE", "HOLD"]

        # 开仓时
        if action in ["OPEN_LONG", "OPEN_SHORT"]:
            leverage: int                    # 建议杠杆(1-10)
            position_quantity: float         # 开仓数量
            required_margin: float           # 预计需要保证金
            safety_margin_ratio: float       # 预计安全系数

        # 平仓时
        elif action == "CLOSE":
            reason: Literal[
                "TAKE_PROFIT",              # 止盈
                "STOP_LOSS",                # 止损
                "MARGIN_WARNING",           # 保证金告急
                "POSITION_FULL",            # 头寸已满
                "REBALANCE"                 # 重新配置
            ]

        # 可选的止损止盈
        stop_loss_price: Optional[float]
        take_profit_price: Optional[float]
        max_holding_hours: Optional[float]
```

#### LLM Prompt示例

```markdown
## 合约决策指南

### 情况1：市场看多，BTC价格在支撑位反弹
当前状态：
  - 可用保证金：$5000
  - 推荐杠杆：2x（保守）
  - 开仓数量：2.5 BTC等值（$50,000）
  - 所需保证金：$2,500
  - 安全系数：$5000 / $2500 = 2.0 ✅ (>1.5为安全)

你应该输出：
{
  "action": "OPEN_LONG",
  "leverage": 2,
  "position_quantity": 2.5,
  "required_margin": 2500,
  "safety_margin_ratio": 2.0,
  "reason": "BTC在20000-22000支撑位反弹，成交量温和..."
}

### 情况2：已开仓，持仓盈利>3%
检查：
  - 当前保证金充足吗？
  - 技术面还看好吗？

如果风险暴露过高：
  → 触发部分止盈 (平仓50%)
  → 移动止损到成本价+1%

### 情况3：无法开仓（保证金不足）
永远不要：
  ❌ 开仓（会被系统拒绝）
  ❌ 建议追加保证金（超出职责）

应该：
  ✅ 返回HOLD决策
  ✅ 在reason中说明原因
  ✅ 让系统告知用户
```

### 维度2：工具链（Function Calling）的扩展

#### 现货工具集（已有）
```
- discover_opportunity_coins()
- analyze_position_status()
- calculate_position_size()
- analyze_trading_performance()
```

#### 期货新增工具集

```python
# 1. 期货持仓查询工具
async def get_futures_positions() -> Dict:
    """
    获取所有活跃期货持仓和即将触发的风险

    返回: {
        "positions": [{
            "symbol": "BTCUSDT",
            "positionSide": "LONG",
            "quantity": 2.5,
            "entry_price": 45000,
            "mark_price": 46000,
            "unrealized_pnl": 2500,
            "leverage": 2,
            "liquidation_price": 44000,
            "margin_ratio": 0.25,
            "time_held_hours": 4
        }],
        "total_risk": "LOW|MEDIUM|HIGH",
        "urgent_actions": ["..."]
    }
    """

# 2. 杠杆计算器
async def calculate_leverage_recommendation(
    symbol: str,
    market_volatility: float,     # 24h波动率%
    position_type: str,            # LONG / SHORT
    portfolio_risk_budget: float    # 我愿意承受的最大风险$
) -> Dict:
    """
    根据市场波动率和风险承受度推荐杠杆

    逻辑：
      - 波动率 > 5% → 最多2x
      - 波动率 2-5% → 最多3x
      - 波动率 < 2% → 最多5x

    返回: {
        "recommended_leverage": 2,
        "max_safe_leverage": 3,
        "safety_ratio": 0.75,
        "reason": "..."
    }
    """

# 3. 保证金充足性检查
async def check_margin_sufficiency(
    leverage: int,
    position_size: float,
    symbol: str,
    action: str = "open|close|increase"
) -> Dict:
    """
    检查是否有足够保证金执行操作

    返回: {
        "current_margin": 5000,
        "required_margin": 2500,
        "safety_ratio": 2.0,      # > 1.5为安全
        "can_proceed": True,
        "margin_after_action": 2500,
        "warning": None
    }
    """

# 4. 风险评估工具
async def evaluate_position_risk(symbol: str) -> Dict:
    """
    评估现有持仓的风险状况

    返回: {
        "liquidation_risk": "LOW|MEDIUM|HIGH",
        "liquidation_price": 44000,
        "distance_to_liquidation": 0.45,  # 45%的距离
        "time_to_liquidation": "如果继续亏损，还能亏3小时",
        "recommended_actions": [
            "减仓50%以增加安全边际",
            "或者追加保证金$500"
        ]
    }
    """

# 5. 头寸重新平衡
async def rebalance_positions(
    target_risk_pct: float = 0.05   # 目标风险占比
) -> Dict:
    """
    根据当前市场情况和风险预算，提议是否需要重新调整头寸

    返回: {
        "rebalance_needed": True,
        "actions": [
            {"symbol": "BTCUSDT", "action": "reduce_by_50%", "reason": "..."},
            {"symbol": "ETHUSDT", "action": "close", "reason": "保证金不足"}
        ]
    }
    """

# 6. 时间止盈/止损检查
async def check_position_expiry(symbol: str) -> Dict:
    """
    检查是否超过持仓时间限制或达到止盈目标

    返回: {
        "should_close": True,
        "reason": "已持仓4小时，达到设定时间止盈",
        "current_pnl": 2500,
        "pnl_pct": 3.5
    }
    """
```

### 维度3：API执行层的改进

#### 当前TradingTool的限制
```
只支持：
  - place_order(symbol, side=BUY/SELL, quantity)

问题：
  - 没有区分现货/期货
  - 没有杠杆参数
  - 没有positionSide参数
```

#### 升级设计

```python
class TradingTool:

    async def place_spot_order(
        self,
        symbol: str,
        side: OrderSide,  # BUY / SELL
        quantity: float,
        order_type: OrderType = OrderType.MARKET,
        price: Optional[float] = None
    ) -> TradingResult:
        """现货下单（保持兼容）"""
        # 使用 /api/v3/order

    async def open_futures_position(
        self,
        symbol: str,
        position_side: PositionSide,  # LONG / SHORT (新)
        quantity: float,
        leverage: int = 1,  # 新
        order_type: OrderType = OrderType.MARKET,
        price: Optional[float] = None,
        stop_loss: Optional[float] = None,        # 新
        take_profit: Optional[float] = None       # 新
    ) -> TradingResult:
        """期货开仓（新增）"""
        # 1. 设置杠杆: POST /fapi/v1/leverage
        # 2. 开仓: POST /fapi/v1/order with positionSide=LONG/SHORT
        # 3. 设置止损止盈 (如支持)

    async def close_futures_position(
        self,
        symbol: str,
        position_side: PositionSide,  # 平哪一边
        quantity: Optional[float] = None,  # None表示全平
        order_type: OrderType = OrderType.MARKET
    ) -> TradingResult:
        """期货平仓（新增）"""
        # 使用reduceOnly=true标志
        # 避免反向开仓

    async def set_leverage(
        self,
        symbol: str,
        leverage: int,
        margin_type: str = "isolated"  # 逐仓模式
    ) -> bool:
        """调整杠杆倍数（新增）"""

    async def set_position_mode(
        self,
        dual_side: bool = True
    ) -> bool:
        """启用双向头寸模式（新增）"""
        # 允许同时做多和做空
```

### 维度4：风险管理升级

#### 现有风险规则
```
- PositionLossRule: 单仓浮亏 >= 5% → 告警
- MarginSafetyRule: 保证金占比 < 25% → 告警
```

#### 升级方案：分层风险管理

```python
# 第1层：实时清液风险监控
class LiquidationRiskRule:
    """检测清液风险"""

    触发条件：
      - 保证金率 <= 5%（币安清液触发点）

    自动动作：
      1. 向Telegram发送红色告警
      2. 如果还有余额，自动减仓50%
      3. 如果已无法交易，通知用户手动干预

# 第2层：头寸风险积累监控
class PositionAccumulationRule:
    """检测头寸过度集中"""

    检查：
      - 单个持仓 / 总权益 > 30% → 警告
      - 同向持仓总额 / 总权益 > 50% → 严重警告
      - 已开杠杆头寸数 >= 5 → 不允许新开

# 第3层：保证金充足度监控
class MarginAvailabilityRule:
    """防止保证金不足导致无法平仓"""

    可用保证金 / 所有头寸所需保证金:
      - 0.3-1.0  → 警告（不能开新仓）
      - < 0.3    → 严重警告（立即减仓）
      - < 0.05   → 清液危险

# 第4层：资金费率成本监控
class FundingFeeRule:
    """监控期货资金费率成本"""

    当资金费率过高时（>0.1% 8小时）：
      - 向AI建议平仓
      - 或者反向建仓套利

# 第5层：时间风险监控
class TimeRiskRule:
    """防止无限持仓"""

    持仓时间 > 设定值（如72小时）：
      - 发送平仓建议
      - 自动减仓50%（保守设置）
```

### 维度5：数据库和持久化升级

#### 新增表结构

```sql
-- 期货持仓历史表
CREATE TABLE futures_position_history (
    id INTEGER PRIMARY KEY,
    symbol VARCHAR(20),
    position_side VARCHAR(10),  -- LONG / SHORT
    open_price FLOAT,
    close_price FLOAT,
    quantity FLOAT,
    leverage INT,
    open_time DATETIME,
    close_time DATETIME,
    realized_pnl FLOAT,
    reason VARCHAR(200)  -- 平仓原因
);

-- 风险告警历史表
CREATE TABLE risk_alerts (
    id INTEGER PRIMARY KEY,
    alert_type VARCHAR(30),  -- liquidation_risk, margin_warning, etc
    severity VARCHAR(10),    -- LOW, MEDIUM, HIGH, CRITICAL
    symbol VARCHAR(20),
    message TEXT,
    action_taken VARCHAR(100),
    created_at DATETIME,
    resolved_at DATETIME
);

-- 杠杆历史表
CREATE TABLE leverage_history (
    id INTEGER PRIMARY KEY,
    symbol VARCHAR(20),
    old_leverage INT,
    new_leverage INT,
    reason VARCHAR(100),
    changed_at DATETIME
);
```

---

## 实施路线图

### 分阶段实施策略（推荐）

#### Phase 0：准备阶段（1周）
- [ ] 添加FuturesPositionSide枚举和数据结构
- [ ] 扩展TradingRequest支持leverage参数
- [ ] 实现margin_type和dual_side的API调用
- [ ] 编写期货API签名验证单元测试

**检查清单**：
- [ ] 所有新枚举类型已定义
- [ ] 币安期货API签名测试通过
- [ ] 本地单元测试覆盖率 > 80%

#### Phase 1：只读模式（1周）
- [ ] 实现所有"只读"工具（get_futures_positions, evaluate_position_risk等）
- [ ] 不修改LLM决策，只让AI"看到"期货数据
- [ ] 测试工具准确性
- [ ] 观察LLM是否自动提出期货相关建议

**检查清单**：
- [ ] 6个只读工具均可调用
- [ ] 返回数据与币安API一致
- [ ] 无额外权限要求

#### Phase 2：决策模型升级（2周）
- [ ] 创建TradingDecision新数据结构（支持spot/futures分离）
- [ ] 编写期货特定的LLM Prompt
- [ ] 实现"杠杆推荐计算"工具
- [ ] 测试LLM生成的期货决策质量

**检查清单**：
- [ ] LLM能输出正确的OPEN_LONG/OPEN_SHORT/CLOSE决策
- [ ] 杠杆推荐与波动率相关性正确
- [ ] 模拟测试100个决策，成功率 > 90%

#### Phase 3：执行层实现（2周）
- [ ] 实现open_futures_position()
- [ ] 实现close_futures_position()
- [ ] 实现set_leverage()
- [ ] 每个函数都先在DRY_RUN模式测试

**检查清单**：
- [ ] 所有方法在DRY_RUN模式下工作
- [ ] 参数验证完整（范围、精度）
- [ ] 错误处理和日志完善

#### Phase 4：风险管理升级（2周）
- [ ] 实现所有5层新风险规则
- [ ] 集成到RiskEngine
- [ ] 测试各种风险场景（假设保证金耗尽等）

**检查清单**：
- [ ] 清液风险检测准确
- [ ] 保证金监控实时更新
- [ ] 自动减仓逻辑正确

#### Phase 5：监控告警升级（1周）
- [ ] 更新Telegram通知格式
- [ ] 添加期货特定的指标显示
- [ ] 实现实时保证金监控推送

**检查清单**：
- [ ] Telegram通知包含杠杆、保证金等信息
- [ ] 告警信息清晰易懂
- [ ] 推送延迟 < 5秒

#### Phase 6：E2E测试与生产部署（1周）
- [ ] 在测试网使用真实币安账户
- [ ] 模拟各种市场条件
- [ ] 逐步切换到实盘（从小额开始）

**检查清单**：
- [ ] 测试网交易成功率 > 99%
- [ ] 实盘$100小额测试无误
- [ ] 监控和告警系统正常

### 总体时间表

```
Week 1    : Phase 0 (准备)
Week 2    : Phase 1 (只读)
Week 3-4  : Phase 2 (决策模型)
Week 5-6  : Phase 3 (执行层) + Phase 4 (风控)
Week 7    : Phase 5 (告警) + Phase 6 (部署)
Week 8    : 生产稳定运行

总计：8周，1个fulltime工程师
```

---

## 关键架构决策

### 决策 #1：统一的交易决策格式 vs 分离设计

| 方案 | 优点 | 缺点 |
|------|------|------|
| **统一** | 使用同一个JSON格式 | 字段会很复杂，现货端可能困惑 |
| **分离** | 各自清晰明了 | 需要Orchestrator中做复杂的if-else |
| **推荐** | ✅ 分离（DecisionType区分） | LLM更清楚自己在做什么 |

### 决策 #2：谁来决定杠杆倍数

| 选项 | 说明 |
|------|------|
| A. LLM直接输出 | ❌ 太危险，LLM可能不理解后果 |
| B. 由工具自动计算 | ✅ 推荐。LLM只说"开多"，工具根据波动率推荐杠杆 |
| C. 固定杠杆 | ⚠️ 不灵活，但最安全 |

### 决策 #3：保证金不足时的行为

| 场景 | 行为 | 备注 |
|------|------|------|
| AI想开仓但保证金不足 | 拒绝这个决策 | 返回警告，不执行 |
| 已有头寸，保证金被蚕食 | 自动告警+自动减仓50% | 防止清液 |
| 保证金接近清液线 | 强制平仓（严格模式） | 保护本金 |

### 决策 #4：止损止盈的实现方式

```
选项A: 直接用币安的条件单功能
  - 优点：币安帮忙管理，系统宕机也有保护
  - 缺点：币安费用，不够灵活

选项B: 自己在RiskEngine中监控
  - 优点：完全可控，可以灵活调整
  - 缺点：如果系统宕机，需要手动处理

推荐: 混合方案
  - 首选：用币安条件单（安全）
  - 备选：系统中也监控一遍（双保险）
```

---

## 技术债务与成本评估

### 代码改动范围估算

```
文件修改/创建清单：

【必修改】
✏️  src/lacopro/agent/enhanced_llm_reasoner.py
    - 添加期货决策Prompt (~200行)
    - 修改决策解析逻辑 (~100行)

✏️  src/lacopro/tools/trading_tool.py
    - 添加期货开仓/平仓方法 (~400行)
    - 添加leverage设置 (~50行)

✏️  src/lacopro/agent/tools_registry.py
    - 注册6个新工具 (~50行)

【新建】
✨ src/lacopro/services/futures_tools.py
    - 期货特定工具集合 (~600行)

✨ src/lacopro/services/margin_calculator.py
    - 杠杆和保证金计算 (~300行)

✨ src/lacopro/risk/futures_rules.py
    - 5层期货风险规则 (~500行)

【修改】
✏️  src/lacopro/risk/engine.py
    - 集成新风险规则 (~100行)

✏️  src/lacopro/agent/orchestrator.py
    - 处理期货决策 (~200行)

✏️  src/lacopro/notifications/telegram_formatter.py
    - 期货通知格式 (~150行)

总代码量: ~2500-3000行新增或修改
```

### 测试覆盖需求

```
单元测试:
  ✓ 杠杆计算逻辑
  ✓ 保证金充足性检查
  ✓ 清液风险计算
  ✓ API签名生成
  ✓ 风险规则评估

  预计：200+ 测试用例

集成测试:
  ✓ LLM→决策→执行全链路
  ✓ 风险规则触发
  ✓ 保证金监控
  ✓ 多头寸并发管理

  预计：50+ 集成测试

灰度测试:
  ✓ 测试网真实交易（$100以内）
  ✓ 小额实盘验证
  ✓ 各种市场条件（涨/跌/震荡）

  预计：2周时间
```

---

## 核心设计原则

### 1. 极简至上 🎯

```
初期不支持的复杂功能：
  ❌ 交叉保证金（只用逐仓）
  ❌ 多币种对冲
  ❌ 自动杠杆倍增
  ❌ 期货期权混合

先聚焦：单一杠杆头寸管理
```

### 2. 安全优先 🛡️

```
设计哲学：
  - 保证金不足 → 拒绝操作，不强行开仓
  - 风险过高 → 自动告警和减仓
  - LLM决策 → 系统强制验证，可以否决
  - 人类在环 → Telegram告警让用户知情
```

### 3. 可观测性 📊

```
每个关键决策都记录：
  - 为什么开仓（杠杆、风险预算）
  - 何时何因平仓（止盈、止损、风险）
  - 保证金历史和清液风险
  - LLM决策过程（Function Calling）
```

### 4. 渐进式部署 📈

```
不一步到位，而是：
  Week 1-2: 只读工具，让LLM看到数据
  Week 3-4: LLM可以输出期货决策
  Week 5-6: 系统执行期货操作
  Week 7-8: 全功能稳定运行

每一步都可以快速回滚
```

---

## 预期收益 vs 风险

### 预期收益

```
📈 如果成功：
  - 可以用2-5倍杠杆放大收益
  - 相同$资金，能参与更多交易对
  - 可以做空获利（熊市保护）
  - 更灵活的风险管理

示例（假设BTC从40k涨到50k）：
  现货: $100 → $125 (+$25)
  2x杠杆: $100保证金 → $225 (+$125)
  比例: 5倍收益放大
```

### 核心风险

```
⚠️ 如果失败：
  风险1: 清液损失 (最坏情况亏50%)
  风险2: 资金费率成本侵蚀
  风险3: LLM决策错误被放大
  风险4: 系统BUG导致爆仓

缓解措施：
  ✅ 严格的保证金监控（最小安全系数1.5）
  ✅ 自动风险规则（不依赖LLM）
  ✅ 小额灰度部署（先$100测试）
  ✅ 人工审核关键决策
```

---

## 推荐行动方案

### 立即行动（当周）

1. **架构评审会议**
   - 团队讨论设计文档
   - 确认是否启动项目
   - 分配开发资源

2. **环境准备**
   - 准备测试网币安账户
   - 设置开发分支
   - 创建技术任务卡

### 短期（1-2周）

3. **Phase 0 & 1 实施**
   - 完成准备阶段
   - 实现只读工具
   - 验证工具准确性

### 中期（3-6周）

4. **Phase 2-4 实施**
   - 决策模型升级
   - 执行层实现
   - 风险管理完善

### 长期（7-8周）

5. **Phase 5-6 部署**
   - 告警系统优化
   - 灰度测试上线
   - 生产环境稳定

---

## 附录

### 与现有系统的兼容性

**✅ 完全向后兼容**

```
现货交易：
  - 现有逻辑不变
  - 只是多了一个if分支

现有工具：
  - discover_opportunity_coins: 仍然工作
  - analyze_trading_performance: 仍然工作
  - calculate_position_size: 可复用（增加杠杆参数）

风险管理：
  - 现有规则保留
  - 期货规则是新增，不覆盖

数据库：
  - 增加新表，不修改现有表
```

### 参考资源

- [币安期货API文档](https://binance-docs.github.io/apidocs/futures/cn/)
- [期货清液风险计算](https://www.binance.com/zh-CN/support/faq/c-10)
- [杠杆交易最佳实践](https://www.binance.com/zh-CN/support/faq/d-12)

---

**文档结束**
*这是一份架构设计方案，不包含具体实施代码。实施前请充分讨论和评审。*
