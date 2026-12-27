# Swarmlab 0.2 设计依据与取舍

## 从单次失败回到决策现场

[TraceDance 论文 v2](https://arxiv.org/abs/2609.33295v2) 与[演示](https://zhishanq.github.io/TraceDance/)区分了完成任务与过程行为，先按规则检索候选，再由模型确认。它还在具体决策点截断历史，依据行为准则检验下一次响应。查阅时[项目 README](https://github.com/ZhishanQ/TraceDance#code-availability) 说明核心代码仍在内部审查，本次没有使用其内部实现。

Swarmlab 对现有契约可支持的部分做了本地实现。[review.py](swarmlab/review.py) 记录触发事件、规则和可核实的关联事件，[report.js](swarmlab/report.js) 显示人工复核问题，区分接近触发时刻的记录与后续证据。前序窗口最多三条，有任务时限定同一任务，仅纳入可计时且严格更早的事件。同一时刻的模型失败可按任务和尝试编号关联。没有记录的调用正文不能恢复，不支持模型续写、自动评分或训练集构造。候选按规则顺序展示，顺序不代表严重度。

| 候选 | 可检查的事实 | 不能推断 |
|---|---|---|
| 重试 | 旧尝试、重试、技术完成、同一尝试的模型失败 | 重试提高了质量或一定浪费 |
| 排队 | 配对的入队与退出时间 | 换调度策略能省下相同时长 |
| 模型调用失败 | 同次失败没有关联重试时单列 | 服务端一定收到了请求 |
| 用量缺失 | 缺少输入或输出 Token 计数 | 费用为零 |
| 交接缺失 | 发送至处理或接收时间未知，或缺确认 | 接收者没有工作 |
| 决策缺失 | 日志的候选集覆盖不完整 | 某个动作最优 |
| 验收缺失 | 完成运行缺少明确的运行级通过或失败判定 | 某个子任务通过即整体通过 |

## 图表为什么分开

- [Jaeger 时间线容器](https://github.com/jaegertracing/jaeger-ui/blob/main/packages/jaeger-ui/src/components/TracePage/TraceTimelineViewer/index.tsx)和[区间组件](https://github.com/jaegertracing/jaeger-ui/blob/main/packages/jaeger-ui/src/components/TracePage/TraceTimelineViewer/SpanBar.tsx)将搜索匹配、隐藏记录、区间和详情分开处理。Swarmlab 点选时间条时保留其他任务，以高亮和右侧抽屉显示证据。时间重叠时同一任务分行。
- [Grafana TraceView](https://github.com/grafana/grafana/blob/main/public/app/features/explore/TraceView/TraceView.tsx)处理搜索过滤与目标记录的可见性。Swarmlab 跳转证据时清空旧查询，保留事件编号集合，点击“退出证据筛选”恢复全表。切换运行会重置窗口和筛选。
- [Langfuse Agent Graphs](https://langfuse.com/docs/observability/features/agent-graphs)介绍了聚合与展开视图。Swarmlab 只用声明的完成到开始依赖绘制任务图，单独用交接事件连接角色。时间顺序不创建依赖。含环、跨层长边、重复边、端点不完整、超过 45 节点或 80 条边时回退为可查证列表。这是展示限制，不删记录。

## 复核数值

活动时间按全部活动区间的并集计算。并发曲线按实例计数，相同实例重叠区间只计一次，同一时刻先合并变化再计算。曲线面积等于按实例累计工作时间。任务环图先在每个任务内取活动并集，再按任务求和。如果同一任务内多个实例并行，两种合计可能不同。等待独立取并集，可能与活动重叠。没有可计时区间时用“未知”。

默认示例第 5 至 7 秒有两个实例在活动。因此 11 秒活动对应 13 秒累计工作。第 3 至 5 秒 B 在排队而 C 在工作。不得用 14 秒减去 3 秒推断优化后的工期。各图依据 [metrics.py](swarmlab/metrics.py) 和 [charts.js](swarmlab/charts.js)，[回归测试](tests/test_review.py) 核对关键数值。
