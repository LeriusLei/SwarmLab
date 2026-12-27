"""Paired, bounded, barrier-synchronous multi-agent research runner."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import heapq
import json
import multiprocessing as mp
import os
from pathlib import Path
import platform
import random
import tempfile
from time import perf_counter_ns as tick, time_ns, get_clock_info

from .jobshop import benchmarks, network, worker, solve, witness, require, PIN

POLICIES = ("fifo", "tail")
VERSION = "marow.lab.1"


def pack(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(obj):
    return hashlib.sha256(pack(obj)).hexdigest()


def code_id():
    return hashlib.sha256(
        b"\0".join(
            Path(__file__).with_name(f).read_bytes().replace(b"\r\n", b"\n")
            for f in ("lab.py", "jobshop.py")
        )
    ).hexdigest()


def publish(path, data):
    # The final file becomes visible only after fsync. Do not replace an existing pair.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
    try:
        with name.open("wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        install(name, path)
    finally:
        name.unlink(missing_ok=True)


def install(name, path):
    if os.name == "nt":
        os.rename(name, path)
    else:
        os.link(name, path)


def metadata(cases, seeds, agents, workers, layers, explore):
    known = benchmarks()
    require(
        cases and len(set(cases)) == len(cases) and all(c in known for c in cases),
        "unknown_or_duplicate_case",
    )
    require(
        seeds
        and len(seeds) <= 512
        and len(set(seeds)) == len(seeds)
        and all(type(s) is int and 0 <= s < 2**31 for s in seeds),
        "invalid_seeds",
    )
    require(
        all(type(v) is int for v in [agents, workers, layers, explore])
        and 8 <= agents <= 16384
        and 1 <= workers <= min(32, agents)
        and 2 <= layers <= min(64, agents // 2)
        and agents % layers == 0
        and 0 <= explore <= 100,
        "invalid_agents_workers_layers_or_exploration",
    )
    return dict(
        schema=VERSION,
        cases=cases,
        seeds=seeds,
        agents=agents,
        workers=workers,
        layers=layers,
        explore=explore,
        policies=list(POLICIES),
        code=code_id(),
        data=PIN,
        environment=dict(
            python=platform.python_version(),
            os=platform.system(),
            cpus=os.cpu_count(),
            start="spawn",
            perf_resolution_s=get_clock_info("perf_counter").resolution,
            cpu_resolution_s=get_clock_info("process_time").resolution,
        ),
    )


def read_plan(root, resume=False):
    path = root / "plan.json"
    require(path.stat().st_size < 64000, "large_plan")
    doc = json.loads(path.read_bytes())
    plan = doc["plan"]
    expect = metadata(
        *(plan[k] for k in ("cases", "seeds", "agents", "workers", "layers", "explore"))
    )
    if not resume:
        expect["environment"] = plan["environment"]
    require(digest(plan) == doc["sha256"] and pack(plan) == pack(expect), "plan_or_engine_mismatch")
    return plan


def blocks(plan):
    # Alternate order within case. Rotate starting policy across cases.
    for j, s in enumerate(plan["seeds"]):
        for i, c in enumerate(plan["cases"]):
            yield c, s, POLICIES[::-1] if (i + j) % 2 else POLICIES


def pair_file(root, c, s):
    return root / f"{c}-{s}.json.gz"


class Dispatch:
    """Replayable priority queue, dense random-access ready pool and DAG frontier."""

    def __init__(self, nodes, seed, policy, explore):
        self.policy = policy
        self.eps = explore / 100
        self.rng = random.Random(seed + 2**40)
        self.nodes = nodes
        self.pending = [len(x["parents"]) for x in nodes]
        self.children = [[] for _ in nodes]
        self.pool = []
        self.pos = {}
        self.heap = []
        self.count = 0
        self.ready_at = {}
        for node in nodes:
            for parent in node["parents"]:
                self.children[parent].append(node["id"])
        self.admit([i for i, n in enumerate(self.pending) if not n], 0)

    def admit(self, ids, t):
        for i in sorted(ids):
            self.pos[i] = len(self.pool)
            self.pool.append(i)
            self.ready_at[i] = t
            priority = 0 if self.policy == "fifo" else -self.nodes[i]["tail"]
            heapq.heappush(self.heap, (priority, t, i))

    def choose(self):
        while self.heap[0][-1] not in self.pos:
            heapq.heappop(self.heap)
        top = self.heap[0][-1]
        k = len(self.pool)
        i = self.rng.choice(self.pool) if self.rng.random() < self.eps else top
        p = (1 - self.eps if i == top else 0) + self.eps / k
        idx = self.pos.pop(i)
        last = self.pool.pop()
        if idx < len(self.pool):
            self.pool[idx] = last
            self.pos[last] = idx
        self.count += 1
        return dict(id=i, ready=self.ready_at[i], options=k, greedy=top, prob=p)

    def release(self, rows, t):
        new = []
        for row in rows:
            for child in self.children[row["id"]]:
                self.pending[child] -= 1
                if not self.pending[child]:
                    new.append(child)
        self.admit(new, t)


def execute(pool, plan, nodes, case, seed, policy):
    q = Dispatch(nodes, seed, policy, plan["explore"])
    results = {}
    workers = {}
    waves = []
    origin = tick()
    while q.pool:
        # Freeze the entire batch before observing any outcome from it.
        rows = [q.choose() for _ in range(min(len(q.pool), plan["workers"]))]
        chosen = tick() - origin
        futures = []
        for row in rows:
            node = nodes[row["id"]]
            messages = [results[p] for p in node["parents"]]
            row["sent"] = tick() - origin
            futures.append(pool.submit(worker, case["jobs"], node, messages))
        for row, f in zip(rows, futures):
            pid, start, end, cpu, solution = f.result()
            row.update(
                worker=workers.setdefault(pid, len(workers)),
                start=start - origin,
                end=end - origin,
                cpu=cpu,
                solution=solution,
            )
            results[row["id"]] = solution
        commit = tick() - origin
        waves.append(dict(chosen=chosen, commit=commit, rows=rows))
        q.release(rows, commit)
    return dict(policy=policy, waves=waves)


def verify_run(plan, nodes, case, seed, run, deep=False):
    q = Dispatch(nodes, seed, run["policy"], plan["explore"])
    results = {}
    order = []
    workers = {}
    last = 0
    for wave in run["waves"]:
        rows = wave["rows"]
        chosen = wave["chosen"]
        commit = wave["commit"]
        require(
            type(chosen) is int
            and type(commit) is int
            and last <= chosen < commit
            and len(rows) == min(len(q.pool), plan["workers"]) > 0,
            "invalid_wave",
        )
        sent = chosen
        for row in rows:
            expected = q.choose()
            require(pack({k: row[k] for k in expected}) == pack(expected), "invalid_dispatch")
            i = row["id"]
            node = nodes[i]
            require(
                all(type(row[k]) is int for k in ("sent", "start", "end", "cpu", "worker"))
                and 0 <= row["worker"] < plan["workers"]
                and 0 <= row["cpu"]
                and row["ready"]
                <= last
                <= sent
                <= row["sent"]
                <= row["start"]
                <= row["end"]
                <= commit,
                "invalid_clock_or_slot",
            )
            sent = row["sent"]
            workers.setdefault(row["worker"], []).append((row["start"], row["end"]))
            msgs = [results[p] for p in node["parents"]]
            sol = row["solution"]
            witness(case, sol)
            require(not msgs or sol[0] <= min(msgs)[0], "lost_parent")
            if deep:
                require(solve(case["jobs"], node, msgs) == sol, "solve_replay_mismatch")
            results[i] = sol
            order.append(i)
        q.release(rows, commit)
        last = commit
    require(sorted(order) == list(range(len(nodes))) and not q.pool, "incomplete_graph")
    for slots in workers.values():
        slots.sort()
        require(all(a[1] <= b[0] for a, b in zip(slots, slots[1:])), "slot_overlap")
    return results


def verify_pair(plan, case, key, data, deep=False):
    c, s, order = key
    require(
        data["plan"] == digest(plan)
        and data["case"] == c
        and data["seed"] == s
        and [x["policy"] for x in data["runs"]] == list(order)
        and type(data["attempt"]) is int,
        "invalid_pair",
    )
    nodes = network(s, plan["agents"], plan["layers"])
    require(pack(data["graph"]) == pack(nodes), "invalid_graph")
    results = [verify_run(plan, nodes, case, s, r, deep) for r in data["runs"]]
    require(results[0] == results[1], "paired_output_mismatch")


def read_pair(root, plan, case, key, deep=False):
    c, s, _ = key
    limit = plan["agents"] * 2400 + 10000
    with gzip.open(pair_file(root, c, s), "rb") as f:
        raw = f.read(limit + 1)
    require(len(raw) <= limit, "large_pair")
    doc = json.loads(raw)
    data = doc["pair"]
    require(doc["sha256"] == digest(data), "checksum_mismatch")
    verify_pair(plan, case, key, data, deep)
    require(
        (root / f'{c}-{s}-{data["attempt"]}.start').read_bytes() == digest(plan).encode(),
        "attempt_mismatch",
    )
    return data


def archive(root, deep=False):
    plan = read_plan(root)
    cases = benchmarks()
    for key in blocks(plan):
        yield read_pair(root, plan, cases[key[0]], key, deep)


def warm(barrier):
    barrier.wait(timeout=60)


def collect(root, plan, resume=False):
    if resume:
        require(read_plan(root, True) == plan, "resume_plan_mismatch")
    else:
        root.mkdir(parents=True, exist_ok=False)
        publish(root / "plan.json", pack(dict(plan=plan, sha256=digest(plan))))
    cases = benchmarks()
    pending = []
    for key in blocks(plan):
        c, s, _ = key
        if pair_file(root, c, s).exists():
            read_pair(root, plan, cases[c], key)
        else:
            pending.append(key)
    if not pending:
        return
    ctx = mp.get_context("spawn")
    w = plan["workers"]
    with ProcessPoolExecutor(
        w, mp_context=ctx, initializer=warm, initargs=(ctx.Barrier(w),)
    ) as pool:
        # Submit together to ensure every worker clears the startup barrier.
        for f in [pool.submit(os.getpid) for _ in range(w)]:
            f.result(timeout=75)
        for key in pending:
            c, s, order = key
            attempt = time_ns()
            publish(root / f"{c}-{s}-{attempt}.start", digest(plan).encode())
            nodes = network(s, plan["agents"], plan["layers"])
            runs = [execute(pool, plan, nodes, cases[c], s, p) for p in order]
            pair = dict(plan=digest(plan), case=c, seed=s, graph=nodes, runs=runs, attempt=attempt)
            verify_pair(plan, cases[c], key, pair)
            raw = pack(dict(pair=pair, sha256=digest(pair)))
            publish(pair_file(root, c, s), gzip.compress(raw, compresslevel=6, mtime=0))
            print(
                f"{c} seed={s} OK",
                *(f"{r['policy']}={r['waves'][-1]['commit']/1e6:.1f}ms" for r in runs),
                flush=True,
            )


def decisions(pair, plan, include_candidates=False):
    """Pre-action features use only graph, committed outcomes and earlier reservations."""
    graph = pair["graph"]
    for run in pair["runs"]:
        q = Dispatch(graph, pair["seed"], run["policy"], plan["explore"])
        best = {}
        for number, wave in enumerate(run["waves"]):
            for slot, row in enumerate(wave["rows"]):
                item = dict(
                    case=pair["case"],
                    seed=pair["seed"],
                    policy=run["policy"],
                    wave=number,
                    slot=slot,
                    chosen=wave["chosen"],
                    commit=wave["commit"],
                    **(graph[row["id"]] | row),
                )
                item["input_best"] = min((best[p] for p in item["parents"]), default=None)
                if include_candidates:
                    item["candidates"] = sorted(q.pool)
                item["plan_sha256"] = pair["plan"]
                item["attempt_ns"] = pair["attempt"]
                q.choose()
                yield item
            for row in wave["rows"]:
                best[row["id"]] = row["solution"][0]
            q.release(wave["rows"], wave["commit"])


def export(root, out, candidates):
    plan = read_plan(root)
    require(out.suffix == ".jsonl", "use_jsonl")
    with tempfile.NamedTemporaryFile(dir=out.parent, delete=False) as f:
        name = Path(f.name)
    try:
        with name.open("wb") as f:
            for pair in archive(root):
                for item in decisions(pair, plan, candidates):
                    f.write(pack(item) + b"\n")
            f.flush()
            os.fsync(f.fileno())
        install(name, out)
    finally:
        name.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser(description="MAROW cooperative scheduling lab")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "resume", "verify", "export"):
        p = sub.add_parser(name)
        p.add_argument("root", type=Path)
        if name == "run":
            p.add_argument("--cases", nargs="+", default=["ft10", "la16", "abz5"])
            p.add_argument("--seeds", nargs="+", type=int, default=[17, 29])
            for field, default in dict(agents=256, workers=4, layers=4, explore=0).items():
                p.add_argument("--" + field, type=int, default=default)
        if name == "verify":
            p.add_argument("--deep", action="store_true")
        if name == "export":
            p.add_argument("-o", type=Path, required=True)
            p.add_argument("--candidates", action="store_true")
    args = ap.parse_args()
    root = args.root
    try:
        if args.cmd == "run":
            collect(
                root,
                metadata(
                    args.cases, args.seeds, args.agents, args.workers, args.layers, args.explore
                ),
            )
        elif args.cmd == "resume":
            collect(root, read_plan(root, True), True)
        elif args.cmd == "export":
            export(root, args.o, args.candidates)
        else:
            total = sum(1 for _ in archive(root, args.deep))
            print(
                total,
                "verified pairs,",
                len(list(root.glob("*.start"))) - total,
                "uncommitted attempts",
            )
    except (
        ValueError,
        OSError,
        EOFError,
        KeyError,
        IndexError,
        TypeError,
        OverflowError,
        RecursionError,
    ) as e:
        ap.error(str(e) if type(e) is ValueError else type(e).__name__)


if __name__ == "__main__":
    main()
