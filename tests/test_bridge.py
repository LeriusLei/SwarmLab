import json
from pathlib import Path
import pytest
from swarmlab.bridge import encode, decode
from swarmlab.contract import load
from swarmlab.metrics import analyze

otlp = pytest.importorskip("opentelemetry.proto.collector.trace.v1.trace_service_pb2")
sample = Path(__file__).resolve().parents[1] / "examples" / "demo.jsonl"


def spans(nonce):
    msg, size = encode(load(sample), "lab", nonce)
    decoded = otlp.ExportTraceServiceRequest.FromString(msg)
    rows = decoded.resource_spans[0].scope_spans[0].spans
    assert len(rows) == size == 5
    return rows


def exported():
    return {
        "data": [
            {"attributes": {x.key: x.value.string_value for x in s.attributes}}
            for s in spans("one")
        ]
    }


def test_fresh_ids_and_links():
    a, b = spans("a"), spans("b")
    assert {x.span_id for x in a}.isdisjoint(x.span_id for x in b)
    assert a[0].trace_id != b[0].trace_id
    assert all(x.parent_span_id == a[0].span_id for x in a[1:])
    assert a[0].span_id == spans("a")[0].span_id


def test_export_roundtrip():
    data = exported()
    data["data"].reverse()
    assert analyze(decode(data)) == analyze(load(sample))


@pytest.mark.parametrize("damage", ["tamper", "drop", "duplicate", "cursor", "unmarked"])
def test_export_negative(damage):
    obj = exported()
    rows = obj["data"]
    if damage == "tamper":
        raw = rows[0]["attributes"]
        envelope = json.loads(raw["marow_record"])
        envelope["events"][0]["status"] = "unknown"
        raw["marow_record"] = json.dumps(envelope)
    if damage == "drop":
        rows.pop()
    if damage == "duplicate":
        rows.append(rows[0])
    if damage == "cursor":
        obj["next_cursor"] = "abc"
    if damage == "unmarked":
        rows[0]["attributes"] = {}
    with pytest.raises(ValueError):
        decode(obj)
