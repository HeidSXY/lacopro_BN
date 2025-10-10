# LacoPro 分析员模式使用指南

## 📊 概述

**分析员模式**是LacoPro交易系统的AI驱动市场分析功能，专注于深度市场洞察而非交易执行。

### 核心特性

- 🤖 **AI Agent驱动** - 基于豆包AI的深度分析决策系统
- 📈 **多维度数据** - 整合币安市场数据 + TokensInsight新闻/评级
- 🔍 **币种深度调研** - 针对单个币种的全方位分析
- 📊 **市场整体分析** - 综合市场趋势和情绪判断
- 💡 **智能洞察** - AI生成风险评估和机会识别

## 🏗️ 系统架构

```
┌──────────────────────────────────────────────┐
│           AnalystAgent (AI决策中枢)            │
│         基于豆包AI进行深度分析推理             │
└──────────────┬───────────────────────────────┘
               │
      ┌────────┴────────┐
      │                 │
┌─────▼─────┐    ┌─────▼──────┐
│ CoinResearcher │  MarketAnalyzer │
│ 币种调研工具   │  市场分析引擎   │
└─────┬──────┘    └─────┬──────┘
      │                 │
      ├─────────────────┴─────────────────┐
      │                                   │
┌─────▼──────┐  ┌───────────┐  ┌─────────▼────┐
│ Binance API │  │ TokenInsight │  │ BriefFormatter │
│ 市场数据    │  │ 新闻/评级  │  │ Telegram格式化 │
└────────────┘  └───────────┘  └──────────────┘
```

## 📦 核心模块

### 1. CoinResearcher - 币种深度调研工具

**文件**: `src/lacopro/analysis/coin_researcher.py`

**功能**:
- 📊 获取市场指标（价格、成交量、24h涨跌幅）
- 📰 TokensInsight新闻抓取
- ⭐ TokensInsight评级查询
- 🔧 技术面总结生成

**数据结构**:
```python
@dataclass
class CoinResearch:
    symbol: str                    # 交易对
    timestamp: datetime            # 时间戳
    market_metrics: MarketMetrics  # 市场指标
    rating: Optional[CoinRating]   # 评级（可选）
    recent_news: List[NewsItem]    # 最新新闻
    technical_summary: Dict        # 技术面总结
```

**使用示例**:
```python
from lacopro.analysis import CoinResearcher
from lacopro.config.settings import get_settings

settings = get_settings()
researcher = CoinResearcher(settings)

# 深度调研BTCUSDT
research = await researcher.research_coin(
    symbol="BTCUSDT",
    include_news=True,
    news_limit=5
)

print(f"价格: ${research.market_metrics.price}")
print(f"24h涨跌: {research.market_metrics.price_change_24h}%")
print(f"新闻数量: {len(research.recent_news)}")
print(f"评级: {research.rating.rating_grade if research.rating else '无'}")
```

### 2. AnalystAgent - AI分析决策中枢

**文件**: `src/lacopro/analysis/analyst_agent.py`

**功能**:
- 🤖 调用豆包AI进行深度分析推理
- 📝 生成币种深度分析报告
- 📊 生成市场整体分析报告
- 🔗 整合多源数据进行AI决策

**核心方法**:

#### `analyze_coin_deeply()` - 币种深度分析
```python
agent = AnalystAgent(settings)

# 分析单个币种
report = await agent.analyze_coin_deeply(
    symbol="BTCUSDT",
    include_news=True
)

# 报告内容包括:
# - 趋势分析 (trend_analysis)
# - 风险评估 (risk_assessment)
# - 机会识别 (opportunity_identification)
# - 整体评估 (overall_assessment)
# - 建议 (recommendation: 看多/看空/观望)
# - 置信度 (confidence_level: 高/中/低)
```

#### `analyze_market_comprehensively()` - 市场整体分析
```python
# 分析市场 + 重点币种
report = await agent.analyze_market_comprehensively(
    top_n=5,  # 涨跌幅榜单TOP 5
    featured_coins=["BTCUSDT", "ETHUSDT"]  # 重点分析币种
)

# 报告内容包括:
# - 市场趋势预测 (market_trend_prediction)
# - 风险因素列表 (risk_factors)
# - 机会识别列表 (opportunities)
# - 重点币种报告 (featured_coin_reports)
# - 市场展望 (market_outlook)
# - 交易建议 (trading_suggestions)
```

### 3. BriefFormatter - 简报格式化器

**文件**: `src/lacopro/analysis/brief_formatter.py`

**功能**:
- 📱 格式化为Telegram消息
- 🎨 结构化、美观的展示
- 📊 支持Agent分析报告格式化

**格式化方法**:

```python
from lacopro.analysis import BriefFormatter

# Agent分析报告格式化
telegram_message = BriefFormatter.format_agent_market_brief(market_report)

# 发送到Telegram
# (需要集成Telegram Bot API)
```

## 📋 输出示例

### Agent市场分析简报

```
📊 **AI分析员市场简报** 📊

━━━━━━━━━━━━━━━━━━━━
⏰ **报告时间**
2025-10-10 09:55 UTC

━━━━━━━━━━━━━━━━━━━━
🎯 **市场概况**
市场整体偏多，上涨235个，下跌178个

━━━━━━━━━━━━━━━━━━━━
🤖 **AI深度分析**

**📈 趋势预测**
基于当前市场数据，预测未来1-3天市场将继续保持上涨趋势...

**⚠️ 风险因素**
1. 全球宏观经济不确定性增加
2. 主要市场接近前期高点，可能面临抛压
3. 部分山寨币涨幅过大，存在回调风险

**💡 机会识别**
1. BTC突破关键阻力位，可能开启新一轮上涨
2. ETH ETF资金持续流入，带来增量资金

━━━━━━━━━━━━━━━━━━━━
🔍 **重点币种深度分析**

🟢 **BTCUSDT** - 看多
• 价格: $58,234.56, 24h涨跌: +2.34%
• 评级: A 评级
• 新闻: 3条相关新闻
• 置信度: 中

━━━━━━━━━━━━━━━━━━━━
🔮 **市场展望**
当前加密货币市场整体呈现积极态势...

💼 **交易建议**
1. 核心仓位：建议保持50-60% BTC+ETH配置
2. 风险控制：严格设置止损...

━━━━━━━━━━━━━━━━━━━━
🤖 **AI分析员模式** | LacoPro Analyst Agent
💡 本报告由AI深度分析生成，仅供参考，不构成投资建议
```

## 🔧 配置要求

### 环境变量

在`.env`文件中添加：

```bash
# TokenInsight API (可选)
TOKENINSIGHT_API_KEY=your_tokeninsight_api_key

# 豆包AI配置（必需）
DOUBAO_API_BASE=https://ark.cn-beijing.volces.com/api/v3
DOUBAO_API_KEY=your_doubao_api_key
DOUBAO_DEFAULT_MODEL=doubao-seed-1-6-250615
```

### 获取TokenInsight API Key

1. 访问 https://tokeninsight.com
2. 注册账号并登录
3. 前往 API 管理页面
4. 申请免费API Key（60次/分钟限制）

> **注意**: TokenInsight API是可选的。如果未配置，系统会跳过新闻和评级功能，仅使用币安API的市场数据。

## 🚀 使用流程

### 快速开始

```python
import asyncio
from lacopro.config.settings import get_settings
from lacopro.analysis import AnalystAgent, BriefFormatter

async def generate_market_brief():
    """生成市场分析简报"""

    settings = get_settings()
    agent = AnalystAgent(settings)

    try:
        # 1. 生成市场分析（包含BTC和ETH深度分析）
        report = await agent.analyze_market_comprehensively(
            top_n=5,
            featured_coins=["BTCUSDT", "ETHUSDT"]
        )

        # 2. 格式化为Telegram消息
        message = BriefFormatter.format_agent_market_brief(report)

        # 3. 发送到Telegram（需要集成Telegram Bot）
        print(message)

        return report

    finally:
        await agent.close()

# 运行
asyncio.run(generate_market_brief())
```

### 高级用法

#### 1. 只分析币种，不分析市场

```python
agent = AnalystAgent(settings)

# 单独分析BTC
btc_report = await agent.analyze_coin_deeply("BTCUSDT", include_news=True)

print(f"建议: {btc_report.recommendation}")
print(f"置信度: {btc_report.confidence_level}")
print(f"分析: {btc_report.overall_assessment}")
```

#### 2. 批量分析多个币种

```python
symbols = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]
reports = []

for symbol in symbols:
    try:
        report = await agent.analyze_coin_deeply(symbol)
        reports.append(report)
    except Exception as e:
        print(f"分析{symbol}失败: {e}")

# 筛选看多的币种
bullish_coins = [r for r in reports if r.recommendation == "看多"]
print(f"看多币种: {[r.symbol for r in bullish_coins]}")
```

#### 3. 定时生成简报

```python
import schedule
import time

def job():
    """定时任务：每4小时生成一次市场简报"""
    asyncio.run(generate_market_brief())

# 每天9点、13点、17点、21点生成简报
schedule.every().day.at("09:00").do(job)
schedule.every().day.at("13:00").do(job)
schedule.every().day.at("17:00").do(job)
schedule.every().day.at("21:00").do(job)

while True:
    schedule.run_pending()
    time.sleep(60)
```

## 🧪 测试

### 运行测试脚本

```bash
# 格式化功能测试（无需网络）
python3 /tmp/test_analyst_simple.py

# 完整功能测试（需要网络和API密钥）
python3 /tmp/test_analyst_agent.py
```

### 测试覆盖

- ✅ 币种深度分析流程
- ✅ 市场整体分析流程
- ✅ TokenInsight API集成
- ✅ 豆包AI调用和推理
- ✅ 报告格式化和Telegram输出
- ✅ 错误处理和降级机制

## 📊 数据源

### 币安API
- **端点**: `https://api.binance.com/api/v3/ticker/24hr`
- **数据**: 24小时价格变动、成交量、最高/最低价
- **限制**: 无需API密钥，1200次/分钟限制
- **覆盖**: 428个USDT交易对

### TokenInsight API
- **端点**: `https://api.tokeninsight.com/api/v1/`
- **数据**: 新闻、研究报告、币种评级
- **限制**: 需要API密钥，60-300次/分钟
- **覆盖**: 主流币种和项目

### 豆包AI
- **模型**: `doubao-seed-1-6-250615`
- **用途**: 深度分析推理、趋势预测、风险评估
- **温度**: 0.7（平衡创造性和准确性）
- **最大Token**: 1500

## ⚠️ 注意事项

### 1. API调用限制

- 币安API: 控制频率避免触发限流
- TokenInsight: 免费层60次/分钟，建议缓存结果
- 豆包AI: 单次调用约2-5秒，合理安排调用频率

### 2. 错误处理

系统内置多层降级机制：

```python
# TokenInsight不可用 → 跳过新闻和评级
# 豆包AI超时 → 返回基础数据分析
# 网络异常 → 使用缓存数据（如果有）
```

### 3. 性能优化

- 使用单一`httpx.AsyncClient`实例
- 合理设置超时时间（30-60秒）
- 考虑使用Redis缓存分析结果

### 4. 安全建议

- **不要**将API密钥硬编码在代码中
- **不要**将`.env`文件提交到版本控制
- **定期轮换**API密钥
- **监控**API使用量和费用

## 🔮 未来扩展

### 计划功能

1. **社交媒体情绪分析** - 集成Twitter/Reddit数据
2. **链上数据分析** - 大户地址监控、资金流向
3. **技术指标扩展** - MACD、BOLL、KDJ等
4. **多时间周期分析** - 1小时、4小时、日线级别
5. **自动化报告推送** - 定时发送到Telegram群组
6. **历史回测** - 验证分析准确性

### 贡献指南

欢迎提交PR改进分析员模式！

**建议方向**:
- 新的数据源集成
- AI分析提示词优化
- 报告格式改进
- 性能优化
- 错误处理增强

## 📞 支持

遇到问题？

1. 查看日志: `journalctl -u lacopro-trading -f`
2. 检查配置: `.env`文件中的API密钥
3. 运行测试: `/tmp/test_analyst_simple.py`
4. 提交Issue: GitHub Issues

---

**最后更新**: 2025-10-10
**版本**: v1.0.0
**维护者**: LacoPro Team
