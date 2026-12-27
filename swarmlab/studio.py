"""Offline research reader and optional local job-shop runner. No model credentials."""

import argparse
import os
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import shutil
import stat
import sys
import threading
import webbrowser
from zipfile import ZipFile

if __name__ == "__main__" and sys.version_info < (3, 11):
    sys.exit("Install Python 3.11+ for new studies or open RESEARCH.html offline.")

from . import lab, protocol, scale, team, evidence, runtime
from .lab_report import project_bundle
from .report_page import render
from .jobshop import require

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ("datasets/frozen-1.zip", "datasets/frozen-4.zip")
SCALE = "datasets/scale-study.zip"
STATIC = ("PAIRED.html", "TEAM.html", "Swarmlab.html", "LAB.html", *FROZEN, SCALE)

ID = re.compile("[a-f0-9]{16}")


def example(root):
    result = team.verify(root)
    from .contract import load

    rows = load(root / "events.jsonl")

    def span(role):
        records = [e for e in rows if e.get("task_id") == role]

        def at(kind):
            return (
                next(e["source"]["mono_us"] for e in records if e["event_type"] == kind)
                - rows[0]["source"]["mono_us"]
            )

        return [
            at("task.ready"),
            at("task.started"),
            at("task.completed" if result["orders"][role] else "task.failed"),
        ]

    return dict(
        **result,
        wall=next(
            x["source"]["mono_us"]
            for x in rows
            if x["event_type"] in ("run.failed", "run.completed")
        )
        - rows[0]["source"]["mono_us"],
        lanes={role: span(role) for role in team.ROLES},
        calls=sum(e["event_type"] == "model.request" for e in rows),
        tokens=sum(
            e["attributes"].get(k, 0)
            for e in rows
            if e["event_type"] == "model.response"
            for k in ("input_tokens", "output_tokens")
        ),
        slots=json.loads((root / "plan.json").read_bytes())["slots"],
        digest=(root / "SHA256").read_text("ascii"),
    )


def sample(path):
    with ZipFile(ROOT / path) as z:
        doc = json.loads(z.read("protocol.json"))
    return dict(
        doc=doc,
        raw=lab.pack(doc).decode(),
        result=protocol.verify_bundle(ROOT / path),
        archive_sha256=evidence.path_digest(ROOT / path),
        url=path,
        status="done",
        sha=lab.digest(doc),
    )


def paired_snapshot():
    views = [project_bundle(ROOT / path, study_id=f"demo{i}") for i, path in enumerate(FROZEN)]
    return render([], views)


def snapshot():
    data = dict(
        teams=[example(ROOT / "datasets" / ("team-" + name)) for name in ("deepseek", "local")],
        jobs=team.JOBS,
        studies=[sample(p) for p in FROZEN],
        scale=scale.verify(ROOT / SCALE),
    )

    def asset(ext):
        return Path(__file__).with_suffix("." + ext).read_text("utf8")

    assets = Path(__file__).parent
    prefs = (assets / "preferences.js").read_text("utf8")
    script = (
        prefs
        + "\nconst db="
        + lab.pack(data).decode().replace("<", r"\u003c")
        + ";\n"
        + asset("js")
    )
    for name in ("capture.js", "runs.js"):
        script += "\n" + (assets / name).read_text("utf8")
    script += "\n" + Path(__file__).with_name("studio_scale.js").read_text("utf8")
    sha = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return (
        asset("html")
        .replace(
            "@css@", asset("css") + "\n" + Path(__file__).with_name("brand.css").read_text("utf8")
        )
        .replace("@brand@", Path(__file__).with_name("brand.html").read_text("utf8"))
        .replace("@sha@", sha)
        .replace("@script@", script)
    )


def bounded(args):
    require(set(args) == {"agents", "workers", "seeds", "cases", "primary_pct"}, "fields")
    require(
        type(args["agents"]) is int
        and args["agents"] in (16, 64, 128, 256, 512, 1024, 2048, 4096, 8192)
        and type(args["workers"]) is int
        and args["workers"] in (1, 2, 4),
        "capacity",
    )
    require(
        type(args["seeds"]) is list
        and 1 <= len(args["seeds"]) <= 8
        and type(args["cases"]) is list
        and len(args["cases"]) <= 4,
        "limit",
    )
    require(type(args["primary_pct"]) is int and 1 <= args["primary_pct"] <= 100, "budget")
    require(args["agents"] * len(args["seeds"]) * len(args["cases"]) <= 32768, "study_work_limit")
    lab.metadata(args["cases"], args["seeds"], args["agents"], args["workers"], 4, 10)
    return args


def preview(args):
    """Predict first-commit coverage from the frozen workload generator, without solving."""
    bounded(args)
    total_pairs = len(args["cases"]) * len(args["seeds"])
    missing = dict.fromkeys(lab.POLICIES, 0)
    both = full_pct = 0
    for seed in args["seeds"]:
        nodes = lab.network(seed, args["agents"], 4)
        total = sum(node["work"] for node in nodes)
        cap = total * args["primary_pct"] // 100
        first = {}
        for policy in lab.POLICIES:
            dispatch = lab.Dispatch(nodes, seed, policy, 10)
            first[policy] = sum(
                nodes[dispatch.choose()["id"]]["work"]
                for _ in range(min(args["workers"], len(dispatch.pool)))
            )
            if first[policy] > cap:
                missing[policy] += len(args["cases"])
        # The workload and first dispatch are shared across instances for each seed.
        needed = max(first.values())
        if needed <= cap:
            both += len(args["cases"])
        full_pct = max(full_pct, (100 * needed + total - 1) // total)
    return dict(planned=total_pairs, both=both, missing=missing, minimum_pct=full_pct)


def storage_path(base):
    """Leave room for the nested evidence snapshot on legacy Windows installations."""
    path = base.resolve()
    if os.name == "nt" and len(str(path)) > 145 and not str(path).startswith("\\\\"):
        return Path("\\\\?\\" + str(path))
    return path


def ordinary(path):
    info = path.lstat()
    return not (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


class Registry:
    def __init__(self, base):
        base = storage_path(base)
        self.base = base
        base.mkdir(exist_ok=True, parents=True)
        self.lock = threading.Lock()
        self.busy = None
        self.closing = False
        self.worker = None
        self.viewer = threading.BoundedSemaphore(1)
        self.records = {}
        # A damaged or unrelated entry must not prevent access to healthy studies.
        def modified(path):
            try:
                return path.lstat().st_mtime_ns
            except OSError:
                return 0

        for root in sorted(base.iterdir(), key=modified):
            if ID.fullmatch(root.name):
                try:
                    require(ordinary(root) and ordinary(root / "study"), "linked_study")
                    doc = protocol.read(root)
                    item = self.register(root, doc)
                    if self.archive(root.name).exists():
                        require(ordinary(self.archive(root.name)), "linked_archive")
                        item.update(
                            result=protocol.verify_bundle(self.archive(root.name), item["sha"]),
                            archive_sha256=evidence.path_digest(self.archive(root.name)),
                            status="done",
                        )
                    elif (root / "running.lock").exists():
                        item.update(status="interrupted" if runtime.abandoned(root) else "locked")
                    elif any((root / "study").glob("*.start")):
                        item.update(status="failed")
                    if item["status"] in ("frozen", "interrupted", "failed"):
                        try:
                            protocol.read(root, item["sha"], resume=True)
                        except ValueError:
                            item.update(status="incompatible")
                except Exception:
                    self.records[root.name] = dict(id=root.name, status="invalid")

    def register(self, root, doc):
        plan = doc["plan"]
        args = {k: plan[k] for k in ("agents", "workers", "seeds", "cases")}
        bounded(dict(args, primary_pct=doc["primary_pct"]))
        require(plan["layers"] == 4 and plan["explore"] == 10, "runner_config")
        item = dict(
            id=root.name,
            doc=doc,
            raw=lab.pack(doc).decode(),
            status="frozen",
            sha=lab.digest(doc),
            url=f"download/{root.name}.zip",
        )
        self.records[root.name] = item
        return item

    def archive(self, key):
        return self.base / (key + ".zip")

    def create(self, args):
        with self.lock:
            require(not self.closing, "server_stopping")
            key = secrets.token_hex(8)
            root = self.base / key
            sha = protocol.freeze(root, **bounded(args))
            return self.register(root, protocol.read(root, sha)).copy()

    def close(self):
        with self.lock:
            self.closing = True
            worker = self.worker
        if worker and worker.is_alive():
            print("Waiting for the active study to finish...", flush=True)
            worker.join()

    def start(self, key, sha, recover=False):
        with self.lock:
            require(type(key) is str and ID.fullmatch(key), "invalid_id")
            item = self.records[key]
            require(
                not self.closing and not self.busy and item["sha"] == sha
                and item["status"] in (("interrupted",) if recover else ("frozen", "failed")),
                "cannot_run",
            )
            if recover:
                runtime.recover(self.base / key, sha)
            self.busy = key
            item["status"] = "running"
            self.worker = threading.Thread(target=self.work, args=(key, sha), daemon=False)
            try:
                self.worker.start()
            except RuntimeError as err:
                self.busy = None
                item["status"] = "failed"
                raise ValueError("worker_start_failed") from err

    def work(self, key, sha):
        try:
            root = self.base / key
            protocol.run(root, sha)
            result = protocol.export(root, self.archive(key), sha)
            update = dict(
                status="done", result=result, archive_sha256=evidence.path_digest(self.archive(key))
            )
        except Exception as e:
            print("study", key, type(e).__name__, flush=True)
            update = dict(status="locked" if (root / "running.lock").exists() else "failed")
        with self.lock:
            self.records[key].update(update)
            self.busy = None

    def completed(self, key):
        with self.lock:
            item = self.records.get(key)
            if item and item["status"] == "done":
                return item.copy()
        return None

    def report(self, item):
        key = item["id"]
        with self.viewer:
            path = self.archive(key)
            require(ordinary(path), "linked_archive")
            view = project_bundle(
                path, expected=item["sha"], archive_sha=item["archive_sha256"], study_id=key
            )
            return render([], [view]).encode("utf8")

    def progress(self, key, item):
        if item["status"] == "done":
            return item["result"]["planned"]
        if item["status"] == "invalid":
            return 0
        return sum(1 for _ in (self.base / key / "study").glob("*.json.gz"))

    def listing(self):
        with self.lock:
            return [
                dict(item, progress=self.progress(key, item))
                for key, item in reversed(list(self.records.items()))
            ]


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(8)
        super().setup()

    def send(self, data, mime="application/json", status=200, attachment=None):
        self.send_response(status)
        for k, v in {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Content-Type": mime,
            "Content-Length": str(data[1] if attachment else len(data)),
        }.items():
            self.send_header(k, v)
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        self.end_headers()
        if attachment:
            shutil.copyfileobj(data[0], self.wfile, 65536)
        else:
            self.wfile.write(data)

    def download(self, path, expected=None):
        try:
            if not ordinary(path):
                raise FileNotFoundError
            handle = path.open("rb")
        except OSError:
            return self.send(b"{}", status=404)
        with handle:
            if expected is not None:
                if hashlib.file_digest(handle, "sha256").hexdigest() != expected:
                    return self.send(b"{}", status=409)
                handle.seek(0)
            return self.send(
                (handle, os.fstat(handle.fileno()).st_size), "application/zip", attachment=path.name
            )

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send(b"{}", status=403)
        route = self.path.partition("?")[0][1:]
        reg = self.server.registry
        if route in ("", "RESEARCH.html"):
            page = self.server.page.replace(
                b'content="offline"', b'content="' + self.server.token.encode() + b'"'
            )
            return self.send(page, "text/html; charset=utf-8")
        if route == "studies":
            if self.headers.get("X-Studio") != self.server.token:
                return self.send(b"{}", status=403)
            return self.send(lab.pack(reg.listing()))
        if route == "MAROW.html":
            route = "Swarmlab.html"
        if route in STATIC:
            if route.endswith(".zip"):
                return self.download(ROOT / route)
            try:
                page = (ROOT / route).read_bytes()
            except OSError:
                return self.send(b"{}", status=404)
            return self.send(page, "text/html; charset=utf-8")
        m = re.fullmatch(r"download/([a-f0-9]{16})\.zip", route)
        if m and (item := reg.completed(m[1])):
            return self.download(reg.archive(m[1]), item["archive_sha256"])
        m = re.fullmatch(r"study-([a-f0-9]{16})\.html", route)
        if m and (item := reg.completed(m[1])):
            try:
                page = reg.report(item)
            except (ValueError, OSError):
                return self.send(
                    (
                        '<!doctype html><meta charset="utf-8"><title>Swarmlab</title>'
                        "<p>证据包无法校验，未打开分析。Evidence verification failed.</p>"
                        '<a href="RESEARCH.html#study">返回调度对照 · Back to scheduling</a>'
                    ).encode("utf8"),
                    "text/html; charset=utf-8",
                    status=409,
                )
            return self.send(page, "text/html; charset=utf-8")
        if route == "favicon.ico":
            return self.send(b"", status=204)
        self.send(b"{}", status=404)

    def do_POST(self):
        if (
            self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != "http://" + self.server.host
            or self.headers.get("X-Studio") != self.server.token
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.send(b"{}", status=403)
        try:
            lengths = self.headers.get_all("Content-Length", [])
            require(len(lengths) == 1 and not self.headers.get("Transfer-Encoding"), "body_framing")
            size = int(lengths[0])
            require(0 < size <= 2048, "size")
            raw = self.rfile.read(size)
            require(len(raw) == size, "incomplete_body")
            body = json.loads(raw, object_pairs_hook=json_object)
            require(type(body) is dict, "invalid")
            reg = self.server.registry
            if self.path == "/preview":
                answer = preview(body)
            elif self.path == "/freeze":
                answer = reg.create(body)
            elif self.path in ("/run", "/recover"):
                require(set(body) == {"id", "sha"}, "fields")
                reg.start(body["id"], body["sha"], recover=self.path == "/recover")
                answer = dict(ok=True)
            else:
                return self.send(b"{}", status=404)
        except (TypeError, KeyError, ValueError, OSError, OverflowError, RecursionError):
            return self.send(b"{}", status=400)
        self.send(lab.pack(answer))


def json_object(items):
    obj = dict(items)
    require(len(obj) == len(items), "duplicate_json_field")
    return obj


class LocalServer(ThreadingHTTPServer):
    def __init__(self, *args):
        self.connections = threading.BoundedSemaphore(16)
        super().__init__(*args)

    def server_close(self):
        super().server_close()
        if hasattr(self, "registry"):
            self.registry.close()
        if hasattr(self, "lease"):
            self.lease.close()

    def process_request(self, request, address):
        if not self.connections.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.connections.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.connections.release()

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, address)


def server(base, port=0):
    app = LocalServer(("127.0.0.1", port), Handler)
    app.host = f"127.0.0.1:{app.server_port}"
    app.token = secrets.token_hex(24)
    try:
        app.page = (ROOT / "RESEARCH.html").read_bytes()
        app.lease = runtime.DirectoryLease(storage_path(base))
        app.registry = Registry(base)
    except BaseException:
        app.server_close()
        raise
    return app


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version="Swarmlab " + runtime.VERSION)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--snapshot", action="store_true")
    mode.add_argument("--doctor", action="store_true", help="Check files and run a temporary solver study")
    p.add_argument("--data-dir", type=Path, help="Private local folder for studies")
    p.add_argument("--open", action="store_true")
    p.add_argument("--port", type=int, default=0)
    args = p.parse_args()
    if not 0 <= args.port <= 65535:
        p.error("Port must be between 0 and 65535.")
    if args.snapshot:
        home = snapshot()
        (ROOT / "PAIRED.html").write_text(paired_snapshot(), encoding="utf8", newline="\n")
        (ROOT / "RESEARCH.html").write_text(home, encoding="utf8", newline="\n")
        return
    try:
        base = storage_path(runtime.study_folder(ROOT, args.data_dir))
        if args.doctor:
            runtime.doctor(ROOT, base)
            return
        local = server(base, args.port)
    except runtime.InUse:
        p.error("This folder is already open. Use the existing window or choose another --data-dir.")
    except (OSError, ValueError, RuntimeError) as err:
        p.error(f"{err}. Check the folder, free space and port, or run with --doctor.")
    with local as app:
        url = "http://" + app.host + "/"
        print(f"Swarmlab {runtime.VERSION} | Studies: {base}", flush=True)
        print(url, flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
