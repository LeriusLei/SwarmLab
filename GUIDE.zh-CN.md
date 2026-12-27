# Swarmlab 0.8.0 · 多智能体研究台

**从一行结果追到一次派发。** 打开[研究台的调度对照](RESEARCH.html#study)，选一个算例，再点表格第一列的「算例 / 种子」。[配对实验明细](PAIRED.html#lab?dataset=1&pair=9)展示这次实验的预算、两种策略的实际评估数、等待热图和甘特图。拖动预算滑块可做探索性分析，点击黄色按钮就能恢复协议主预算。

![调度对照与预算内的派发结果](docs/images/overview.png)

双击 [RESEARCH.html](RESEARCH.html) 查看智能体如何提案、交接和选择方案。切换到「调度对照」查看同一批任务在两种派发策略下的逐对表现。全部示例可离线查看。右上角可切换中英界面和浅色、深色主题。实验台与报告会沿用从研究台带入的设置，也可以在各页面切换。实验台及轨迹报告的左上角标识和「← 主页」均可返回研究台。

**自己跑实验**　Windows 双击 [Start-Swarmlab.cmd](Start-Swarmlab.cmd)，进入「新建实验」，先查看预算内可比较的配对数，冻结协议后再执行。可以直接查看每组派发，也可以分别下载筛选结果、全表和可复核的证据包。只需 Python 3.11+，无需调用模型。

[研究台使用说明与复算命令](STUDIO.md) · [真实模型协作记录](TEAM.html) · [跨运行分析报告](datasets/team-report/REPORT.md)

打开「规模实验」切换 128 至 4,096 个提案智能体，比较集中审核、审核池和分组筛选的消息量、排队、截止覆盖及决策遗憾。附有原始事件和可复算协议。另见[规模研究路线与公开资料](SCALE_RESEARCH.md)。

![规模实验中的审核负载与质量](docs/images/scaling.png)

## 新增工具

进入「我的运行」导入一到两份采集文件。升级前请看[实验迁移和恢复](docs/operations.md)。在「调度对照」点击「自定义策略」，调整权重并导出图表。详见[采集与统计口径](docs/methods.md)。

## 大规模调度实验

**研究多智能体调度，直接打开 [LAB.html](LAB.html)。** 在 1,024 与 8,192 个逻辑求解智能体之间切换。拖动候选预算，对照长路径优先与先到先派，点热图追到单个智能体的输入方案、派发概率和工件甘特图。来自本机 4 个进程的可复算实验，无模型调用。见[复跑步骤、数据字典和分析边界](LAB_RESEARCH.md)与[配对结果](datasets/paired-1024.csv)。

## 导出研究证据

将完整实验档案、复算代码、配对 CSV、汇总表和报告打成一个 ZIP。研究者可以用可信的本地 Swarmlab 校验文件，并从包内原始档案重建表格。命令使用 Python 标准库。

```powershell
python -B -m swarmlab.evidence build datasets/study-1024 -o study-evidence.zip
python -B -m swarmlab.evidence verify study-evidence.zip --deep
```

[证据包使用方法与统计口径](LAB_RESEARCH.md#交付可复算的研究证据) · [工程现状、开源参考和验收顺序](RESEARCH_WORKBENCH.md)

## 复核运行与历史轨迹

双击 [Swarmlab.html](Swarmlab.html)。默认打开 **ChatDev · 2048**，来自 NeurIPS 2025 的 MAST 原始运行日志。右上角可切换九条公开轨迹，包含 ChatDev、Magentic-One 和 AG2。点击轨迹圆点、角色或用量回执，可定位原始记录。详见[公开数据来源与生成方式](datasets/README.md)。

报告在本地离线打开，不需要账号、后台服务或 API Key。右上菜单里也有五个仪表化样例，其中 DeepSeek 实测样例使用过真实模型。

## 调度分析

从顶部进入「调度分析」。MAST 轨迹会显示调度证据缺口。切换到「协作与重试」可复算依赖下界、任务时差、就绪到开始和资源排队。点击时间条或诊断行可以查看输入事件。指标定义、采集字段与策略实验方法见[调度研究说明](SCHEDULING_RESEARCH.md)。

## 体验仪表化样例

1. 在右上角选“协作与重试”，查看 5 至 7 秒的并发峰值，点击任务 B 的橙色时间条。点击“查看相关事件”可核对 e27 与 e31，排队共 2 秒。点击“退出证据筛选”恢复全表。
2. 回到运行总览，切换“任务依赖”和“智能体交接”。四条声明依赖中只有一条有明确的角色交接记录。点节点、连线、活动环图或调用行可以查相关事件，按 Esc 关闭。
3. 打开“行为复核”，查看任务 B 的失败、同次尝试的模型错误、重试和技术完成。确认是否保留为回归用例。下方的调度决策展示当时记录的选项和概率。
4. 右上选择 DeepSeek 实测，查看模型用量与整体验收。两个角色共用同一模型，第二次只收到上一步经数字格式校验的结果。其余选项包含两个本地框架试点和一次 DNS 失败记录。
5. 点击“导出复核”下载所有运行的 JSON 索引。仅包含格式版本、运行摘要哈希、规则、事件编号和复核标记。切换运行或语言不影响标记，刷新或关闭页面后不再保留。回到同一份报告的“行为复核”，点击“导入复核”恢复上次导出的索引。报告或标记冲突时整份拒绝导入。分享前检查事件编号。

报告为离线快照。新运行需要重新生成。小于系统计时分辨率的间隔可能显示 0。详见[图表口径、参考项目和规则边界](REFERENCES.md)。

## 自己生成

Windows PowerShell 在本目录执行。使用 Python 3.12 新建虚拟环境，执行 `python -m venv .venv` 和 `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` 即可使用核心报告功能。完整框架环境依赖较多，另见后文。

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -B -m swarmlab analyze examples/demo.jsonl
& $py -B -m swarmlab report --mast datasets/mast-sample.json examples/demo.jsonl examples/deepseek.jsonl examples/langgraph.jsonl examples/openai-agents.jsonl examples/dns-failure.jsonl -o my-review.html
```

默认拒绝覆盖已有文件，重复生成时换一个输出名。每个文件对应同一工作区、项目与运行，最多 20 个文件。只允许已授权且确属合成的样例，独立的 JSONL 文件上限 2 MiB、2000 事件。按 [事件契约](swarmlab/event.schema.json) 校验，拒绝同键冲突、混合运行、额外字段、明显密钥格式和不完整概率。格式检测无法保证匿名，禁止传入含真实会话的文件。报告中保留任务、角色和运行代号，分享前仍需复查。

[适配器](swarmlab/bridge.py) 只处理明确带 marow.1 标记和全量片段的 Phoenix 单运行 REST 导出。输入为 .json，最大 4 MiB，同一 CLI 自动识别。普通第三方 trace 缺少业务钩子时不可用这个入口。不要把私人数据改为合成标志绕过限制。

## 不花模型费的复测

创建虚拟环境后按需执行 `.\.venv\Scripts\python.exe -m pip install -r requirements-pilot.lock`。依赖清单按当前 Windows Python 3.12 生成，其他平台需重新验证。安装依赖需要包源，以下测试不需要模型服务。

```powershell
$py = '.\.venv\Scripts\python.exe'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
& $py -B -m pytest -q tests -p no:cacheprovider
& $py -B -m pilot.compare
& $py -B -m pilot.frameworks graph
& $py -B -m pilot.frameworks sdk
& $py -B -m pilot.benchmark
```

最后一步在本机回环 18766、18767 临时启动单用户 Phoenix，使用 .local 中独立数据库，结束后停止。端口已占用会放弃启动。仅在受信的单用户测试机上运行。不要加 -O 跳过断言。框架、基准会刷新 out 和 pilot 中的试点产物，examples 的交付样例保持不变。新版实验台运行 `node tests/lab_reader.cjs LAB.html`。界面测试使用可选 Node.js、Playwright 和 Chrome，混合报告运行 `node tests/mast_reader.cjs Swarmlab.html`，仅五个仪表化样例的报告运行 `node tests/reader.cjs <报告文件>`，确保 out 目录存在。可用 CHROME_BIN 选择 Chrome。

## 可选 DeepSeek 测试，会产生费用

交付版已完成两次请求，浏览和普通测试无需再次调用。确需重新验证时才运行下方独立命令。凭据文件必须只含一行 DeepSeek 密钥，放在仓库外。脚本不读取其它凭据，不跟随重定向，固定使用 [官方接口](https://api-docs.deepseek.com/api/create-chat-completion) 的 deepseek-flash，关闭思考，最多两次请求，每次上限 8 个输出 Token。无自动重试。out 下新文件只记录枚举、计时和计数，不写密钥、请求正文或回复内容。

```powershell
python -I -S -B deepseek_smoke.py --live --key-file '<外部密钥文件路径>'
```

## 当前边界

- [对照实验结论](pilot/decision.md) · [预先规定的病例](pilot/protocol.md) · [逐行结果](pilot/results.csv) · [四次完整往返](pilot/roundtrip.json)
- [分析代码](swarmlab/metrics.py) · [框架合成任务](pilot/frameworks.py) · [映射说明](pilot/mappings/README.md) · [测试](tests/test_swarmlab.py)
- 这是离线分析与对接试点。尚未提供多用户权限、长期数据库、自动读取生产运行、在线调度、正式发布版 SDK 或通用 OTel 服务器。没有安装到用户插件、没有修改历史实验。
