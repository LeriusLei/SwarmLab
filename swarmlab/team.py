"""Three independent proposals followed by a constrained choice. Synthetic jobs only."""

import argparse
from datetime import datetime, timezone
import itertools
import json
import os
from pathlib import Path
import re
import threading
import time
from typing import TypedDict
from . import lab
from .jobshop import require

JOBS = dict(A=(6, 8, 2), B=(3, 5, 3), C=(4, 11, 5), D=(2, 6, 1), E=(5, 15, 4))
RULES = dict(
    short="increasing processing time p", due="increasing due date d", ratio="increasing p/w ratio"
)
ROLES = [*RULES, "choose"]
BASE = (
    "One machine, jobs (processing time p,due date d,weight w) "
    + json.dumps(JOBS)
    + ". All start available at 0. No idle. Cost=sum w*max(0,completion-d). "
)
FORMAT = " Reply ONLY with the five uppercase job letters, e.g. ABCDE. No spaces."


def valid(s):
    return type(s) is str and sorted(s) == list(JOBS)


def score(order):
    require(valid(order), "invalid_permutation")
    t = cost = 0
    for k in order:
        p, d, w = JOBS[k]
        t += p
        cost += w * max(0, t - d)
    return cost


def local(role, options):
    if role == "choose":
        return min(options, key=score)

    def priority(k):
        p, d, w = JOBS[k]
        return dict(short=p, due=d, ratio=p / w)[role]

    return "".join(sorted(JOBS, key=priority))


def measure(answers):
    proposals = [answers[r] for r in RULES if answers[r]]
    cost = {r: score(s) if s else None for r, s in answers.items()}
    optimum = min(score("".join(x)) for x in itertools.permutations(JOBS))
    final = cost["choose"]
    best = min(map(score, proposals), default=None)
    return dict(
        orders=answers,
        cost=cost,
        optimum=optimum,
        best=best,
        valid=len(proposals),
        unique=len(set(proposals)),
        selection_loss=None if final is None else final - best,
        optimality_loss=None if final is None else final - optimum,
    )


def spec(live, slots):
    require(type(slots) is int and slots in (1, 2, 3), "invalid_slots")
    return dict(
        schema="marow.team.1",
        engine="langgraph-deepseek" if live else "langgraph-local",
        slots=slots,
        jobs=JOBS,
        rules=RULES,
        objective="total_weighted_tardiness",
        selection="valid submitted order only",
        model="deepseek-flash" if live else None,
    )


class State(TypedDict, total=False):
    short: str | None
    due: str | None
    ratio: str | None
    choose: str | None


def run(root, slots=2, secret=None, invoke=None):
    from langgraph.graph import StateGraph, START, END
    from langsmith import tracing_context
    from .contract import validate
    from deepseek_smoke import ask

    invoke = invoke or ask
    live = secret is not None
    cfg = spec(live, slots)
    root.mkdir(parents=True, exist_ok=False)
    lab.publish(root / "plan.json", lab.pack(cfg))
    run_id = "team-" + str(time.time_ns())
    lock = threading.Lock()
    start = time.perf_counter_ns()
    rows = []

    def log(event_type, task=None, actor=False, **attrs):
        with lock:
            n = len(rows) + 1
            row = dict(
                schema_version="1.0.0",
                workspace_id="lab",
                project_id="tardiness",
                run_id=run_id,
                event_id=f"e{n}",
                timestamp=datetime.now(timezone.utc)
                .isoformat(timespec="milliseconds")
                .replace("+00:00", "Z"),
                synthetic=True,
                event_type=event_type,
                status="observed",
                attributes=attrs,
                source=dict(
                    kind="sdk",
                    producer_id="local",
                    adapter_version="v1",
                    session_id="s1",
                    seq=n,
                    clock_id="mono",
                    mono_us=(time.perf_counter_ns() - start) // 1000,
                ),
            )
            if task:
                row["task_id"] = task
                if actor:
                    row.update(attempt_id=task + "1", agent_id=task, agent_instance_id=task + "1")
            if event_type.startswith("agent."):
                del row["task_id"], row["attempt_id"]
            rows.append(row)
            with (root / "events.jsonl").open("ab") as f:
                f.write(lab.pack(row) + b"\n")

    def handoff(phase, r):
        log(
            "handoff." + phase,
            handoff_id="h" + r,
            source_task_id=r,
            target_task_id="choose",
            source_agent_id=r,
            target_agent_id="choose",
            handoff_type="review",
        )

    def node(role):
        def step(state):
            options = []
            if role == "choose":
                for r in RULES:
                    if state[r]:
                        options.append(state[r])
                        handoff("received", r)
                        handoff("accepted", r)
                log("task.ready", role)

            def event(event_type, **attrs):
                log(event_type, role, True, **attrs)

            event("agent.invoked")
            event("agent.started")
            event("task.started")
            if role == "choose":
                for r in RULES:
                    if state[r]:
                        handoff("processing_started", r)
            event("activity.started", activity_id=role, kind="service")
            error = None
            reply = None
            if role == "choose" and not options:
                error = "no_candidate"
            elif live:
                prompt = (
                    BASE
                    + (
                        "Select the lowest cost sequence from these proposals exactly: "
                        + ", ".join(options)
                        if options
                        else "Schedule jobs by " + RULES[role] + "."
                    )
                    + FORMAT
                )
                event("model.request", call_id=role, provider="deepseek", model=cfg["model"])
                reply, counts, error = invoke(secret, prompt)
                counts = {
                    k: v
                    for k, v in counts.items()
                    if k in ("input_tokens", "output_tokens", "cached_input_tokens")
                    and type(v) is int
                    and v >= 0
                }
                if counts.get("cached_input_tokens", 0) > counts.get("input_tokens", 0):
                    counts.pop("cached_input_tokens")
                event(
                    "model.failed" if error else "model.response",
                    call_id=role,
                    usage_kind="provider" if counts else "missing",
                    **counts,
                    **({"reason_code": "provider_error"} if error else {}),
                )
            else:
                reply = local(role, options)
            event("activity.ended", activity_id=role, kind="service")
            ok = not error and valid(reply) and (role != "choose" or reply in options)
            event("task.completed" if ok else "task.failed", outcome="success" if ok else "failure")
            event("agent.completed" if ok else "agent.failed")
            if role != "choose" and ok:
                handoff("sent", role)
            return {role: reply if ok else None}

        return step

    graph = StateGraph(State)
    for role in ROLES:
        graph.add_node(role, node(role))
    for role in RULES:
        graph.add_edge(START, role)
    graph.add_edge(list(RULES), "choose")
    graph.add_edge("choose", END)
    compiled = graph.compile()
    log(
        "run.started",
        framework=cfg["engine"],
        framework_version="v1",
        sampling="full",
        workload_id="tardiness",
        dependency_capture="complete",
    )
    for r in ROLES:
        log("task.created", r, task_type=r, dependency_manifest="closed")
    for r in RULES:
        log(
            "dependency.declared",
            predecessor_task_id=r,
            successor_task_id="choose",
            dependency_type="FS",
            lag_ms=0,
            dependency_source="declared",
        )
        log("task.ready", r)
    with tracing_context(enabled=False):
        answers = compiled.invoke({}, config={"max_concurrency": slots})
    result = measure(answers)
    if answers["choose"]:
        log(
            "evaluation.recorded",
            evaluation_id="enum",
            evaluator_type="test",
            evaluator_version="v1",
            rubric_version="optimal",
            outcome="pass" if result["optimality_loss"] == 0 else "fail",
        )
    success = all(answers.values())
    log(
        "run.completed" if success else "run.failed",
        outcome="success" if success else "failure",
        expected_task_count=4,
    )
    log("source.closed", last_data_seq=len(rows), dropped_count=0)
    validate(rows)
    lab.publish(root / "result.json", lab.pack(result))
    lab.publish(root / "SHA256", lab.digest([cfg, rows, result]).encode())
    return verify(root)


def verify(root):
    from .contract import validate, load

    cfg = json.loads((root / "plan.json").read_bytes())
    data = json.loads((root / "result.json").read_bytes())
    live = cfg["engine"] == "langgraph-deepseek"
    require(lab.pack(cfg) == lab.pack(spec(live, cfg["slots"])), "unexpected_plan")
    rows = load(root / "events.jsonl")
    validate(rows)
    require(
        (root / "SHA256").read_text("ascii") == lab.digest([cfg, rows, data]), "checksum_mismatch"
    )
    closed = rows[-1]["event_type"] == "source.closed"
    events = rows[:-1] if closed else rows
    if closed:
        require(
            rows[-1]["attributes"] == dict(last_data_seq=len(events), dropped_count=0), "bad_close"
        )
    require(
        all(e["source"]["seq"] == i and e["event_id"] == f"e{i}" for i, e in enumerate(rows, 1))
        and all(a["source"]["mono_us"] <= b["source"]["mono_us"] for a, b in zip(rows, rows[1:])),
        "stream_order",
    )
    answers = data["orders"]
    require(
        set(answers) == set(ROLES) and all(x is None or valid(x) for x in answers.values()),
        "invalid_orders",
    )
    options = [answers[r] for r in RULES if answers[r]]
    require(answers["choose"] is None or answers["choose"] in options, "unsubmitted_choice")
    require(lab.pack(data) == lab.pack(measure(answers)), "score_mismatch")
    if not live:
        require(all(answers[r] == local(r, options) for r in ROLES), "local_mismatch")

    def tasks(event_type):
        return sorted(row.get("task_id") for row in rows if row["event_type"] == event_type)

    require(
        tasks("task.completed") == sorted(r for r in ROLES if answers[r])
        and tasks("task.failed") == sorted(r for r in ROLES if not answers[r]),
        "completion_mismatch",
    )
    require(
        tasks("model.request")
        == (sorted([*RULES, *(["choose"] if options else [])]) if live else []),
        "call_mismatch",
    )
    require(
        rows[0]["attributes"]["framework"] == cfg["engine"]
        and events[-1]["event_type"]
        == ("run.completed" if all(answers.values()) else "run.failed"),
        "run_mismatch",
    )
    active = set()
    done = set()
    for row in events:
        k = row.get("task_id")
        kind = row["event_type"]
        if kind == "task.started":
            require(
                k in ROLES and k not in active | done and len(active) < cfg["slots"],
                "capacity_violation",
            )
            if k == "choose":
                require(done == set(RULES), "premature_selection")
            active.add(k)
        if kind in ("task.completed", "task.failed"):
            require(k in active, "missing_start")
            active.remove(k)
            done.add(k)
    require(
        sorted(tasks("model.failed") + tasks("model.response")) == tasks("model.request"),
        "missing_response",
    )
    require(
        [x["attributes"]["outcome"] for x in events if x["event_type"] == "evaluation.recorded"]
        == ([] if not answers["choose"] else ["pass" if data["optimality_loss"] == 0 else "fail"]),
        "quality_mismatch",
    )
    for phase in ("sent", "received", "accepted", "processing_started"):
        require(
            sorted(
                x["attributes"]["source_task_id"]
                for x in rows
                if x["event_type"] == "handoff." + phase
            )
            == sorted(r for r in RULES if answers[r]),
            "handoff_mismatch",
        )
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["run", "verify"])
    p.add_argument("folder", type=Path)
    p.add_argument("--slots", type=int, default=2)
    p.add_argument("--live", action="store_true")
    p.add_argument("--key-file", type=Path)
    a = p.parse_args()
    if a.command == "verify":
        print(json.dumps(verify(a.folder)))
        return
    for key in list(os.environ):
        if key.upper().startswith(("LANGSMITH_", "LANGCHAIN_")):
            os.environ.pop(key)
    if a.live != bool(a.key_file):
        p.error("live requires both flags")
    secret = a.key_file.read_text("utf-8-sig").strip() if a.live else None
    if a.live and not re.fullmatch("sk-[a-zA-Z0-9_-]{24,100}", secret):
        p.error("invalid credential format")
    print(json.dumps(run(a.folder, a.slots, secret)))


if __name__ == "__main__":
    main()
