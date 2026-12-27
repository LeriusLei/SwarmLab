"""Small, reproducible cooperative job-shop workloads. All IDs are zero based."""

import hashlib
import json
import os
import random
import time
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "datasets/jobshop.json"
PIN = "3958e22c1ae9fe45836101aabcaee58c10ce1735ec39fbfaff9efbc99268a68a"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def benchmarks():
    raw = DATA.read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(raw).hexdigest() == PIN, "changed_benchmark")
    cases = json.loads(raw)
    for case in cases.values():
        n = len(case["jobs"])
        for job in case["jobs"]:
            require(
                sorted(m for m, _ in job) == list(range(n)) and all(d > 0 for _, d in job),
                "invalid_job",
            )
    return cases


def network(seed, n, layers):
    """Every agent gets its own stream, a fixed search budget and explicit parents."""
    rng = random.Random(seed)
    width = n // layers
    nodes = []
    for i in range(n):
        base = (i // width - 1) * width
        pa = [] if i < width else sorted({i - width, base + rng.randrange(width)})
        nodes.append(
            dict(id=i, parents=pa, draw=rng.getrandbits(53), work=rng.randint(6, 24), tail=0)
        )
    for node in reversed(nodes):
        node["tail"] += node["work"]
        for p in node["parents"]:
            nodes[p]["tail"] = max(nodes[p]["tail"], node["tail"])
    return nodes


def score(jobs, order):
    """Append operations to machine queues in priority-list order."""
    n = len(jobs)
    machine, finish, step = [0] * n, [0] * n, [0] * n
    for j in order:
        m, d = jobs[j][step[j]]
        step[j] += 1
        finish[j] = machine[m] = max(finish[j], machine[m]) + d
    return max(finish)


def witness(case, solution):
    """Independently reconstruct job chains and check machine interval exclusion."""
    jobs = case["jobs"]
    n = len(jobs)
    obj, seq = solution
    require(
        type(obj) is int
        and type(seq) is str
        and len(seq) == n * n
        and all(seq.count(str(j)) == n for j in range(n)),
        "invalid_witness",
    )
    by_job = [[] for _ in jobs]
    by_machine = [[] for _ in jobs]
    for code in seq:
        j = int(code)
        job = by_job[j]
        m, d = jobs[j][len(job)]
        line = by_machine[m]
        start = max(job[-1][1] if job else 0, line[-1][1] if line else 0)
        job.append([start, start + d, m])
        line.append([start, start + d, j])
    for row in by_job + by_machine:
        require(len(row) == n and all(x[1] <= y[0] for x, y in zip(row, row[1:])), "overlap")
    require(max(row[-1][1] for row in by_machine) == obj >= case["optimum"], "invalid_objective")
    return by_machine


def solve(jobs, node, messages):
    """Explore random interleavings, then refine the strongest upstream proposal."""
    rng = random.Random(node["draw"])
    n = len(jobs)
    best = min(messages) if messages else None
    for _ in range(node["work"]):
        if not messages:
            # Shuffle jobs within each round to diversify feasible starts.
            seq = []
            for _op in range(n):
                seq.extend(rng.sample(range(n), n))
        else:
            seq = list(map(int, best[1]))
            a, b = rng.sample(range(n * n), 2)
            seq.insert(b, seq.pop(a))
        val = score(jobs, seq)
        if best is None or val < best[0]:
            best = [val, "".join(map(str, seq))]
    return best


def worker(jobs, node, messages):
    start = time.perf_counter_ns()
    cpu = time.process_time_ns()
    sol = solve(jobs, node, messages)
    used = time.process_time_ns() - cpu
    return os.getpid(), start, time.perf_counter_ns(), used, sol
