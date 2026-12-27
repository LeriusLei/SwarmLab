"""One input is one synthetic scope. No credentials or arbitrary extension fields."""

import hashlib
import json
import math
import re
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

SCHEMA = json.loads(Path(__file__).with_name("event.schema.json").read_text(encoding="utf8"))
CHECK = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
SECRET = re.compile(
    r"(?i)(sk-[a-z0-9_-]{16,}|gh[pousr]_[a-z0-9]{16,}|AKIA[A-Z0-9]{16}|eyJ[A-Za-z0-9_-]{8,}\.)"
)


def stable(obj):
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":")
    )


def unique(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError("duplicate_field")
        result[k] = v
    return result


def reject_numbers(x):
    raise ValueError("nonfinite")


def load(path):
    with Path(path).open("rb") as stream:
        data = stream.read(2097153)
    if len(data) > 2097152:
        raise ValueError("file_too_large")
    lines = data.decode("utf-8-sig").splitlines()
    if not 1 <= len(lines) <= 2000:
        raise ValueError("event_limit")
    return [json.loads(x, object_pairs_hook=unique, parse_constant=reject_numbers) for x in lines]


def validate(rows):
    events = {}
    sequences = {}
    scopes = set()
    for line, row in enumerate(rows, 1):
        if not CHECK.is_valid(row) or row["synthetic"] is not True:
            raise ValueError(f"invalid_or_non_synthetic_line_{line}")
        if SECRET.search(stable(row)):
            raise ValueError("suspected_secret")
        a = row["attributes"]
        if a.get("cached_input_tokens", 0) > a.get("input_tokens", 0):
            raise ValueError("cache_exceeds_input")
        if row["event_type"] == "scheduler.decision":
            cand = a.get("candidate_actions", [])
            ids = {c["action_id"] for c in cand}
            if len(ids) != len(cand):
                raise ValueError("duplicate_action")
            if a["set_coverage"] == "complete":
                feasible = set(a["feasible_actions"])
                choice = a["selected_action"]
                if not feasible <= ids or choice not in feasible:
                    raise ValueError("invalid_selection")
                if a["observed_state"]["as_of"] > a["decision_time"]:
                    raise ValueError("future_state")
                if a["logging_mode"] == "randomized":
                    ps = {c["action_id"]: c.get("probability", -1) for c in cand}
                    if (
                        abs(math.fsum(ps.values()) - 1) > 1e-9
                        or ps[choice] != a["randomization_probability"]
                        or any(v < 0 or k not in feasible and v != 0 for k, v in ps.items())
                    ):
                        raise ValueError("invalid_probability")
        scopes.add(tuple(row[k] for k in ["workspace_id", "project_id", "run_id"]))
        key = row["event_id"]
        if key in events and events[key] != row:
            raise ValueError("event_id_conflict")
        src = row["source"]
        if "seq" in src:
            pos = (src["producer_id"], src["session_id"], src["seq"])
            if sequences.setdefault(pos, key) != key:
                raise ValueError("source_sequence_conflict")
        events[key] = row
    if len(scopes) != 1:
        raise ValueError("expected_one_run")
    digest = hashlib.sha256(stable(events).encode()).hexdigest()
    ordered = sorted(
        events.values(),
        key=lambda r: (
            r["timestamp"],
            r["source"]["producer_id"],
            r["source"]["session_id"],
            r["source"].get("seq", 2**53),
            r["event_id"],
        ),
    )
    return ordered, digest
