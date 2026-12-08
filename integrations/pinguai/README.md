# PinguAI Integration

本目录说明 PinguAI 需要提供的最小可观测性能力。测试仓库不会复制整个
PinguAI 业务代码。

## PinguAI 侧要求

被测 PinguAI 应包含：

```text
server/src/instrumentation.ts
server/src/observability.ts
server/src/trace-redaction.ts
server/scripts/tracing-smoke.mjs
server/scripts/tracing-error-smoke.mjs
```

并完成以下接入：

- 启动入口加载 OpenTelemetry SDK。
- Chat 使用 `PinguAI Chat Turn` 作为 Agent 根 Observation。
- Worker 使用 `PinguAI Worker Run` 作为 Agent 根 Observation。
- `streamText` 开启 `experimental_telemetry`。
- 传播 userId、sessionId、runId 和 threadId。
- 取消映射为 WARNING。
- 异常映射为 ERROR。
- 导出前完成双层脱敏。
- Exporter 故障不影响 PinguAI 业务。

## 环境变量

```text
TRACING_ENABLED=true
TRACING_RECORD_IO=true
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
TRACING_ENVIRONMENT=development
TRACING_RELEASE=pinguai-trace-test
```

## 测试约定

本仓库通过以下公开行为测试 PinguAI：

- `POST /api/chat/messages`
- `GET /api/chat/stream`
- `POST /api/chat/stop`
- `POST /api/sessions/new`
- Worker 的数据库任务表和 Langfuse Trace 关联字段

测试只依赖公开接口和数据库终态，不导入 PinguAI 内部 TypeScript 模块。

## 当前版本

PinguAI OpenTelemetry/Langfuse 接入提交：

```text
e7d0b7bb5fd08ca069d5e0aeb3b5d917f7995f5b
```

测试报告应同时记录：

```text
PinguAI commit
Langfuse JS SDK version
OpenTelemetry SDK version
Langfuse Cloud 或自托管版本
```

