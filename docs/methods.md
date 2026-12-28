# Research notes · 采集与统计口径

[English overview](../README.md) · [中文主页](../README.zh-CN.md) · [调度数据字典](../LAB_RESEARCH.md)

## Capture a run

Instrument one process with concurrent workers. Call `ready` when work becomes eligible, before it waits for a worker. Enter `task` inside the actual worker. Supply only aggregate token counts when known. One ID denotes a task, not a unique agent. The example runs without a provider.

```python
from concurrent.futures import ThreadPoolExecutor
from swarmlab.capture import Capture

run = Capture()

def work(key):
    with run.task(key):
        return sum(range(100_000))

with ThreadPoolExecutor(max_workers=4) as pool:
    keys = [run.ready() for _ in range(16)]
    results = list(pool.map(work, keys))

with run.task(run.ready(keys)) as usage:
    total = sum(results)
    usage.tokens(0, 0)  # Known zero for local arithmetic

run.export("out-capture.json")
```

Open **My runs** and choose the new file in slot A. Load another capture into B for comparison. Each graph divides its own elapsed time into 80 equal intervals. For each interval the average waiting count is total overlap with ready-to-start intervals divided by the interval length. The running count uses start-to-end intervals. Both graphs use one vertical scale. Durations in the CSV are microseconds relative to first readiness. Absolute differences require the same row count and parent sets per task ID. This test cannot verify task identity, matched inputs or execution conditions. Token totals are omitted when coverage is incomplete. Refresh clears both slots. Click **Task CSV** for raw timings. The recorder excludes prompts, replies, names, exceptions and credentials. Counts and relative timings can still be sensitive. Keep private captures outside source control. The import remains in the current tab until cleared or reloaded.

The format is `[1, rows]`. Each row is `[parent_ids, ready_us, start_us, end_us, failed, input_tokens, output_tokens]`. Row index is the zero-based ID. A missing token pair is `null, null`. Failure means an exception escaped the task block. Parent tasks must already have ended. The recorder accepts up to 32,768 tasks, 262,144 edges and 30 days. The browser also caps file size at 8 MiB.

- Queue p95 is the nearest-rank 95th percentile of start minus ready. It includes instrumentation and scheduler overhead.
- Peak counts simultaneous half-open service intervals. Elapsed time spans the earliest readiness to the last finish. Mean concurrency divides summed service by elapsed time.
- The longest service path sums observed service on the longest declared precedence chain. It omits queues, release delays and undeclared dependencies. Validation checks consistency, not completeness or authenticity.

中文使用方法：在任务进入队列前调用 `ready`，将 `task` 放在实际执行函数里。导出到新文件，在「我的运行」导入。两图分别按自身历时等分为 80 段，各段累计任务与该段的重叠时长，再除以段长，得到平均等待数与执行数。时序表以最早就绪时刻为零点，单位为微秒。任务数和逐任务的前驱集合相等时才计算差值。该检查无法确认任务语义、输入或机器环境一致。一次任务对应一个编号。缺失用量留空。排队 P95 采用最近秩，服务路径只累加已声明依赖上的执行时长。跨进程、跨主机时钟和自动抓取生产日志均不在当前范围内。

## Dispatch sandbox

Each solver node has a verified solution fixed by its inputs and seed. A ready heap ranks nodes by weighted remaining path minus weighted evaluation work plus weighted out-degree, each divided by its graph maximum (minimum divisor one). Ties use readiness wave then ID. FIFO has all weights zero. A full wave of up to the worker count is selected before observing outcomes. If it would exceed the budget, stop. Reordering depends only on known graph features. The counterfactual uses no random exploration, wall-clock estimates or new model responses.

The upper plot is for the selected pair. CSV includes source ID, case, seed, weights, evaluations and the best committed makespan. Gap is 100 × (makespan − optimum) / optimum. The source ID uses the evidence ZIP hash when available, otherwise the plan digest. Keep the original archive with exports. Tuning on a displayed example is exploratory. Evaluate a chosen rule on held-out cases and seeds before claiming improvement. The frozen runner still executes the original two policies.

## Measured comparison

The seed panel uses both original measured arms at the displayed budget across **all** fixed cases in the archive. It does not test the replay weights. For each seed, average 100 × (critical-path makespan − FIFO makespan) / optimum equally across cases. Drop the whole seed if either arm lacks a committed solution in any case. Report complete and available seed counts. Incompleteness may be informative.

For independent identically distributed seed blocks the two-sided exact sign test uses twice the lower binomial tail at the smaller sign count with probability 1/2, capped at 1. It tests sign balance conditional on nonzero differences. All ties give no p-value. For the median interval retain ties, sort n complete values and choose the largest zero-based k with twice the Binomial(n, 1/2) CDF at k ≤ 0.05. Endpoints are positions k and n−1−k. With fewer than six observations no such finite central interval exists. Seeds chosen by hand do not establish random sampling. These exploratory diagnostics do not adjust for multiple budgets or benchmark selection.

中文解读：上图只推算当前算例和种子。下方检验使用原始两种实测策略，按种子聚合全部固定算例，先算相对最优值的差，再等权平均。负值有利于长路径优先。任一算例缺一条结果就剔除该种子。符号检验排除零差，中位数区间保留零差。切换预算或反复试权重后只作探索性解读，不能据此宣称策略普遍更优。

## Reproduce and test

Run at the repository root. Python 3.12 with an isolated environment is recommended. The report validator needs the dependencies in `requirements.txt`. For the full test suite, `requirements-test.txt` also installs the LangGraph and OpenTelemetry integrations. The browser checks additionally use Node, Playwright and a local Chrome executable specified by `CHROME_BIN`.

```sh
python -m pip install -r requirements-test.txt
python -B -m pytest -q tests -p no:cacheprovider
node tests/research.cjs --unit
python -B -m swarmlab.studio --snapshot
node tests/research.cjs
node tests/studio.cjs
node tests/lab_reader.cjs LAB.html
node tests/mast_reader.cjs Swarmlab.html
```

The snapshot command rewrites the two studio pages. Archives pin solver source bytes and retain older internal schema and version labels. Keep line endings intact. [Study protocol](../STUDIO.md) · [Scale simulation](../SCALE_RESEARCH.md) · [Data sources](../datasets/README.md).
