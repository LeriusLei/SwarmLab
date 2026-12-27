"""Descriptive, run-level team analysis. One row per run; failures stay in scope."""

import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import mean
from . import team
from .contract import load
from .jobshop import require


def observations(root):
    result = team.verify(root)
    events = load(root / "events.jsonl")
    plan = json.loads((root / "plan.json").read_bytes())

    def tick(kind, role=None):
        return next(
            x["source"]["mono_us"]
            for x in events
            if x["event_type"] in kind and x.get("task_id") == role
        )

    end = tick(("run.completed", "run.failed"))
    replies = [x["attributes"] for x in events if x["event_type"] == "model.response"]
    calls = sum(x["event_type"] == "model.request" for x in events)
    covered = [r for r in replies if "input_tokens" in r and "output_tokens" in r]
    known = sum(r["input_tokens"] + r["output_tokens"] for r in covered)
    orders = result["orders"]
    common = dict(
        engine=plan["engine"], slots=plan["slots"], run_sha256=(root / "SHA256").read_text("ascii")
    )
    roles = []
    for k in team.ROLES:
        start = tick(("task.started",), k)
        stop = tick(("task.failed", "task.completed"), k)
        ready = tick(("task.ready",), k)
        follows = int(orders[k] == team.local(k, [])) if orders[k] and k in team.RULES else None
        roles.append(
            dict(
                **common,
                role=k,
                order=orders[k],
                cost=result["cost"][k],
                follows_rule=follows,
                wait_us=start - ready,
                task_us=stop - start,
            )
        )
    summary = dict(
        **common,
        stream_closed=int(events[-1]["event_type"] == "source.closed"),
        wall_us=end - tick(("run.started",)),
        requests=calls,
        usage_covered=len(covered),
        known_tokens=known if covered else None,
        all_roles_ok=int(all(orders.values())),
        valid_proposals=result["valid"],
        distinct_proposals=result["unique"],
        follows_rule_n=sum(r["follows_rule"] or 0 for r in roles),
        best=result["best"],
        choice=result["cost"]["choose"],
        optimum=result["optimum"],
        proposal_loss=result["best"] - result["optimum"] if result["best"] is not None else None,
        selection_loss=result["selection_loss"],
        optimality_loss=result["optimality_loss"],
    )
    return events[0]["run_id"], summary, roles


def aggregate(paths):
    seen = set()
    runs = []
    roles = []
    groups = defaultdict(list)
    for path in paths:
        key, run, rows = observations(path)
        require(key not in seen, "duplicate_run")
        seen.add(key)
        runs.append(run)
        roles.extend(rows)
        groups[(run["engine"], run["slots"])].append(run)
    require(runs, "no_runs")
    summaries = []
    for (engine, slots), group in sorted(groups.items()):
        scored = [r for r in group if r["choice"] is not None]
        row = dict(
            engine=engine,
            slots=slots,
            runs=len(group),
            all_roles_ok=sum(r["all_roles_ok"] for r in group),
            scored=len(scored),
            unscored=len(group) - len(scored),
            optimal=sum(r["optimality_loss"] == 0 for r in scored),
        )
        for k in ["proposal_loss", "selection_loss", "optimality_loss"]:
            row["mean_" + k + "_scored"] = mean(r[k] for r in scored) if scored else None
        summaries.append(row)
    return runs, roles, summaries


def write(paths, output):
    runs, roles, groups = aggregate(paths)
    output.mkdir(parents=True, exist_ok=False)
    for name, rows in [("runs", runs), ("roles", roles), ("groups", groups)]:
        with (output / (name + ".csv")).open("x", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    lines = [
        "# 四角色协作复核",
        "",
        f"共 {len(runs)} 次运行，使用相同的五工件任务。下表以运行为单位，不把同一团队的角色当成独立重复。",
        "",
        "|执行方式|并发位|总数|四角色均完成|可评分|未评分|达到最优|平均提案损失|平均选择损失|平均总损失|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for g in groups:
        lines.append(
            "|"
            + "|".join(
                "—" if x is None else (f"{x:.3f}" if isinstance(x, float) else str(x))
                for x in g.values()
            )
            + "|"
        )
    lines += [
        "",
        "平均损失以有合法最终选择的运行为分母，包括部分提案失败的运行。提案损失取最佳有效提案与穷举最优值之差。选择损失取实际选择与最佳有效提案之差。两者之和为总损失。未评分运行不插补。",
        "",
        "规则遵循仅比较输出与确定性排序是否一致。模型角色使用同一模型。并发位、框架计时精度、规则与模型执行方式都可能影响结果。仅作描述。详细记录见 runs.csv 和 roles.csv。",
    ]
    (output / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", type=Path, nargs="+")
    p.add_argument("-o", "--output", type=Path, required=True)
    a = p.parse_args()
    write(a.folders, a.output)
