# 从“任务完成”到可验证：PinguAI 的 OpenTelemetry + Langfuse Agent Trace 实战

> 一个 Agent 回复“任务完成”，并不能证明任务真的完成了。
>
> 本文记录一次面向 AI Agent 的可观测性测试：给 PinguAI 接入
> OpenTelemetry 和 Langfuse，验证 Chat、模型调用、Tool Call、Worker、
> 取消和异常能否形成一条可查询、可断言、可脱敏的 Trace。

## 项目地址

- 被测 Agent 系统：<https://github.com/Aquarius-0455/PinguAI>
- Trace 测试与复现工程：<https://github.com/Aquarius-0455/agent-observability-benchmark>

本文使用的测试脚本、场景数据、脱敏截图和报告生成方式均已整理到
`agent-observability-benchmark`。读者不需要访问本文作者自己的 Langfuse
项目，按仓库说明即可复现同类 Trace 验收。

## 为什么最终回答不够

普通聊天和 Agent 都可能返回同一句话：

```text
任务已完成。
```

但背后的过程完全不同：

- 模型没有调用工具，直接声称完成。
- 工具调用成功，但模型解析错了结果。
- 工具参数不正确。
- 模型调用了错误工具。
- Worker 实际失败，聊天 Agent 仍然告诉用户成功。
- 请求很慢，但不知道时间花在模型、数据库还是工具。
- 用户取消后，任务仍在后台继续执行。

传统接口测试只能确认：

```text
HTTP 200
```

它不能回答：

```text
Agent 为什么这么做？
中间调用了什么？
工具参数是什么？
最终状态和回复是否一致？
```

这正是 Trace 要解决的问题。

## Langfuse 和 OpenTelemetry 分别做什么

两者不是竞争关系。

```text
OpenTelemetry = 采集和传输标准
Langfuse      = 存储、分析和可视化平台
```

一次 Agent 请求是一条 Trace：

```text
traceId
```

请求中的每个步骤是一条 Span 或 Observation：

```text
HTTP 请求
Agent 轮次
模型调用
Tool Call
Tool Result
最终回复
```

Langfuse 会把这些 Span 组织成调用树，并记录：

- 输入和输出。
- 模型名称。
- Tool 名称和参数。
- 开始时间、结束时间和耗时。
- Token 和成本。
- 用户、会话和自定义 metadata。
- 成功、取消和错误状态。

## 本次系统架构

被测系统是 PinguAI：

```text
React Web
    ↓
Fastify API
    ↓
Vercel AI SDK Agent Loop
    ├── 模型调用
    ├── 内置 Tool
    ├── MCP
    ├── Memory
    └── 后台 Worker
```

接入后：

```text
PinguAI
    ↓ OpenTelemetry
    ↓ OTLP/HTTP + gzip
Langfuse Cloud
```

本文使用 Langfuse Cloud 做验证，但没有把项目账号、API Key、数据库连接
或真实工作区数据写进测试结论。

## 接入点一：Agent 根 Span

每次 Chat 请求会创建一个根 Observation：

```text
PinguAI Chat Turn
```

根 Span 写入：

```text
userId
sessionId
runId
threadId
modelTier
environment
release
```

实现上使用 Langfuse 的 `startActiveObservation`，并在其中设置当前
Trace 的上下文：

```ts
await startActiveObservation(
  'PinguAI Chat Turn',
  async (span) => {
    span.update({
      input,
      metadata,
      version,
      environment,
    })

    await propagateAttributes({
      userId,
      sessionId: threadId,
      traceName: 'PinguAI Chat Turn',
      metadata,
      tags: ['pinguai', 'chat'],
    }, async () => {
      // Agent Loop
    })
  },
  { asType: 'agent' },
)
```

它的作用不只是“打一个名字”，而是建立一个活动的 OpenTelemetry 上下文，
让里面创建的模型和工具 Span 自动成为它的子节点。

## 接入点二：Vercel AI SDK Telemetry

PinguAI 当前的 Agent Loop 使用 Vercel AI SDK 4。

对 `streamText` 开启：

```ts
experimental_telemetry: {
  isEnabled: true,
  functionId: 'pinguai.chat.streamText',
  metadata: {
    runId,
    threadId,
    userId,
    model,
  },
}
```

AI SDK 会自动产生：

- `ai.streamText`
- `ai.streamText.doStream`
- `ai.toolCall`

实际进入 Langfuse 后的结构是：

```text
PinguAI Chat Turn                         AGENT
└── pinguai.chat.streamText:ai.streamText SPAN
    ├── ai.streamText.doStream             GENERATION
    ├── workspace_files                    TOOL
    └── ai.streamText.doStream             GENERATION
```

这段结构很重要：

- 模型调用是 Generation。
- `workspace_files` 是 Tool。
- 两次模型调用和一次工具调用属于同一条 Trace。
- 工具执行前后各发生了一次模型生成。

这说明 Agent 不是“一次模型请求”，而是“模型决定调用工具，读取结果，
再继续生成”的循环。

![PinguAI Agent、模型和 Tool Call 的 Langfuse Trace](https://raw.githubusercontent.com/Aquarius-0455/agent-observability-benchmark/main/docs/images/langfuse-chat-tool.png)

> 使用合成数据验证 Agent → Generation → Tool 的父子关系；输入中的测试
> Key 已被脱敏为 `***`。

## 接入点三：后台 Worker

PinguAI 的 Worker 和前台 Chat 使用不同的执行链路。

Worker 根 Span：

```text
PinguAI Worker Run
```

验证成功的一次 Worker Trace 包含 7 个 Observation：

```text
PinguAI Worker Run                              AGENT
└── pinguai.worker.streamText:ai.streamText     SPAN
    ├── ai.streamText.doStream                   GENERATION
    ├── workspace_files                          TOOL
    ├── ai.streamText.doStream                   GENERATION
    ├── job_report                               TOOL
    └── ai.streamText.doStream                   GENERATION
```

关联属性包括：

```text
jobId
runId
threadId
trigger
tier
canWrite
userId
```

因此一个后台任务可以同时从两侧追溯：

```text
数据库 agent_job_run
    ↔
Langfuse Trace
```

![PinguAI Worker Agent、模型调用和 Tool Call 的 Langfuse Trace](https://raw.githubusercontent.com/Aquarius-0455/agent-observability-benchmark/main/docs/images/langfuse-worker-success.png)

> Worker Trace 展示三次模型调用阶段、`workspace_files`、`job_report`
> 以及最终的 `COMPLETED / DONE` 状态。

## 接入点四：双层脱敏

只有 SDK 自带的 mask 还不够。

第一次测试中发现：

- 普通 Span 属性已经脱敏。
- 通过 `propagateAttributes` 传播到子 Span 的 trace metadata
  仍可能保留原始测试值。

最终采用双层脱敏：

```text
PinguAI 应用层先脱敏
    ↓
LangfuseSpanProcessor 再脱敏
    ↓
OTLP 外发
```

测试中使用合成敏感值：

```text
api_key=TRACE_MASK_TEST_VALUE
postgresql://trace_user:TRACE_MASK_TEST_VALUE@db.example/test
```

验证结果：

- Langfuse 接收数据中不存在原始测试值。
- 敏感值被替换成 `***`。
- 根 Span、子 Span 和 trace metadata 都完成脱敏。

## 测试矩阵

本次不是只截一张成功 Trace，而是覆盖了 14 类场景。

| 测试场景 | 核心断言 | 结果 |
|---|---|---|
| Tracing 未配置 | Agent 正常运行，自动 no-op | 通过 |
| 本地 OTLP Mock | 路径、gzip、Authorization、v4 Header | 通过 |
| Langfuse Cloud 入库 | Public API 能查到 Observation | 通过 |
| 普通 Chat | Agent → streamText → Generation | 通过 |
| Tool Calling | 存在 TOOL Span，父子关系正确 | 通过 |
| 多轮会话 | 同 sessionId，不同 traceId，上下文连续 | 通过 |
| 并发请求 | 两个请求 traceId 不同，数据不串 | 通过 |
| Chat 取消 | SSE aborted，Span WARNING | 通过 |
| Worker 成功 | Agent、Generation、Tool、job_report 完整 | 通过 |
| Worker 取消 | Job CANCELLED，Span WARNING | 通过 |
| Agent 异常 | Agent 和 Tool 均为 ERROR | 通过 |
| 敏感数据 | 原始 Key 和密码不进入 Trace | 通过 |
| OTLP 服务不可用 | Agent 仍成功，进程退出码为 0 | 通过 |
| TypeScript 构建 | 类型检查和构建通过 | 通过 |

## 实测结果一：工具调用

要求 Agent 调用：

```text
workspace_files
```

SSE 事件中观察到：

```text
tool-call
tool-result
```

Langfuse 中对应 Trace 包含：

```text
5 个 Observation
├── 1 个 AGENT
├── 1 个 SPAN
├── 2 个 GENERATION
└── 1 个 TOOL
```

这比只看最终回答多回答了几个问题：

- Agent 是否真的调用工具？
- 调用的是哪个工具？
- 工具调用发生在第几次模型生成之后？
- 工具结果返回后，模型是否继续生成？
- 整个自动循环用了多长时间？

## 实测结果二：多轮会话

同一个 thread 连续发送两条消息：

```text
记住测试代号 TRACE_MULTI_42。
刚才的测试代号是什么？
```

结果：

- 第二次正确返回 `TRACE_MULTI_42`。
- Langfuse 中生成了两条独立 Trace。
- 两条 Trace 的 `traceId` 不同。
- 两条 Trace 使用同一个 `sessionId`。

这说明：

```text
traceId  → 一次执行
sessionId → 一段连续会话
```

不能把整个多轮会话强行塞进一个 Trace，也不能丢失会话关联。

## 实测结果三：并发请求

同时发起两个 Chat：

```text
TRACE_CONCURRENT_A
TRACE_CONCURRENT_B
```

结果：

- 两个请求都正确返回自己的内容。
- 生成两个不同的 `traceId`。
- 模型 Span 和 Tool Span 没有交叉。
- 用户与会话属性分别正确。

这部分主要验证异步上下文没有串线。

在 Node.js 中，并发场景不能只靠全局变量传递当前 Trace。必须使用
OpenTelemetry Context 和 AsyncLocalStorage 一类的上下文传播机制。

## 实测结果四：取消

Chat 请求在模型生成期间调用停止接口。

SSE 返回：

```text
outcome = aborted
```

Langfuse 根 Span：

```text
level = WARNING
statusMessage = Chat generation aborted by user
```

Worker 取消同样：

```text
level = WARNING
statusMessage = Worker execution cancelled
```

为什么不是 ERROR？

```text
用户主动取消不等于系统故障。
```

因此状态映射应区分：

```text
成功 → DEFAULT
取消 → WARNING
异常 → ERROR
```

第一次测试时 Worker 取消曾被标成 ERROR，因为底层流会以 Abort 异常结束。
如果不对取消原因做判断，所有用户取消都会被误报成系统故障。

![Langfuse 中被用户取消的 PinguAI Chat Trace](https://raw.githubusercontent.com/Aquarius-0455/agent-observability-benchmark/main/docs/images/langfuse-cancelled.png)

> 这张 Trace 只有根 Agent Span，是因为请求在模型产生子 Span 之前就被
> 取消；`WARNING` 和 `outcome=aborted` 表明这是正常取消，不是系统故障。

## 实测结果五：异常链路

通过合成异常验证状态映射：

```text
PinguAI Error Smoke             AGENT   ERROR
└── Synthetic Failing Tool     TOOL    ERROR
```

记录内容：

```text
Agent statusMessage: SYNTHETIC_AGENT_ERROR
Tool statusMessage:  SYNTHETIC_TOOL_ERROR
```

这说明错误不会只停留在普通日志里，而是能定位到具体 Observation。

![Langfuse 中 Agent 与 Tool 均为 ERROR 的异常 Trace](https://raw.githubusercontent.com/Aquarius-0455/agent-observability-benchmark/main/docs/images/langfuse-error.png)

> 根 Agent 和子 Tool 都标记为 ERROR，并记录具体的合成错误信息。

## 实测结果六：可观测性故障

把 OTLP 地址指向不可连接端口：

```text
http://127.0.0.1:9
```

结果：

- Agent 任务仍成功完成。
- 输出正常返回。
- 只记录 Tracing flush 警告。
- 进程退出码仍为 `0`。

测试中发现过一个真实问题：

> Agent 成功完成后，Langfuse flush 失败会让进程以错误码退出。

修复原则：

```text
可观测性故障不能导致业务失败。
```

## 一个 Trace 应该断言什么

这次测试最终形成了一组 Trace 断言：

```text
一次执行只能有一个正确 Root Span
所有模型和工具 Span 属于同一个 traceId
Tool Call 和 Tool Result 能正确关联
userId/sessionId 可以查询
runId/jobId 可以关联业务数据
成功、取消、错误状态正确
输入输出符合记录策略
敏感字段已经脱敏
Exporter 故障不影响 Agent
```

这类测试不是 UI 截图测试，也不是普通日志检查，而是 Agent 可观测性契约。

## 配图清单

截图统一放在：

```text
docs/images/
├── langfuse-chat-tool.png
├── langfuse-worker-success.png
├── langfuse-cancelled.png
└── langfuse-error.png
```

截图时只保留 Trace 树、状态、耗时和必要的 metadata，不展示项目设置、
账号信息、API Key、真实用户数据或真实工作区文件内容。

## 局限

本次还没有覆盖：

- 真实模型供应商 429、500 和网络断开。
- 30 分钟 Worker 整体超时。
- 多用户、跨租户和权限隔离。
- 高并发和长时间 Soak。
- Worker 执行中被强制重启后的恢复。
- Langfuse Cloud 套餐限流和长期保留。

PinguAI 当前仍是固定 `default_user` 的单用户模式，因此还不能证明真正的
多租户 Trace 隔离。

## 如何复现

先准备 PinguAI 和测试仓库：

```powershell
git clone https://github.com/Aquarius-0455/PinguAI.git
git clone https://github.com/Aquarius-0455/agent-observability-benchmark.git

cd PinguAI
npm --prefix server install
npm --prefix server run typecheck
npm --prefix server run build
```

在 `server/.env` 中配置 Langfuse：

```text
TRACING_ENABLED=true
TRACING_RECORD_IO=true
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
TRACING_ENVIRONMENT=development
TRACING_RELEASE=pinguai-trace-test
```

在另一个终端准备测试仓库：

```powershell
cd agent-observability-benchmark
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

先运行不需要 Key 的本地 OTLP Mock 验收：

```powershell
python scripts\run_mock_acceptance.py `
  --pinguai-root <PinguAI项目目录>
```

运行单元测试：

```powershell
python -m pytest -m "not live"
```

如果已经配置 Langfuse Cloud 和 PinguAI 数据库/模型，启动 PinguAI：

```powershell
npm --prefix server run start
```

然后执行 Live Trace 测试：

```powershell
$env:PINGUAI_BASE_URL="http://127.0.0.1:3001"
python -m pytest -m live
```

测试结束应停止后端，并确认端口没有残留：

```powershell
Get-NetTCPConnection -LocalPort 3001 -State Listen
```

## 结论

接入 Langfuse 之后，PinguAI 的一次 Agent 请求不再只是：

```text
用户输入 → 最终回复
```

而是一条可验证的执行链：

```text
用户输入
→ Agent 根 Span
→ 模型 Generation
→ Tool Call
→ Tool Result
→ 继续生成
→ 最终状态
```

这次实践最重要的结论不是“接上了 Langfuse”，而是：

> **可观测性不是附属日志，而是 Agent 测试的断言依据。**

能看见调用链、能关联业务状态、能区分成功与取消、能保护敏感数据，
才说明这套 Trace 真正可以被测试和信任。
