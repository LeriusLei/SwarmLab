![Swarmlab 多智能体研究工作台](docs/images/cover.png)

<p align="center"><a href="README.md">English</a> &nbsp;·&nbsp; <strong>简体中文</strong> &nbsp;·&nbsp; <a href="https://github.com/LeriusLei/SwarmLab/archive/refs/heads/main.zip">下载 ZIP</a> &nbsp;·&nbsp; <a href="GUIDE.zh-CN.md">完整使用说明</a></p>

# Swarmlab 蜂群实验室

**智能体在哪里等待？团队为什么错过更好的方案？同样的预算交给另一种调度策略，结果会怎样？** 这套工作台面向研究多智能体协作与运筹优化的开发者和研究人员。你可以从一张图追到单次派发，导出数据，也可以冻结实验方案后在本机复算。

[下载项目](https://github.com/LeriusLei/SwarmLab/archive/refs/heads/main.zip)并**完整解压**，双击 **`RESEARCH.html`**。右上角切换中英文和明暗主题。浏览自带样例无需安装环境、注册或配置密钥。GitHub 网页直接打开 HTML 会看到源码。

## 从一千个智能体定位到一次派发

进入「大规模求解」，在等待、工期和改进量之间切换。点热图里的任意格子，核对可选智能体数量、派发概率、等待时长和最终机器排程。

![求解智能体的派发热图、单次记录与甘特图](docs/images/dispatch.png)

随附 1,024 个逻辑求解智能体的 16 对实验，以及 8,192 个智能体的 1 对压力测试。实际由 4 个进程执行搜索。模型调用记录另列在协作与轨迹页面。

## 固定预算，比较四种派发规则

进入「调度对照 → 自定义策略」。试着调高长路径、短作业或后继数量的权重，再改变评估预算。可以下载 SVG 图和逐策略 CSV。

![四种派发策略推算与原始实测对照](docs/images/policies.png)

推算复用已核验的节点解。下方的先到先派和长路径优先保留原始探索和计时记录。示例只有 4 个完整种子，页面明确提示无法给出有限的双侧 95% 中位数区间。[计算方法与边界](docs/methods.md)

## 区分提案损失和选择损失

在这次 DeepSeek 实测里，五个合成工件的最优加权拖期是 24。最好的有效提案得到 46，协调者选中的方案得到 55。总损失 31 中，22 来自提案，9 来自选择。打开「智能体协作」查看交接过程，也可导入[自己采集的运行](docs/methods.md#capture-a-run)。

![一次真实模型协作中的提案和选择](docs/images/team.png)

上述数据来自单次小样本。「轨迹库」另含 ChatDev、Magentic-One 和 AG2 的九条 [MAST 公开轨迹](datasets/README.md)。缺失就绪时间或依赖记录时，报告会指出无法复算的指标。

## 研究数千个智能体如何协作

打开「规模实验」，切换审核方式和截止时间，对照 128 到 4,096 个提案智能体的消息量、等待、覆盖和决策遗憾。该页面使用离散事件仿真，可下载事件及结果。

![4096 个提案智能体的审核仿真](docs/images/scaling.png)

## 自己跑一次实验

安装 Python 3.11+ 后，在项目目录执行以下命令。Windows 也可以双击 `Start-Swarmlab.cmd`。

```sh
python -B -m swarmlab.studio --open
```

点击「新建实验」，先确认预算能覆盖多少配对，再冻结协议并运行。本机求解只用 Python 标准库，无需模型调用。完成后可下载协议、数据及复核材料。服务限可信单机使用，保持本机回环监听，分享个人导出文件前请复查时间、标识和用量。

[完整使用说明](GUIDE.zh-CN.md) · [数据与署名](NOTICE.md) · [GPLv3](LICENSE) · 0.7.0 研究预览版
