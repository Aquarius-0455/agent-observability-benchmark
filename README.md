# Agent Observability Benchmark

面向 AI Agent 的黑盒可观测性测试项目，重点验证 OpenTelemetry Trace 在
Langfuse 中的结构、状态、关联字段、故障降级和隐私保护。

当前适配器：

- PinguAI：Chat、Tool Calling、多轮、并发、取消、Worker 和异常链路。

博客：

- [从“任务完成”到可验证：PinguAI 的 OpenTelemetry + Langfuse Agent Trace 实战](docs/langfuse-trace-blog.md)

## 为什么单独建仓库

```text
PinguAI
= 被测 Agent 系统
= 只保留通用埋点能力

agent-observability-benchmark
= Trace 测试数据、断言、Mock、报告和回归门禁
```

这样测试工程不会污染业务仓库，也能继续扩展其他 Agent 和 Trace 后端。

## 测试范围

- Trace 是否成功进入 Langfuse。
- 一次执行是否只有一个 Root Span。
- Chat、Generation 和 Tool Call 的父子关系。
- Worker、Tool 和业务 Job ID 关联。
- 多轮会话是否共享 `sessionId`，但使用不同 `traceId`。
- 并发请求是否不会串 Trace。
- 用户取消是否记为 WARNING。
- Agent 和 Tool 异常是否记为 ERROR。
- 敏感字段是否在导出前完成脱敏。
- Langfuse/OTLP 故障是否不会影响业务。

## 安装

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

## 无 Key 的本地 Trace 验收

项目自带 OTLP Mock，不访问 Langfuse Cloud。

要求本地已经安装并构建了接入 OpenTelemetry 的 PinguAI：

```powershell
python scripts\run_mock_acceptance.py `
  --pinguai-root C:\Users\limin.cao\Desktop\PinguAI\PinguAI
```

输出：

```text
reports/mock/latest.json
reports/mock/latest.md
reports/mock/otlp-records.jsonl
```

它会检查：

- OTLP HTTP 路径。
- gzip 压缩。
- Authorization Header。
- Langfuse ingestion version。
- Root Agent、Generation 和 Tool Span。
- 单一 traceId 和父子关系。
- 敏感字段脱敏。

## 运行单元测试

```powershell
python -m pytest -m "not live"
```

## Langfuse Cloud 查询

复制 `.env.example` 为 `.env`，在本地填写：

```text
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

`.env` 已被 Git 忽略。不要提交模型或 Langfuse Key。

查询一条 Trace 的 Observation：

```powershell
python scripts\query_cloud_trace.py `
  --trace-id YOUR_TRACE_ID
```

## Pytest

```powershell
python -m pytest -m mock
```

Live 测试需要本地 PinguAI、数据库和模型配置：

```powershell
python -m pytest -m live
```

## 目录

```text
agent-observability-benchmark/
├── adapters/               # PinguAI 和 Langfuse 客户端
├── config/                 # 阈值和配置
├── datasets/               # Trace 场景与预期
├── docs/                   # 博客和截图
├── integrations/pinguai/   # PinguAI 接入说明
├── mock/                   # OTLP Mock Collector
├── scorers/                # Trace 结构与隐私断言
├── scripts/                # 验收入口
├── tests/                  # Pytest
└── reports/                # 本地报告，不提交
```

## 当前边界

- 当前公开测试以合成数据为主。
- Langfuse Cloud 免费计划存在 usage 和数据访问期限制。
- 真实模型 429、500、长超时和高并发需要单独执行 Live 测试。
- Trace 断言通过不能代替业务正确性测试。

