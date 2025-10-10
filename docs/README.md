# LacoPro 文档目录

本目录包含 LacoPro AI交易系统的核心文档。

## 📚 核心文档

### 用户指南
- **[TELEGRAM_SETUP.md](TELEGRAM_SETUP.md)** - Telegram Bot 完整配置指南
  - Bot创建和配置
  - 环境变量设置
  - 命令列表和使用方法
  - 故障排查

### 技术文档
- **[architecture.md](architecture.md)** - 系统架构设计
  - 整体架构说明
  - 核心组件介绍
  - 数据流和交互
  - 技术选型

### 开发文档
- **[progress-log.md](progress-log.md)** - 开发进度追踪
  - 按时间记录开发历史
  - 功能实现里程碑
  - 技术改进记录

- **[todo.md](todo.md)** - 待办事项列表
  - 已完成任务
  - 进行中任务
  - 计划任务

## 📁 归档文件

`archive/` 目录包含历史文档和临时报告：

### 实现报告 (`archive/implementation-reports/`)
功能实现的详细技术报告，供参考查阅：
- `MODEL_SWITCHING_SUMMARY.md` - LLM模型切换功能实现
- `PAUSE_RESUME_IMPLEMENTATION.md` - 暂停/恢复功能实现
- `PROJECT_STRUCTURE.md` - 项目结构说明
- `enhanced_llm_agent.md` - 增强LLM Agent技术报告
- `system_integration_report.md` - 系统集成报告
- `tools_capability_report.md` - 工具能力报告

### 功能指南 (`archive/guides/`)
特定功能的使用指南：
- `analyst_mode_guide.md` - 分析师模式使用指南

### 历史文档
- `initial-proposal.md` - 项目初始方案
- `decision-log.md` - 早期决策记录
- `API_KEYS.md` - API密钥管理说明

## 📝 文档维护规范

### 核心文档更新
- **TELEGRAM_SETUP.md**: 新增Telegram命令时更新
- **architecture.md**: 架构重大变更时更新
- **progress-log.md**: 每次重要功能完成时更新
- **todo.md**: 任务状态变化时更新

### 临时文档归档
功能实现报告和临时文档应移至 `archive/` 对应子目录：
- 实现报告 → `archive/implementation-reports/`
- 功能指南 → `archive/guides/`
- 历史文档 → `archive/`

### 文档创建原则
1. **核心文档优先更新**：避免创建重复的新文档
2. **信息集中管理**：相关信息整合到现有文档
3. **及时归档**：临时文档完成后立即归档
4. **保持简洁**：核心文档目录应保持4-6个文件

## 🔗 相关链接

- **项目README**: [../README.md](../README.md)
- **源代码**: [../src/lacopro/](../src/lacopro/)
- **示例代码**: [../examples/](../examples/)
- **测试代码**: [../tests/](../tests/)

---

**文档统计**: 4个核心文档 | 10个归档文档
**最后更新**: 2025-10-10
