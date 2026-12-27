# 数据索引

[调度实验档案与复跑说明](../LAB_RESEARCH.md) · [主实验派发明细](dispatch-1024.jsonl.gz) · [配对结果](paired-1024.csv) · [压力测试](paired-8192.csv)。调度实验基于 JSPLIB，历史 MAST 轨迹单独保存。

## MAST-Data 公开运行样本

Swarmlab 接入了 *Why Do Multi-Agent LLM Systems Fail?*（Mert Cemri 等，NeurIPS 2025 Datasets and Benchmarks Track）作者公开的九条基准运行。它们是人工挑选的界面示例。来源为 [MAST 官方日志](https://github.com/multi-agent-systems-failure-taxonomy/MAST/tree/a70542e541b2104ef8fcd785778179e173fb8d70/traces)。[论文](https://proceedings.neurips.cc/paper_files/paper/2025/hash/b1041e52d3be19f0a9bc491657488e4a-Abstract-Datasets_and_Benchmarks_Track.html) · [MAST-Data 数据卡（CC BY 4.0）](https://huggingface.co/datasets/mcemri/MAST-Data)

| 来源 | 样本 | 页面中的数据 |
| --- | --- | --- |
| ChatDev / ProgramDev | 2048、BudgetTracker、CandyCrush | 角色开始讨论、用量回执、讨论小结、测试报告和交付记录，使用原始秒级时间戳 |
| Magentic-One / GAIA | 三条 Level 1 运行 | 控制台角色消息及最终答案标记，使用原文件顺序 |
| AG2 / 数学推理 | 三条带人工标注的运行 | 消息序号、角色、数据原有的答题正确性和原始人工标注 |

时间跨度从 ChatDev 首个日志头计至最后一条已提取记录。角色计数在 ChatDev 代表讨论启动记录，在另两个框架代表可识别的角色消息。它无法直接用于跨框架衡量各角色的工作量或通信量。Token 只汇总输入与输出相加能与原始合计对上的独立回执。Magentic-One 和 AG2 的示例按顺序显示，时长和 Token 保持未知。AG2 的翻译保留了英文原标签，人工标注以运行粒度展示。样本不足以估计框架失败率。

[mast-sample.json](mast-sample.json) 是元数据投影，包含角色、记录类型、日志时间或顺序、用量与标注。每条轨迹附固定版本、原始路径和 SHA-256。每个事件带行号或数组索引。报告中不嵌入任务正文、模型回复、工具参数、附件或运行环境路径。

## 生成报告

从 Swarmlab 根目录执行。命令读取已投影的样本并生成可离线打开的页面。

```powershell
python -B -m swarmlab report --mast datasets/mast-sample.json -o mast-report.html
```

生成混合报告时，在命令中加入 `examples/demo.jsonl` 等仪表化样例文件。为复现公开样本，可按 [mast-sources.json](mast-sources.json) 的每条 `revision` 和 `path` 从作者仓库下载原始日志，并保存到对应 `filename`。运行 `python -B -m swarmlab.mast datasets/mast-sources.json -o mast-rebuilt.json`。投影器会核对每份原始文件的 Git blob 摘要。
