# 股票多智能体 AI 盯盘分析系统

基于 **TradingAgents** 多 Agent 架构思想，面向 A 股打造的**只做分析、不做交易**的多角色智能体盯盘系统。
通过 6 个分工协作的 AI 智能体，完成行情采集、基本面分析、技术分析、博弈推演、总控风控汇总与记忆复盘深度学习，并自动生成结构化 Markdown 分析报告。

> ⚠️ **重要声明**：本系统**仅输出分析报告，不包含任何自动下单/交易功能**（国内券商不开放个人自动交易接口）。所有输出均为 AI 推演，仅供学习研究，不构成任何投资建议。

---

## 1. 系统架构（6 个 Agent）

| Agent | 角色 | 职责 |
|-------|------|------|
| Agent-1 | 行情解析 | 清洗整理原始行情数据，输出客观事实，不做涨跌预测 |
| Agent-2 | 基本面分析 | 财报、PE/PB、破净、解禁减持；区分周期股/高股息蓝筹/亏损题材股 |
| Agent-3 | 技术分析 | 趋势、成交量、筹码、支撑压力；评估做T可行性（振幅≥3%才可做T） |
| Agent-4 | 博弈推演 | 博弈论视角（囚徒困境、锚定效应等）推演多方力量，不脑补主力意图 |
| Agent-5 | 总控风控汇总 | 整合前 4 个 Agent 输出，风险优先，输出结构化报告与置信度(0-100) |
| Agent-6 | 记忆复盘学习 | 对比历史报告与后续真实行情，提炼经验摘要存入 sqlite 记忆库，供下一轮迭代优化 |

**数据流**：`akshare 行情采集 → Agent-1 → Agent-2 → Agent-3 → Agent-4 → Agent-5 汇总报告 → 保存磁盘+记忆库 → Agent-6 复盘沉淀`

---

## 2. 目录结构

```
stock_ai_monitor/
├── agent_prompt/          # 6个agent的system提示词文本
├── data_fetch/            # akshare数据采集（行情/基本面/北向资金）
├── agents/                # 6个智能体调度、LLM调用逻辑
├── memory_review/         # sqlite记忆库、复盘逻辑
├── output_report/         # 生成的markdown分析报告目录
├── config.yaml            # 配置：股票池、api、轮询间隔
├── .env                   # api_key等密钥
├── main.py                # 项目入口主程序（定时循环调度）
├── requirements.txt       # 依赖清单
└── readme.md              # 本说明
```

---

## 3. 安装步骤

### 3.1 环境要求
- Python 3.10+
- 国内可访问的网络（akshare 数据源、大模型 API）

### 3.2 安装依赖
```bash
cd stock_ai_monitor
pip install -r requirements.txt
```

---

## 4. 配置修改

### 4.1 配置 API 密钥（.env）
复制 `.env` 并填入密钥：
```bash
# .env
OPENAI_API_KEY=sk-你的真实密钥
OPENAI_BASE_URL=https://api.deepseek.com/v1
MODEL_NAME=deepseek-chat
```

### 4.2 切换国内大模型服务商
国内大模型多为 **openai 兼容接口**，只需修改 `config.yaml` 的 `llm` 段与 `.env` 即可：

| 服务商 | base_url | model_name 示例 |
|--------|----------|-----------------|
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| 字节豆包(Volcengine) | `https://ark.cn-beijing.volces.com/api/v3` | 你的接入点ID(ep-xxx) |
| 智谱 GLM | `https://open.bigmodel.cn/api/paas/v4` | `glm-4` |
| 通义千问 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |

> 推荐在 `config.yaml` 修改 `base_url` 与 `model_name`，`.env` 中的 `OPENAI_BASE_URL`/`MODEL_NAME` 优先级更高（会覆盖 config）。

### 4.3 修改监控股票池
编辑 `config.yaml` 的 `monitor.stock_pool`：
```yaml
monitor:
  poll_interval: 600        # 轮询间隔（秒），默认600=10分钟，勿小于300
  stock_pool:
    - code: "600519"
      name: "贵州茅台"
    - code: "000858"
      name: "五粮液"
```

### 4.4 其他参数
- `llm.temperature`：固定 0.3，降低幻觉
- `llm.max_tokens`：固定 2048
- `database.max_memory_recall`：每次注入的经验条数（默认5，避免token爆炸）
- `data_source.hist_days`：历史K线根数（默认120）

---

## 5. 启动运行

```bash
cd stock_ai_monitor
python main.py
```

启动后：
- 每 10 分钟（默认）对股票池内每只股票执行一轮完整多 Agent 分析；
- 报告在**控制台打印**，同时保存为 `output_report/代码_名称_时间戳.md`；
- 分析报告与经验摘要写入 `memory_review/stock_memory.db`（sqlite）。

---

## 6. 报告格式

```
【标的概况】
【现状总结】
【潜在利好】
【重大风险提示】
【关键价格区间：支撑位 / 压力位】
【情景推演：乐观、中性、悲观三种情景，写明各自触发条件】
【参考操作提示：仓位建议、做T可行性评估】
【置信度：XX分】
【风险免责声明】
```

---

## 7. 数据与调度说明

- **数据源**：全部使用免费的 `akshare` 接口（实时行情、历史K线、估值指标、公司信息、北向资金），分钟级更新，**禁止高频请求**；
- **轮询保护**：默认 10 分钟/轮，`poll_interval` 低于 300 秒会被强制设为 300 秒；
- **异常容错**：LLM 调用失败、akshare 网络异常均被捕获并打印日志，程序不崩溃，等待下一轮重试；
- **记忆迭代**：Agent-6 每轮复盘历史报告与最新行情，把经验摘要写入 sqlite，下一轮自动注入各 Agent，实现"越用越准"的迭代优化。

---

## 8. 风险免责声明

本系统所有输出均为 **AI 推演分析**，仅用于学习研究，**不构成任何投资建议**。股市风险极高，请独立做出决策，投资损益自负。
本系统不进行任何自动下单与交易操作。