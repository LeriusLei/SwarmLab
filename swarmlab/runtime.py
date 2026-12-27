"""Runtime services outside the frozen solver and evidence sources."""

import hashlib
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import uuid

from . import protocol

VERSION = "0.8.0"


def study_folder(root, explicit=None):
    if explicit is not None:
        return Path(explicit).expanduser()
    legacy = root / "out" / "studio"
    if legacy.is_dir() and any(re.fullmatch("[a-f0-9]{16}", d.name) for d in legacy.iterdir()):
        return legacy
    return Path.home() / ".swarmlab" / "studies"


class InUse(Exception):
    """Another local server owns this study folder."""


class DirectoryLease:
    """One local server per folder. OS locks are released on process exit."""

    def __init__(self, base):
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.handle = (base / ".studio-lease").open("a+b")
        try:
            if os.name == "nt":
                import msvcrt

                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as err:
            self.close()
            raise InUse from err

    def close(self):
        self.handle.close()


def process_gone(pid):
    """Require positive evidence of exit. Uncertainty leaves the run locked."""
    if not 1 <= pid < 2**31:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        api.OpenProcess.restype = wintypes.HANDLE
        api.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = api.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error() == 87  # ERROR_INVALID_PARAMETER
        api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        api.WaitForSingleObject.restype = wintypes.DWORD
        try:
            return api.WaitForSingleObject(handle, 0) == 0  # Signalled only after exit
        finally:
            api.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        return False
    return False


def abandoned(root):
    marker = root / "running.lock"
    try:
        info = marker.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_size > 10
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            return False
        raw = marker.read_bytes()
        return bool(re.fullmatch(rb"[1-9][0-9]{0,9}", raw)) and process_gone(int(raw))
    except OSError:
        return False


def recover(root, sha):
    """Preserve the old marker for audit. Never change a committed solver pair."""
    protocol.read(root, sha, resume=True)
    if not abandoned(root):
        raise ValueError("lock_not_abandoned")
    (root / "running.lock").rename(root / ("abandoned-" + uuid.uuid4().hex + ".lock"))


def verify_distribution(root):
    """Check delivered files for accidental damage. No external trust anchor."""
    checked = set()
    manifest = root / "SHA256SUMS.txt"
    for line in manifest.read_text("ascii").splitlines():
        digest, sep, key = line.partition("  ")
        if (not sep or not re.fullmatch("[0-9a-f]{64}", digest)
                or not re.fullmatch(r"[-A-Za-z0-9_./]+", key)
                or any(p in ("", ".", "..") for p in key.split("/")) or key in checked):
            raise ValueError("Invalid checksum manifest")
        path = root / key
        if not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
            raise ValueError("Missing file: " + key)
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("Changed file: " + key)
        checked.add(key)
    mandatory = {"RESEARCH.html", "LAB.html", "Swarmlab.html", "PAIRED.html", "TEAM.html",
                 "swarmlab/studio.py", "swarmlab/runtime.py", "datasets/jobshop.json",
                 "datasets/frozen-1.zip", "datasets/frozen-4.zip", "datasets/scale-study.zip"}
    if not mandatory <= checked:
        raise ValueError("Incomplete checksum manifest")
    return len(checked)


def smoke(base):
    """Exercise spawn, pair commit, replay verification and export in scratch storage."""
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base, prefix="self-test-") as scratch:
        root = Path(scratch) / "check"
        sha = protocol.freeze(root, cases=["ft06"], seeds=[17], agents=16, workers=2)
        protocol.run(root, sha)
        archive = root.parent / "check.zip"
        result = protocol.export(root, archive, sha)
        if result != protocol.verify_bundle(archive, sha, deep=True):
            raise ValueError("Round trip failed")


def doctor(root, base):
    print(f"Swarmlab {VERSION} | Python {sys.version.split()[0]}", flush=True)
    print(f"OK  {verify_distribution(root)} distribution files", flush=True)
    smoke(base)
    print("OK  local storage, two workers, solver and evidence verification", flush=True)
