"""Temporary loopback Phoenix instance, stopped on success or failure."""

import os
import socket
import sys
import time
import subprocess
from pathlib import Path


def main():
    base = Path(__file__).resolve().parent.parent
    os.chdir(base)
    state = base / ".local"
    state.mkdir(exist_ok=True)
    for port in (18766, 18767):
        with socket.socket() as s:
            s.bind(("127.0.0.1", port))
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with (state / "server.log").open("wb") as log:
        proc = subprocess.Popen(
            [sys.executable, "-B", "-m", "pilot.phoenix_local"],
            stdout=log,
            stderr=log,
            stdin=subprocess.DEVNULL,
            creationflags=flags,
        )
        try:
            for _ in range(120):
                if proc.poll() is not None:
                    raise RuntimeError("Phoenix stopped; inspect .local/server.log")
                with socket.socket() as s:
                    s.settimeout(0.2)
                    if s.connect_ex(("127.0.0.1", 18766)) == 0:
                        break
                time.sleep(0.4)
            else:
                raise TimeoutError("Phoenix startup")
            time.sleep(1)
            if proc.poll() is not None:
                raise RuntimeError("server failed to start")
            from .compare import main as compare

            compare(True)
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    main()
