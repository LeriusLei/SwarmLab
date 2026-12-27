"""Opt-in smoke. Run with python -I -S deepseek_smoke.py --live --key-file PATH."""

import argparse
import datetime as dt
import http.client
import json
import re
import ssl
import time
from pathlib import Path


def ask(secret, prompt):
    body = json.dumps(
        {
            "model": "deepseek-flash",
            "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 8,
            "stream": False,
            "temperature": 0,
        }
    )
    conn = http.client.HTTPSConnection(
        "api.deepseek.com", timeout=30, context=ssl.create_default_context()
    )
    try:
        conn.request(
            "POST",
            "/chat/completions",
            body,
            {"Authorization": "Bearer " + secret, "Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        if resp.status != 200:
            return None, {}, "http_" + str(resp.status)
        data = json.loads(resp.read(65536))
        usage = data.get("usage", {})
        counts = {
            k: usage[f]
            for k, f in [
                ("input_tokens", "prompt_tokens"),
                ("output_tokens", "completion_tokens"),
                ("cached_input_tokens", "prompt_cache_hit_tokens"),
            ]
            if type(usage.get(f)) is int and usage[f] >= 0
        }
        return data["choices"][0]["message"]["content"].strip(), counts, None
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        http.client.HTTPException,
    ) as err:
        return None, {}, type(err).__name__
    finally:
        conn.close()


def run(secret, target, invoke):
    rows = []
    start = time.monotonic_ns()
    run_id = "smoke-" + str(time.time_ns())

    def log(event_type, task=None, role=None, **attrs):
        n = len(rows) + 1
        stamp = (
            dt.datetime.now(dt.timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )
        row = dict(
            schema_version="1.0.0",
            workspace_id="lab",
            project_id="arithmetic",
            run_id=run_id,
            event_id=f"e{n}",
            timestamp=stamp,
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
                mono_us=(time.monotonic_ns() - start) // 1000,
            ),
        )
        if task:
            row.update(task_id=task)
            if event_type not in ("task.created", "task.ready"):
                row.update(attempt_id=task + "1")
        if role:
            row.update(agent_id=role, agent_instance_id=role + "1")
        rows.append(row)

    log(
        "run.started",
        framework="deepseek-live",
        framework_version="v1",
        sampling="full",
        workload_id="arithmetic",
        dependency_capture="complete",
    )
    for k in ["solve", "check"]:
        log("task.created", k, task_type=k, dependency_manifest="closed")
    log(
        "dependency.declared",
        predecessor_task_id="solve",
        successor_task_id="check",
        dependency_type="FS",
        lag_ms=0,
        dependency_source="declared",
    )
    handoff = dict(
        handoff_id="h1",
        source_task_id="solve",
        target_task_id="check",
        source_agent_id="solver",
        target_agent_id="reviewer",
        handoff_type="review",
    )
    error = None
    passed = False
    prompt = "Compute 7+5. Reply with the decimal integer only."
    for task, role, call in [("solve", "solver", "m1"), ("check", "reviewer", "m2")]:
        if task == "check":
            log("handoff.received", **handoff)
            log("handoff.accepted", **handoff)
        log("task.ready", task)
        log("agent.invoked", role=role)
        log("agent.started", role=role)
        log("task.started", task, role)
        if task == "check":
            log("handoff.processing_started", **handoff)
        log("activity.started", task, role, activity_id=call, kind="service")
        log("model.request", task, role, call_id=call, provider="deepseek", model="deepseek-flash")
        reply, counts, error = invoke(secret, prompt)
        usage = "provider" if "input_tokens" in counts or "output_tokens" in counts else "missing"
        if usage == "missing":
            counts = {}
        log(
            "model.failed" if error else "model.response",
            task,
            role,
            call_id=call,
            usage_kind=usage,
            **counts,
            **({"reason_code": error} if error else {}),
        )
        log("activity.ended", task, role, activity_id=call, kind="service")
        print(task, error or ("HTTP 200" if invoke is ask else "offline test"), counts)
        if not error and task == "solve" and not re.fullmatch("[0-9]{1,3}", reply):
            error = "invalid_numeric_result"
        log(
            "task.failed" if error else "task.completed",
            task,
            role,
            outcome="failure" if error else "success",
        )
        log("agent.failed" if error else "agent.completed", role=role)
        if error:
            break
        if task == "solve":
            correct = reply == "12"
            log("handoff.sent", **handoff)
            prompt = f"Is 7+5={reply} correct? Answer YES or NO only."
        else:
            passed = correct and reply.upper() == "YES"
    if not error:
        log(
            "evaluation.recorded",
            evaluation_id="test1",
            evaluator_type="test",
            evaluator_version="v1",
            rubric_version="exact",
            outcome="pass" if passed else "fail",
        )
    log(
        "run.failed" if error else "run.completed",
        outcome="failure" if error else "success",
        expected_task_count=2,
    )
    log("source.closed", last_data_seq=len(rows), dropped_count=0)
    target.mkdir(parents=True, exist_ok=True)
    path = target / (run_id + ".jsonl")
    with path.open("x", encoding="utf8") as stream:
        for row in rows:
            stream.write(json.dumps(row, separators=(",", ":")) + "\n")
    print("Evidence:", path.name, "acceptance:", "unavailable" if error else passed)
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--key-file", type=Path, required=True)
    args = parser.parse_args()
    try:
        key = args.key_file.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError):
        raise SystemExit("Credential file unavailable")
    if not re.fullmatch("sk-[a-zA-Z0-9_-]{24,100}", key):
        raise SystemExit("Expected a single DeepSeek key")
    raise SystemExit(0 if run(key, Path(__file__).resolve().parent / "out", ask) else 1)
