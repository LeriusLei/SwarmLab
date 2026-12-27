"""Project public MAST logs into metadata for the offline reader."""

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

REPO = "https://github.com/multi-agent-systems-failure-taxonomy/MAST"
REVISION = "a70542e541b2104ef8fcd785778179e173fb8d70"
FORMAT = "marow.mast.1"
MAX_LOG_BYTES = 2_000_000
CHAT_HEADER = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) [A-Z]+\] (.*)$")
CHAT_ROLES = {
    "Chief Executive Officer": "CEO",
    "Chief Technology Officer": "CTO",
    "Programmer": "Programmer",
    "Code Reviewer": "Reviewer",
    "Software Test Engineer": "Test Engineer",
    "Counselor": "Counselor",
}
CHAT_KINDS = {
    "**[Preprocessing]**": "预处理",
    "**[Seminar Conclusion]**": "讨论小结",
    "**[Test Reports]**": "测试报告",
    "**[Post Info]**": "交付记录",
    "**[OpenAI_Usage_Info Receive]**": "模型用量回执",
}
MAGENTIC_MESSAGE = re.compile(
    r"^-{10} (user|MagenticOneOrchestrator|WebSurfer|FileSurfer|ComputerTerminal|Assistant) -{10}$"
)
USAGE_FIELD = re.compile(r"^\s*(prompt_tokens|completion_tokens|total_tokens): (\d{1,9})\s*$")
IDENTIFIER = re.compile(r"[a-zA-Z][a-zA-Z0-9_ -]{0,47}")
ANNOTATIONS = {
    "Unaware of stopping conditions": "未识别停止条件",
    "Ignoring good suggestions from other agent": "忽略其他智能体的合理建议",
    "No attempt to verify outcome": "未尝试验证结果",
    "Evaluator agent fails to be critical": "评估智能体审查不足",
    "Invented content": "编造内容",
}


def chatdev(text):
    events, start = [], None
    lines = text.splitlines()
    for i, line in enumerate(lines):
        match = CHAT_HEADER.fullmatch(line)
        if not match:
            continue
        stamp, label = match.groups()
        at = datetime.strptime(stamp, "%Y-%d-%m %H:%M:%S")
        if start is None:
            start = at
        actor, sep, marker = label.partition(": ")
        role = CHAT_ROLES.get(actor) if sep and marker.startswith("**[Start Chat]**") else None
        event = next(
            (kind for prefix, kind in CHAT_KINDS.items() if label.startswith(prefix)), None
        )
        if not role and not event:
            continue
        row = dict(
            kind="开始角色讨论" if role else event,
            actor=role,
            at=int((at - start).total_seconds()) * 1000,
            line=i + 1,
        )
        if event == "模型用量回执":
            values = {}
            for following in lines[i + 1 : i + 11]:
                if CHAT_HEADER.fullmatch(following):
                    break
                match = USAGE_FIELD.fullmatch(following)
                if match:
                    values[match[1]] = int(match[2])
            if (
                set(values) == {"prompt_tokens", "completion_tokens", "total_tokens"}
                and values["prompt_tokens"] + values["completion_tokens"] == values["total_tokens"]
            ):
                row.update(input=values["prompt_tokens"], output=values["completion_tokens"])
        events.append(row)
    return events, [], None


def magentic(text):
    events = []
    for i, line in enumerate(text.splitlines(), 1):
        match = MAGENTIC_MESSAGE.fullmatch(line)
        if match:
            speaker = match[1]
            events.append(
                dict(
                    kind="用户输入" if speaker == "user" else "角色消息",
                    actor=None if speaker == "user" else speaker,
                    at=None,
                    line=i,
                )
            )
        elif line.startswith("FINAL ANSWER:") and events:
            events.append(dict(kind="输出最终答案", actor=None, at=None, line=i))
    return events, [], None


def ag2(text):
    entry = json.loads(text)
    events = []
    for offset, row in enumerate(entry["trajectory"]):
        name = row.get("name", "")
        events.append(
            dict(
                kind="角色消息",
                actor=name if IDENTIFIER.fullmatch(name) else None,
                at=None,
                index=offset,
            )
        )
    annotations = [
        dict(original=label, label=translation)
        for label, translation in ANNOTATIONS.items()
        if entry["note"]["options"].get(label) == "yes"
    ]
    correct = entry["other_data"]["correct"]
    if type(correct) is not bool:
        raise ValueError("invalid_ag2_correctness")
    return events, annotations, correct


def read_log(data, origin):
    """Decode one file with a verified Git blob hash from the selected snapshot."""
    path = origin.get("path", "")
    parts = path.split("/")
    if (
        len(data) > MAX_LOG_BYTES
        or origin.get("revision") != REVISION
        or not re.fullmatch(r"traces/[a-zA-Z0-9_./-]+", path)
        or any(p in ("", ".", "..") for p in parts)
    ):
        raise ValueError("invalid_mast_origin")
    raw_hash = hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()
    if raw_hash != origin["blob"]:
        raise ValueError("mast_blob_mismatch")
    text = data.decode("utf-8")
    if len(parts) == 5 and parts[1:3] == ["programdev", "chatdev"] and path.endswith(".log"):
        framework, benchmark, id, parser = "ChatDev", "ProgramDev", parts[3], chatdev
    elif len(parts) == 6 and parts[1] == "MagenticOne_GAIA" and parts[-1] == "console_log.txt":
        framework, benchmark, id, parser = "Magentic-One", "GAIA", parts[3], magentic
    elif len(parts) == 3 and parts[1] == "AG2" and path.endswith("_human.json"):
        framework, benchmark, id, parser = (
            "AG2",
            "数学推理",
            parts[2].removesuffix("_human.json"),
            ag2,
        )
    else:
        raise ValueError("unsupported_mast_source")
    events, annotations, correct = parser(text)
    if not events or len(events) > 2_000:
        raise ValueError("invalid_mast_events")
    for sequence, event in enumerate(events, 1):
        event["id"] = f"s{sequence}"
    return dict(
        source="mast",
        run=id,
        framework=framework,
        benchmark=benchmark,
        digest=hashlib.sha256(data).hexdigest(),
        path=path,
        revision=REVISION,
        events=events,
        annotations=annotations,
        correct=correct,
    )


def load_samples(path):
    with path.open("rb") as f:
        raw = f.read(MAX_LOG_BYTES + 1)
    if len(raw) > MAX_LOG_BYTES:
        raise ValueError("mast_sample_too_large")
    data = json.loads(raw)
    if data["format"] != FORMAT or not 1 <= len(data["runs"]) <= 20:
        raise ValueError("invalid_mast_sample")
    for run in data["runs"]:
        if (
            run["source"] != "mast"
            or run["revision"] != REVISION
            or not run["path"].startswith("traces/")
            or not 1 <= len(run["events"]) <= 2_000
        ):
            raise ValueError("invalid_mast_sample")
    return data["runs"]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("manifest", type=Path, help="Downloaded file paths and pinned upstream blobs")
    ap.add_argument("-o", required=True, type=Path)
    args = ap.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    runs = []
    for entry in manifest:
        with Path(entry["filename"]).open("rb") as f:
            runs.append(read_log(f.read(MAX_LOG_BYTES + 1), entry))
    runs.sort(
        key=lambda run: (("ChatDev", "Magentic-One", "AG2").index(run["framework"]), run["run"])
    )
    with args.o.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(dict(format=FORMAT, runs=runs), f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
