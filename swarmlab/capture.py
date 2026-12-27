"""Opt-in, single-process timing for concurrent agent tasks. No text payloads."""

import json
import threading
import time
from contextlib import contextmanager

LIMIT = 32768
MAX_TOKENS = 1_000_000_000


def _count(n, limit):
    if type(n) is not int or not 0 <= n <= limit:
        raise ValueError("invalid_count")
    return n


class Usage:
    def __init__(self):
        self._counts = None

    def tokens(self, inputs, outputs):
        """Aggregate counts across attempts before calling this once per task."""
        if self._counts is not None:
            raise ValueError("duplicate_usage")
        self._counts = (_count(inputs, MAX_TOKENS), _count(outputs, MAX_TOKENS))


class Capture:
    """Create a new recorder per run. IDs are assigned in readiness order."""

    def __init__(self):
        self._lock = threading.Lock()
        self._origin = time.monotonic_ns()
        self._rows = []
        self._edges = 0

    def _now(self):
        return (time.monotonic_ns() - self._origin) // 1000

    def ready(self, parents=()):
        """Call immediately before enqueueing. Parents must have finished."""
        ids = list(parents)
        with self._lock:
            i = len(self._rows)
            if i >= LIMIT or self._edges + len(ids) > LIMIT * 8:
                raise ValueError("capture_limit")
            for p in ids:
                if self._rows[_count(p, i - 1)][3] is None:
                    raise ValueError("unfinished_parent")
            if len(set(ids)) != len(ids):
                raise ValueError("duplicate_parent")
            self._rows.append([ids, self._now(), None, None, None, None, None])
            self._edges += len(ids)
            return i

    @contextmanager
    def task(self, task_id):
        """Wrap the actual worker body. Exceptions propagate without their text being stored."""
        usage = Usage()
        with self._lock:
            row = self._rows[_count(task_id, len(self._rows) - 1)]
            if row[2] is not None:
                raise ValueError("already_started")
            row[2] = self._now()
        failed = 1
        try:
            yield usage
            failed = 0
        finally:
            with self._lock:
                row[3:] = [self._now(), failed, *(usage._counts or (None, None))]

    def export(self, path):
        """Write a complete snapshot only. Never overwrite an existing file."""
        with self._lock:
            if not self._rows or any(r[3] is None for r in self._rows):
                raise ValueError("incomplete_capture")
            if max(r[3] for r in self._rows) > 2_592_000_000_000:
                raise ValueError("capture_over_30_days")
            data = json.dumps([1, self._rows], separators=(",", ":"))
        with open(path, "x", encoding="ascii") as file:
            file.write(data)
