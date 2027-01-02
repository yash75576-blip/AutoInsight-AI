"""Make the Study A tables again, and compare each file with the private list.

From this folder:  uv run --project ../../backend python remake.py <new folder>

It needs about 1.5 GB of disk space. make_data.py is the exact file that made the data.
"""

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "benchmarks")]

from make_data import start_workers, write_set  # noqa: E402

FINGERPRINT = "5e812d5f00dab8b6bddc1f35cf20752b7ac3971d927d9d8e13f6be8d621824aa"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(folder: Path) -> None:
    listed = HERE / "private-list.json"
    if sha256(listed) != FINGERPRINT:
        raise SystemExit("private-list.json does not match the published fingerprint")
    settings = json.loads((HERE / "settings.json").read_text(encoding="utf-8"))
    with start_workers() as pool:
        for which in ("calibration", "final"):
            write_set(pool, settings, which, settings["secret"], folder / which)
    made = {"settings.json": HERE / "settings.json", "make_data.py": HERE / "make_data.py"}
    made |= {path.relative_to(folder).as_posix(): path for path in folder.glob("*/*")}
    expected = json.loads(listed.read_text(encoding="utf-8"))["files"]
    same = sum(name in made and sha256(made[name]) == value for name, value in expected.items())
    print(f"{same} of {len(expected)} files are exactly the same")
    if same != len(expected) or len(made) != len(expected):
        raise SystemExit("Some files differ. Other library versions can change the last digits")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]).resolve())
