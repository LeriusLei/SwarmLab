![Swarmlab — Where do your agents wait?](docs/images/cover.png)

<p align="center"><strong>English</strong> &nbsp;·&nbsp; <a href="README.zh-CN.md">简体中文</a> &nbsp;·&nbsp; <a href="https://github.com/LeriusLei/SwarmLab/archive/refs/heads/main.zip">Download ZIP</a> &nbsp;·&nbsp; <a href="docs/methods.md">Research methods</a></p>

# Swarmlab

[![Research checks](https://github.com/LeriusLei/SwarmLab/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/LeriusLei/SwarmLab/actions/workflows/checks.yml)

**See which agents waited, which proposals mattered and what a different schedule might have changed.** Swarmlab is a local workbench for researchers studying multi-agent systems and operations research. Explore recorded runs, compare dispatch rules under the same budget and export the evidence behind a figure.

**Try it in a minute.** [Download the project](https://github.com/LeriusLei/SwarmLab/archive/refs/heads/main.zip), extract the whole folder and open **`RESEARCH.html`** in a browser. Choose **English** in the top right. The included examples work offline without a Python environment, account or API key. GitHub's file viewer shows the HTML source.

## Bring two runs and find the bottleneck

Open **My runs → Try both samples** or drag in two [captures from your Python workers](docs/methods.md#capture-a-run). Compare queueing against active work over time. Export a task table, an 80-interval time series and the comparison as CSV. Everything stays in the current browser tab.

![Comparing time in the queue and executing tasks for two recorded runs](docs/images/my-runs.png)

The sample compares two different execution mechanisms on one small task. Use matched inputs and repeated runs for policy evaluation. Different dependency graphs suppress the delta column.

## Which agent held up the schedule?

Open **Job-shop → Dispatch heatmap**. Select a tile to see when the agent became ready, which alternatives were eligible and how the resulting schedule used each machine. Compare waiting, makespan and improvement on the same grid.

![A selected solver agent, dispatch evidence and its machine Gantt chart](docs/images/dispatch.png)

The bundled measurements cover **1,024 logical solver agents** across 16 pairs and **8,192** in one stress-test pair. Four worker processes executed the search. Agent counts here describe solver tasks. The model traces are a separate collection.

## Would a different rule help?

Open **Scheduling → Dispatch sandbox**. Give more weight to long dependency paths, short jobs or downstream tasks. Move the budget slider to see the best schedule that fully committed batches could deliver. Download the four-way comparison as **SVG** or **CSV**.

![Four dispatch rules at a shared evaluation cap alongside a separate measured comparison](docs/images/policies.png)

The sandbox reuses verified per-node solutions. The measured FIFO vs critical-path comparison below it keeps the original exploration and timing. With only four seed blocks in the example, the median interval is unavailable. [How replay, missing pairs and the sign test work](docs/methods.md).

## Did the team choose well?

In the bundled **DeepSeek** run, the best valid proposal scored **46**. The coordinator chose **55** against an optimum of **24**. The 31 points of excess weighted tardiness split into 22 from available proposals and 9 from selection. Inspect the handoffs in **Team**, or import a [numeric capture from your own workers](docs/methods.md#capture-a-run).

![One recorded four-call DeepSeek run on five synthetic jobs](docs/images/team.png)

This is one small recorded run. **Traces** also includes nine selected [MAST](datasets/README.md) examples from ChatDev, Magentic-One and AG2. Missing readiness or dependency evidence limits what can be inferred about queues.

## What happens at 4,096 proposals?

In **Scaling**, change the review topology and deadline. Compare message volume, tail waits, coverage and decision regret in a discrete-event simulation. Download the underlying events for independent analysis.

![Simulated review completion and coverage with 4,096 proposers](docs/images/scaling.png)

## Run a new paired study

Use Python 3.11+ in the project root. On Windows, double-click `Start-Swarmlab.cmd`. On macOS or Linux, run `sh start-swarmlab.sh`. The equivalent Python command is below.

```sh
python -B -m swarmlab.studio --open
```

Choose **New study**, check the projected budget coverage, freeze the plan and run the solver locally. Export a ZIP with the protocol, outcomes and verification material. The local runner uses the Python standard library. Use it on a trusted machine and keep the server on loopback. These steps make no model calls.

[Methods and tests](docs/methods.md) · [Data and credits](NOTICE.md) · [Chinese handbook](GUIDE.zh-CN.md) · [GPLv3](LICENSE)

## Upgrade and troubleshoot

**Swarmlab 0.8.0** stores new studies in `~/.swarmlab/studies` by default. It also recognizes an existing `out/studio` archive in the current installation. Keep your old folder until you have checked the archive in the new version. [Migration, crash recovery and limitations](docs/operations.md).

Run `python -B -m swarmlab.studio --doctor` to check the release files and exercise two workers, a temporary study and a verified ZIP export. This check makes no model calls.

This is a single-user local application. Use trusted local storage. Review timestamps, identifiers and usage counts before sharing exports. [Report a problem](https://github.com/LeriusLei/SwarmLab/issues/new/choose) without attaching private logs.
