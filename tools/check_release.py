"""Exercise only a freshly built, local distribution from a reviewed Git index."""

from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def main():
    with TemporaryDirectory(prefix="Swarmlab test ") as folder:
        base = Path(folder)
        archive = base / "Swarmlab.zip"
        python = [sys.executable, "-E", "-B", "-S"]
        subprocess.run(
            [*python, "tools/distribution.py", "--zip", str(archive)], cwd=ROOT,
            check=True, timeout=180,
        )
        expected = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
        names = {"Swarmlab/" + s.decode("ascii") for s in expected.split(b"\0") if s}
        with ZipFile(archive) as package:
            if set(package.namelist()) != names or len(package.infolist()) != len(names):
                raise SystemExit("Package contents do not match the reviewed index")
            package.extractall(base)
        project = base / "Swarmlab"
        # Test the actual checkout-independent launcher with no browser or network.
        if os.name == "nt":
            launcher = ["cmd.exe", "/d", "/c", "Start-Swarmlab.cmd"]
        else:
            launcher = ["sh", "start-swarmlab.sh"]
        subprocess.run([*launcher, "--version"], cwd=project, check=True,
                       stdin=subprocess.DEVNULL, timeout=45)
        subprocess.run(
            [*python, "-m", "swarmlab.studio", "--doctor", "--data-dir", str(base / "check")],
            cwd=project, check=True, timeout=180,
        )
        if any((base / "check").iterdir()):
            raise SystemExit("Self-test left study files behind")


if __name__ == "__main__":
    main()
