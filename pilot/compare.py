"""Two independent scorers. The host baseline reads public span exports only."""

from .offline import isolate

isolate()
import csv
import hashlib
import http.client
import json
import time
from decimal import Decimal
from datetime import datetime
from pathlib import Path
from .caseset import HERE
from swarmlab.metrics import analyze


def file_score(q, rows):
    r = analyze(rows)
    if q == "wait":
        spans = [i for i in r["intervals"] if i["kind"] in ("dependency", "queue")]
        if spans:
            return "+".join(sorted(i["kind"] for i in spans)) + ":" + str(int(r["waiting_ms"]))
    if q == "adoption" and any(h["ack"] for h in r["handoffs"]):
        if not any(e["event_type"] == "artifact.used" for e in rows):
            return "ack_only"
    if q == "estimate" and "estimated USD" in r["charges"]:
        return "USD:" + r["charges"]["estimated USD"]
    if q == "support" and "decision_incomplete" in r["issues"]:
        return "insufficient"
    if q == "quality":
        return r["quality"]
    return "unknown"


def host_score(q, rows):
    # Independent reference query, limited to the fixed single-request fixtures.
    index = {r["event_type"]: r for r in rows}
    if q == "wait":
        parts = []
        for name, k1, k2 in [
            ("queue", "resource.queued", "resource.acquired"),
            ("dependency", "task.waiting", "task.resumed"),
        ]:
            if k1 in index and k2 in index:
                x, y = index[k1], index[k2]
                if x["source"]["clock_id"] != y["source"]["clock_id"]:
                    return "unknown"
                key = "wait_id" if name == "dependency" else "request_id"
                if x["attributes"][key] != y["attributes"][key]:
                    return "unknown"
                parts.append(
                    (
                        datetime.fromisoformat(x["timestamp"]),
                        datetime.fromisoformat(y["timestamp"]),
                        name,
                    )
                )
        if parts:
            # only one interval per reason in this pilot
            ms = sum((b - a).total_seconds() * 1000 for a, b, k in parts)
            if len(parts) == 2:
                ms -= max(
                    0, (min(x[1] for x in parts) - max(x[0] for x in parts)).total_seconds() * 1000
                )
            return "+".join(sorted(x[2] for x in parts)) + ":" + str(int(ms))
    if q == "adoption" and "handoff.accepted" in index and "artifact.used" not in index:
        return "ack_only"
    if q == "estimate" and "cost.recorded" in index:
        ledger = {
            r["attributes"]["charge_id"]: Decimal(r["attributes"]["amount"])
            for r in rows
            if r["event_type"] == "cost.recorded"
        }
        return "USD:" + str(sum(ledger.values()))
    if (
        q == "support"
        and "scheduler.decision" in index
        and not index["scheduler.decision"]["attributes"].get("candidate_actions")
    ):
        return "insufficient"
    if q == "quality" and "evaluation.recorded" in index:
        return index["evaluation.recorded"]["attributes"]["outcome"]
    return "unknown"


def request_local(method, url, payload=None):
    c = http.client.HTTPConnection("127.0.0.1", 18766, timeout=15)
    try:
        c.request(
            method, url, payload, {"Content-Type": "application/x-protobuf"} if payload else {}
        )
        r = c.getresponse()
        data = r.read()
        if r.status not in (200, 202):
            raise RuntimeError("Phoenix " + str(r.status) + " " + url)
        return data
    finally:
        c.close()


def phoenix(inputs):
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

    project = "marow" + str(time.time_ns())
    req = ExportTraceServiceRequest()
    rs = req.resource_spans.add()
    rs.resource.attributes.add(key="openinference.project.name").value.string_value = project
    spans = rs.scope_spans.add().spans
    for i, (name, question, rows) in enumerate(inputs, 1):
        # rebase both traces for transport, preserving intervals; no labels in payload
        start_ns = time.time_ns() - 10000000000
        native = [e for e in rows if e["event_type"] == "span.observed"]
        extra = [e for e in rows if e["event_type"] != "span.observed"]
        for j, e in enumerate(native):

            def ns(ts):
                return start_ns + int(
                    (
                        datetime.fromisoformat(ts) - datetime.fromisoformat(native[0]["timestamp"])
                    ).total_seconds()
                    * 1e9
                )

            x = spans.add(
                trace_id=(int(project[5:]) * 100 + i).to_bytes(16, "big"),
                span_id=(int(project[5:]) + i * 100 + j + 1).to_bytes(8, "big"),
                name="agent-" + str(j),
                start_time_unix_nano=ns(e["timestamp"]),
                end_time_unix_nano=ns(e["attributes"]["end_time"]),
                kind=1,
            )
            x.attributes.add(key="openinference.span.kind").value.string_value = "AGENT"
            x.attributes.add(key="marow_record").value.string_value = json.dumps(
                dict(batch=i, idx=j, events=extra if j == 0 else []), separators=(",", ":")
            )
    request_local("POST", "/v1/traces", req.SerializeToString())
    for _ in range(30):
        time.sleep(0.5)
        try:
            data = json.loads(request_local("GET", f"/v1/projects/{project}/spans?limit=100"))[
                "data"
            ]
        except RuntimeError as exc:
            if "404" not in str(exc) or _ == 29:
                raise
            continue
        if len(data) == len(spans):
            break
    assert len(data) == len(spans), (len(data), len(spans))
    outputs = [[] for _ in inputs]
    for x in data:
        a = x["attributes"].get("marow_record")
        if a is None:
            raise RuntimeError((list(x.keys()), list(x["attributes"])))
        if isinstance(a, str):
            a = json.loads(a)
        i = a["batch"] - 1
        originals = [e for e in inputs[i][2] if e["event_type"] == "span.observed"]
        e = originals[a["idx"]]
        delta = lambda x, y: (datetime.fromisoformat(y) - datetime.fromisoformat(x)).total_seconds()
        assert (
            abs(
                delta(x["start_time"], x["end_time"])
                - delta(e["timestamp"], e["attributes"]["end_time"])
            )
            < 0.001
        )
        outputs[i].extend(a["events"])
    for idx, events in enumerate(outputs):
        assert events == [e for e in inputs[idx][2] if e["event_type"] != "span.observed"]
    return outputs


def main(use_host):
    inputs = []
    for m in json.loads((HERE / "manifest.json").read_text()):
        raw = (HERE / "cases" / m["name"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == m["sha256"]
        data = json.loads(raw)
        inputs.append((m["name"], data["question"], data["events"]))
    observations = []
    for method in ["file", "phoenix"] if use_host else ["file"]:
        for repeat in [1, 2]:
            exported = phoenix(inputs) if method == "phoenix" else [x[2] for x in inputs]
            for (name, q, src), events in zip(inputs, exported):
                result = (host_score if method == "phoenix" else file_score)(q, events)
                evidence = " ".join(
                    r["event_id"]
                    for r in events
                    if r["event_type"] not in ["span.observed", "run.started", "run.completed"]
                )
                observations.append([name, q, method, repeat, result, evidence])
    truth = json.loads((HERE / "answers.json").read_text())
    passes = 0
    with (HERE / ("results.csv" if use_host else "file_results.csv")).open(
        "w", encoding="utf8", newline=""
    ) as f:
        out = csv.writer(f)
        out.writerow(
            [
                "input",
                "question",
                "method",
                "repeat",
                "actual",
                "evidence_ids",
                "expected",
                "pass",
                "reviewer",
                "minutes",
            ]
        )
        for obs in observations:
            expected = truth[obs[0]]
            good = obs[4] == expected
            passes += int(good)
            out.writerow(obs + [expected, good, "", ""])
    print(passes, "/", len(observations), "automated observations correct")
    assert passes == len(observations)

    if use_host:
        from swarmlab.bridge import encode, decode
        from swarmlab.contract import load

        records = []
        for name in ["langgraph", "openai-agents"]:
            path = HERE.parent / "out" / (name + ".jsonl")
            original = load(path)
            for run in range(2):
                project = "marow" + str(time.time_ns())
                payload, count = encode(original, project, project)
                request_local("POST", "/v1/traces", payload)
                for attempt in range(30):
                    time.sleep(0.5)
                    try:
                        raw = request_local("GET", f"/v1/projects/{project}/spans?limit=100")
                    except RuntimeError as error:
                        if "404" not in str(error):
                            raise
                        continue
                    if len(json.loads(raw)["data"]) == count:
                        break
                else:
                    raise RuntimeError("missing_span")
                recovered = decode(json.loads(raw))
                a = analyze(original)
                assert analyze(recovered) == a
                records.append(
                    dict(
                        source=name,
                        repeat=run + 1,
                        spans=count,
                        events=len(recovered),
                        sha256=a["digest"],
                    )
                )
                print("PASS OTLP -> Phoenix -> public REST", name, run + 1, count, len(recovered))
        (HERE / "roundtrip.json").write_text(json.dumps(records, indent=2), encoding="utf8")


if __name__ == "__main__":
    import sys

    main("--with-host" in sys.argv)
