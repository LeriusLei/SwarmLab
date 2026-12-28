# Local operation and upgrades · 本机部署与升级

## Start here

Open `RESEARCH.html` for offline inspection. A local runner needs Python 3.11+ and a writable local disk. Start it with `python -B -m swarmlab.studio --open`. Use the URL printed in the terminal if the browser does not open. Leave the process running during collection. The server binds to 127.0.0.1 and assigns a new port by default. Do not expose it to the network or forward the port.

双击 `RESEARCH.html` 即可离线查看数据、导入运行文件和导出对照。新建调度实验需 Python 3.11 以上和可写入的本机目录。运行 `python -B -m swarmlab.studio --open`，如果没有自动打开浏览器，请复制终端打印的本机网址。采集期间保留终端。仅供可信单机使用，禁止对外开放或转发端口。

## Keep existing studies

1. Let any running study finish. Save the evidence ZIP and protocol digest, then stop the old server with Ctrl+C. Back up the entire old data folder, including sibling ZIPs.
2. Unpack the new build separately. New installations use `~/.swarmlab/studies`. If the installation already contains study IDs in `out/studio`, the launcher prefers that old location. The terminal shows the selected directory. Files are never moved automatically.
3. To revisit 0.7 studies after unpacking elsewhere, use `python -B -m swarmlab.studio --open --data-dir "/path/to/old/out/studio"`. Replace the path with your existing directory. Verify the study and download a ZIP before retiring the old installation. Use the same flag on subsequent starts. One runner can own a directory at a time. Use a local disk, not shared or synced storage.

升级前，等待实验完成，下载证据包、另存协议摘要，按 Ctrl+C 停止旧服务。备份整个旧数据目录，包含实验文件夹和同级 ZIP。将新版本单独解压。默认数据目录为用户主目录下的 `.swarmlab/studies`。当前安装目录已有 `out/studio` 实验时优先沿用，终端会显示实际位置。程序不会自动迁移文件。若旧目录名为 `Swarmlab-0.7.0` 且与新目录同级，可在新目录运行以下命令，每次启动使用相同参数。确认旧实验能正常打开并下载后再整理旧目录。

```sh
python -B -m swarmlab.studio --open --data-dir "../Swarmlab-0.7.0/out/studio"
```

## Recovery and verification

| Status | Next step |
| --- | --- |
| Interrupted · 意外中断 | After confirming the original process exited, choose **Recover and resume**. The marker is preserved. Existing pairs are checked before new work. 确认旧进程退出后点击「恢复并继续」。 |
| Locked · 锁定 | A process may still own the study or its state is unknown. Do not delete locks. Reopen the runner after the original process has exited. 无法确认退出时保留锁。 |
| Environment changed · 环境变化 | Frozen protocols bind the Python version, OS, reported CPU count and clock resolutions. Resume in the original environment or start a new study. 请回原环境继续或重新建实验。 |
| Invalid · 校验异常 | Keep a copy. Restore a known-good backup. Do not change hashes or partial results. 保留异常文件，优先使用可信备份。 |

`python -B -m swarmlab.studio --doctor` checks the distribution manifest, starts two local workers in a temporary directory, exports and independently replays a tiny solver study. It does not send files or call a model. A changed distribution may be intentional in a developer checkout. The checksum list detects accidental drift, not the identity of the publisher. Re-download a clean build if release files are missing or changed. A full data folder backup is still needed.

自检会校验发布清单、运行临时双进程实验、导出并复算结果。清单用于发现文件意外变化，不能证明发布者身份。请用原版文件执行自检，并定期在本地备份实验目录。浏览器导入的 A/B 运行只在当前页面内存中，刷新后需重新导入。

## Maintainers

Only build from a reviewed Git index. Verify attribution and inspect changes, including binary assets. Stage the intended files individually. Run `python -B tools/distribution.py --manifest`, review and stage `SHA256SUMS.txt`, then run `python -B tools/distribution.py --zip Swarmlab.zip`. The script packages exactly the staged blobs with fixed timestamps. The output path must be new. Test the extracted build with `--doctor`. A clean checkout of the same revision is required for byte comparisons. Keep the solver and evidence sources pinned to archived protocols.

Run `python -B -S tools/check_release.py` from a clean checkout to build a temporary ZIP, check the complete path list, launch the extracted version and run the two-worker self-test. CI does this on Linux, Windows and macOS. A separate check rebuilds the workbench and paired reader to catch stale HTML before browser testing.

Push and pull request checks use macOS 26 Intel. To validate Apple Silicon, open **Actions → Research checks → Run workflow**, select the branch and enable **Apple Silicon**. An unassigned or cancelled job provides no architecture validation. For a release targeting both architectures, check both runs.

每次提交均在 Linux、Windows 和 Intel Mac 上解压并自检。需要验证 Apple Silicon 时，进入 GitHub 的 Actions → Research checks → Run workflow，选择分支并勾选 Apple Silicon。只在对应架构完成测试后声明支持。
