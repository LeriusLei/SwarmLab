"""Keep synthetic harness calls local. A Python guard is not an OS firewall."""

import os
import sys
from pathlib import Path


def isolate():
    keep = {
        "PATH",
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "TEMP",
        "TMP",
        "WINDIR",
        "COMSPEC",
        "LOCALAPPDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMDATA",
        "APPDATA",
        "USERPROFILE",
        "PYTHONUTF8",
    }
    for name in list(os.environ):
        if name.upper() not in keep:
            del os.environ[name]
    state = (Path(__file__).parent.parent / ".local").resolve()
    state.mkdir(exist_ok=True)
    os.environ.update(
        PHOENIX_TELEMETRY_ENABLED="false",
        PHOENIX_WORKING_DIR=str(state / "phoenix"),
        PHOENIX_HOST="127.0.0.1",
        PHOENIX_PORT="18766",
        PHOENIX_GRPC_PORT="18767",
        PHOENIX_ENABLE_AUTH="false",
        PHOENIX_ALLOW_EXTERNAL_RESOURCES="false",
        PHOENIX_DISABLE_AGENT_ASSISTANT="true",
        LANGCHAIN_TRACING_V2="false",
        LANGSMITH_TRACING="false",
        OTEL_SDK_DISABLED="true",
        NO_PROXY="localhost,127.0.0.1,::1",
        DO_NOT_TRACK="1",
        HF_HUB_OFFLINE="1",
    )

    def guard(event, args):
        if event not in ("socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.bind"):
            return
        addr = args[0] if event == "socket.getaddrinfo" else args[-1][0]
        if addr in (None, "localhost", "127.0.0.1", "::1"):
            return
        with (state / "blocked.log").open("a") as file:
            file.write(event + "\n")
        raise PermissionError("non_loopback_denied")

    sys.addaudithook(guard)
