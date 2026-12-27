"""Create a portable build from the reviewed Git index. No worktree discovery."""

import argparse
import hashlib
from pathlib import Path
import re
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "SHA256SUMS.txt"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def files():
    # The index must be explicitly staged and reviewed by the maintainer.
    objects = {}
    for entry in git("ls-files", "--stage", "-z").split(b"\0"):
        if not entry:
            continue
        meta, raw = entry.split(b"\t", 1)
        mode, oid, stage = meta.decode("ascii").split()
        key = raw.decode("ascii")
        if (mode not in ("100644", "100755") or stage != "0"
                or not re.fullmatch(r"[-A-Za-z0-9_./]+", key)
                or key.split("/")[0] in ("out", ".local", "captures", ".venv", "node_modules")
                or Path(key).name.lower().startswith((".env", "api.txt", "out-capture"))
                or key.lower().endswith((".log", ".pem", ".key", ".sqlite"))):
            raise SystemExit("Unexpected index entry. Review staged files.")
        if key != MANIFEST:
            objects[key] = (mode, oid)
    if "swarmlab/runtime.py" not in objects:
        raise SystemExit("Stage the project before packaging.")
    process = subprocess.Popen(
        ["git", "cat-file", "--batch"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    with process:
        for key, (mode, oid) in sorted(objects.items()):
            process.stdin.write((oid + "\n").encode("ascii"))
            process.stdin.flush()
            actual, kind, size = process.stdout.readline().split()
            if actual.decode() != oid or kind != b"blob":
                raise SystemExit("Invalid Git object")
            content = process.stdout.read(int(size))
            if len(content) != int(size) or process.stdout.read(1) != b"\n":
                raise SystemExit("Incomplete Git object")
            yield key, mode, content
        process.stdin.close()
    if process.returncode:
        raise SystemExit("Git failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", action="store_true", help="Refresh the tracked checksum list")
    parser.add_argument("--zip", type=Path, help="Create a new file without replacing a prior build")
    args = parser.parse_args()
    entries = list(files())
    manifest = "".join(
        hashlib.sha256(data).hexdigest() + "  " + key + "\n" for key, _, data in entries
    ).encode("ascii")
    if args.manifest:
        (ROOT / MANIFEST).write_bytes(manifest)
    if (ROOT / MANIFEST).read_bytes() != manifest:
        raise SystemExit("Manifest differs from staged content.")
    if args.zip:
        if git("show", ":" + MANIFEST) != manifest:
            raise SystemExit("Stage the checksum file before building.")
        with ZipFile(args.zip, "x") as archive:
            for key, mode, data in entries + [(MANIFEST, "100644", manifest)]:
                info = ZipInfo("Swarmlab/" + key)
                info.create_system = 3
                info.external_attr = int(mode, 8) << 16
                archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=7)
        with args.zip.open("rb") as handle:
            print(hashlib.file_digest(handle, "sha256").hexdigest(), args.zip.name)
    print(len(entries), "checked files")


if __name__ == "__main__":
    main()
