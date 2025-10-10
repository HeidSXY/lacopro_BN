# API 密钥与配置信息

**⚠️ 重要提示**：本文档记录API配置说明和使用方式，真实密钥存储在 `config/.env` 文件中，切勿外泄。

---

## 🤖 LLM 服务提供商

### 1. 云雾AI (Yunwu AI) - 主要LLM服务商

**服务类型**: OpenAI兼容接口
**API Base**: `https://yunwu.ai`
**接口格式**: `/v1/chat/completions`
**认证方式**: Bearer Token

**可用模型列表**:
- ✅ **gpt-5-2025-08-07** (主要模型) - 最新GPT-5模型，综合性能最强
- ✅ **o3** (次要模型) - OpenAI推理模型，适合复杂决策
- ✅ **gpt-4o** - GPT-4优化版本，平衡性能和成本
- ✅ **claude-sonnet-4-20250514** - Anthropic Claude最新版本
- ✅ **gemini-2.5-pro-preview-06-05** - Google Gemini 2.5 Pro
- ✅ **qwen3-235b-a22b-think** - 阿里通义千问3

**环境变量**:
```bash
YUNWU_API_BASE=https://yunwu.ai
YUNWU_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
YUNWU_PRIMARY_MODEL=gpt-5-2025-08-07
YUNWU_SECONDARY_MODEL=o3
YUNWU_DEFAULT_MODELS="gpt-5-2025-08-07,o3,gpt-4o,claude-sonnet-4-20250514,gemini-2.5-pro-preview-06-05,qwen3-235b-a22b-think"
```

**测试状态**: ✅ 已验证（2025-10-01）
- 响应速度: < 3秒
- Token计费: 正常
- JSON输出: 稳定

**使用场景**:
- 主要决策引擎（gpt-5-2025-08-07）
- 复杂推理场景（o3）
- 多模型投票验证

---

### 2. 豆包AI (Doubao AI) - 备选LLM服务商

**服务类型**: 火山引擎AI服务
**API Base**: `https://ark.cn-beijing.volces.com/api/v3`
**接口格式**: `/chat/completions`
**认证方式**: Bearer Token

**可用模型**:
- ✅ **doubao-seed-1-6-250615** (默认模型) - 豆包种子模型

**环境变量**:
```bash
DOUBAO_API_BASE=https://ark.cn-beijing.volces.com/api/v3
DOUBAO_API_KEY=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
DOUBAO_DEFAULT_MODEL=doubao-seed-1-6-250615
```

**测试状态**: ✅ 已验证（2025-10-01）
- 响应速度: < 3秒
- Token计费: 正常
- 中文理解: 优秀

**使用场景**:
- 云雾AI不可用时的备选
- 中文场景优化
- 成本优化选择

---

## 💰 交易所API

### 1. 币安 (Binance) - 主要交易所

**服务类型**: 加密货币现货/合约交易
**API文档**: https://binance-docs.github.io/apidocs/spot/cn/
**认证方式**: API Key + Secret (HMAC-SHA256签名)

**API权限**:
- ✅ 读取账户信息
- ✅ 读取订单信息
- ✅ 现货交易
- ✅ 合约交易
- ⚠️ **需要IP白名单**

**环境变量**:
```bash
BINANCE_API_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
BINANCE_SECRET_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

**安全配置**:
- ⚠️ **IP白名单**: 必须配置服务器IP才能交易
- ⚠️ **API权限**: 仅启用必要权限，禁用提现
- ⚠️ **资金限制**: 建议初期仅投入小额测试资金（100-200 USDT）
- ⚠️ **双重验证**: 建议启用Google Authenticator

**测试环境**:
- 本地测试: ❌ 无法测试（IP未在白名单）
- 服务器测试: ✅ 可用（8.138.220.235已加白名单）

**API端点**:
- 现货API: `https://api.binance.com`
- 合约API: `https://fapi.binance.com`
- Testnet: `https://testnet.binance.vision` (如果需要)

---

## 📊 市场情报

### 1. TokensInsight - 加密货币数据服务

**服务类型**: 市场数据、情报、研究报告
**API文档**: https://tokensinsight.com/api
**认证方式**: API Key

**环境变量**:
```bash
TOKENSINSIGHT_API_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

**使用场景**:
- ResearchTool 数据源
- 新闻和舆情分析
- 市场趋势研究

**测试状态**: ⚠️ 未验证（暂未使用）

---

## 📢 通知服务

### 1. Telegram Bot - 实时告警通知

**服务类型**: 消息推送
**API文档**: https://core.telegram.org/bots/api
**认证方式**: Bot Token

**环境变量**:
```bash
TELEGRAM_BOT_TOKEN=xxxxxxxxxx:xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TELEGRAM_CHAT_ID=xxxxxxxxxx
```

**测试状态**: ✅ 已验证（风险告警已接入）

**使用场景**:
- 风险告警实时推送
- 交易执行通知
- 系统状态监控
- 重要事件提醒

---

## 🔐 安全最佳实践

### 密钥管理
1. ✅ 所有密钥存储在 `config/.env`，不纳入版本控制
2. ✅ 使用 `.gitignore` 防止意外提交
3. ✅ 服务器环境变量独立管理
4. ⚠️ 定期轮换API密钥（建议每季度）
5. ⚠️ 监控API使用量和异常调用

### 权限控制
1. ✅ 最小权限原则：只授予必要的API权限
2. ✅ 币安API禁用提现功能
3. ✅ IP白名单严格限制
4. ⚠️ 设置每日交易限额
5. ⚠️ 启用双重验证

### 资金安全
1. ⚠️ 初期测试使用小额资金（100-200 USDT）
2. ⚠️ 验证策略盈利性后逐步增加
3. ⚠️ 设置止损上限（单日最大亏损）
4. ⚠️ 分散资金，不要全部投入单一策略
5. ⚠️ 定期提取利润到冷钱包

---

## 📝 配置文件位置

**主配置文件**: `/Users/Apple/Documents/Cur/jul/LacoBN/lacopro/src/lacopro/config/.env`

**配置加载**: `src/lacopro/config/settings.py`

**服务器配置**:
- 主服务器: `8.222.49.26` (已废弃的微服务)
- LacoPro服务器: `8.138.220.235` (当前使用)

---

## 🧪 API测试

**测试脚本**: `scripts/test_llm_apis.py`

**运行测试**:
```bash
cd /Users/Apple/Documents/Cur/jul/LacoBN/lacopro
python3 scripts/test_llm_apis.py
```

**最后测试时间**: 2025-10-01
**测试结果**:
- ✅ 云雾AI: 正常
- ✅ 豆包AI: 正常
- ✅ Telegram: 正常
- ⚠️ 币安API: 需要服务器环境测试

---

## 📞 技术支持

**云雾AI**:
- 文档: https://yunwu.ai/docs
- 支持: support@yunwu.ai

**豆包AI**:
- 文档: https://www.volcengine.com/docs/82379
- 控制台: https://console.volcengine.com/ark

**币安**:
- API文档: https://binance-docs.github.io/apidocs/spot/cn/
- 支持: https://www.binance.com/zh-CN/support

---

**最后更新**: 2025-10-01
**维护者**: LacoPro Team
