"""Genuine scheduling, stub model, explicit business hooks. Does not open any user project."""

from .offline import isolate

isolate()
from importlib.metadata import version
import asyncio
import json
from pathlib import Path
import time
from datetime import datetime, timezone
from swarmlab.metrics import analyze

OUT = Path(__file__).resolve().parent.parent / "out"
NODES = ["plan", "build", "inspect", "publish"]


class Recorder:
    def __init__(self, framework):
        self.events = []
        self.origin = time.monotonic_ns()
        self.framework = framework
        self.handoffs = []
        self.calls = []
        self.pool = asyncio.Semaphore(1)
        self.emit(
            "run.started",
            framework=framework,
            framework_version=version(framework),
            dependency_capture="complete",
            sampling="full",
        )
        for i, task in enumerate(NODES):
            self.emit("task.created", task, task_type=task, dependency_manifest="closed")
            if i:
                self.emit(
                    "dependency.declared",
                    predecessor_task_id=NODES[i - 1],
                    successor_task_id=task,
                    dependency_source="declared",
                    dependency_type="FS",
                    lag_ms=0,
                )
        self.emit(
            "resource.capacity",
            resource_id="local_slot",
            resource_kind="renewable",
            unit="slot",
            capacity=1,
            valid_to=datetime.fromtimestamp(time.time() + 60, timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
        )

    def emit(self, event_type, task=None, attempt=None, actor=None, **attrs):
        n = len(self.events) + 1
        r = dict(
            workspace_id="lab",
            project_id="frameworks",
            run_id=self.framework,
            schema_version="1.0.0",
            event_type=event_type,
            event_id="e" + str(n),
            synthetic=True,
            status="observed",
            attributes=attrs,
            source=dict(
                kind="sdk",
                producer_id="local",
                adapter_version="v1",
                session_id="s",
                seq=n,
                clock_id="mono",
                mono_us=(time.monotonic_ns() - self.origin) // 1000,
            ),
            timestamp=datetime.now(timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
        )
        if task:
            r["task_id"] = task
        if actor:
            r.update(agent_id=actor, agent_instance_id=actor + "0")
        if attempt:
            r.update(attempt_id=attempt)
        self.events.append(r)

    async def step(self, task):
        i = NODES.index(task)
        assert NODES[len(self.calls)] == task
        self.calls.append(task)
        if i:
            link = self.handoffs[-1]
            self.emit("handoff.received", **link)
            self.emit("handoff.accepted", **link)
        self.emit("task.ready", task)
        self.emit("agent.invoked", actor=task)
        self.emit("agent.started", actor=task)
        res = dict(resource_id="local_slot", request_id="req" + task, unit="slot", quantity=1)
        self.emit("resource.requested", task, **res)
        if self.pool.locked():
            self.emit("resource.queued", task, **res)
        async with self.pool:
            self.emit("resource.acquired", task, **res)
            if i:
                self.emit("handoff.processing_started", **link)
            for n in [1, 2]:
                a = task + str(n)
                if n == 2:
                    self.emit("retry.started", task, a, prior_attempt_id=task + "1", scope="task")
                self.emit("task.started", task, a, task)
                self.emit("activity.started", task, a, task, activity_id=a, kind="service")
                self.emit("tool.started", task, a, task, call_id=a, tool_code="stub")
                await asyncio.sleep(0.008)
                fail = task == "build" and n == 1
                self.emit(
                    "tool.failed" if fail else "tool.completed",
                    task,
                    a,
                    task,
                    call_id=a,
                    tool_code="stub",
                )
                self.emit("activity.ended", task, a, task, activity_id=a, kind="service")
                if not fail:
                    self.emit("task.completed", task, a, task, outcome="success")
                    break
                self.emit("attempt.failed", task, a, task, reason_code="synthetic_failure")
                self.emit("retry.scheduled", task, task + "2", prior_attempt_id=a, scope="task")
                self.emit("task.waiting", task, wait_id="w", reason="backoff")
                await asyncio.sleep(0.005)
                self.emit("task.resumed", task, wait_id="w", reason="backoff")
            self.emit("resource.released", task, **res)
        self.emit("agent.completed", actor=task)
        if i < 3:
            to = NODES[i + 1]
            h = dict(
                handoff_id="h" + str(i),
                source_agent_id=task,
                target_agent_id=to,
                source_task_id=task,
                target_task_id=to,
                handoff_type="delegate",
            )
            self.emit("handoff.sent", **h)
            self.handoffs.append(h)

    def finish(self):
        assert self.calls == NODES
        self.emit("run.completed", outcome="success", expected_task_count=4)
        self.emit("source.closed", last_data_seq=len(self.events), dropped_count=0)
        r = analyze(self.events)
        assert (
            r["tasks"] == 4
            and r["attempts"] == 5
            and len(r["handoffs"]) == 3
            and len(r["edges"]) == 3
        )
        assert r["retries"][0]["technical_ms"] > 0 and r["quality"] == "unknown"
        OUT.mkdir(exist_ok=True)
        (OUT / (self.framework + ".jsonl")).write_text(
            "".join(json.dumps(e) + "\n" for e in self.events), encoding="utf8"
        )
        print(
            self.framework,
            version(self.framework),
            len(r["events"]),
            "events",
            r["wall_ms"],
            "ms",
            r["issues"],
        )


async def graph():
    from langgraph.graph import StateGraph, START, END
    from langgraph.checkpoint.memory import InMemorySaver
    from typing import TypedDict

    class State(TypedDict):
        stage: str

    r = Recorder("langgraph")
    builder = StateGraph(State)

    def handler(task):
        async def execute(state):
            await r.step(task)
            return {"stage": task}

        return execute

    for n in NODES:
        builder.add_node(n, handler(n))
    for a, b in zip([START] + NODES, NODES + [END]):
        builder.add_edge(a, b)
    app = builder.compile(checkpointer=InMemorySaver())
    seen = []
    async for chunk in app.astream(
        {"stage": "initial"},
        config={"configurable": {"thread_id": "toy"}},
        stream_mode="tasks",
        version="v2",
    ):
        if chunk["type"] == "tasks":
            seen.append(chunk["data"].get("name"))
    print("native task callbacks", seen)
    assert all(seen.count(x) >= 2 for x in NODES)
    r.finish()


async def sdk():
    from agents import Agent, Runner, Model, ModelResponse, RunConfig, set_trace_processors
    from agents.usage import Usage
    from agents.tracing import TracingProcessor
    from openai.types.responses import (
        ResponseFunctionToolCall,
        ResponseOutputMessage,
        ResponseOutputText,
    )

    seen = []

    class Local(TracingProcessor):
        def on_trace_start(self, trace):
            pass

        def on_trace_end(self, trace):
            pass

        def on_span_start(self, span):
            seen.append(span.span_data.type)

        def on_span_end(self, span):
            pass

        def shutdown(self):
            pass

        def force_flush(self):
            pass

    set_trace_processors([Local()])
    r = Recorder("openai-agents")

    class Stub(Model):
        def __init__(self, task):
            self.task = task

        async def get_response(self, *args, **kwargs):
            await r.step(self.task)
            i = NODES.index(self.task)
            if i < 3:
                result = ResponseFunctionToolCall(
                    arguments="{}",
                    call_id="call" + str(i),
                    name="transfer_to_" + NODES[i + 1],
                    type="function_call",
                )
            else:
                result = ResponseOutputMessage(
                    id="msg1",
                    role="assistant",
                    type="message",
                    status="completed",
                    content=[ResponseOutputText(text="done", annotations=[], type="output_text")],
                )
            return ModelResponse(output=[result], usage=Usage(), response_id=None)

        async def stream_response(self, *args, **kwargs):
            raise NotImplementedError
            yield

    next_agent = None
    for task in reversed(NODES):
        next_agent = Agent(name=task, model=Stub(task), handoffs=[next_agent] if next_agent else [])
    output = await Runner.run(
        next_agent, "synthetic", run_config=RunConfig(trace_include_sensitive_data=False)
    )
    print("native span callbacks", seen)
    assert output.final_output == "done" and seen.count("handoff") == 3 and seen.count("agent") == 4
    r.finish()


if __name__ == "__main__":
    import sys

    asyncio.run(asyncio.wait_for(graph() if sys.argv[1] == "graph" else sdk(), timeout=60))
