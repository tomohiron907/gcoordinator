"""
Build gcoordinator/machines/data/orca_index.json.gz from an OrcaSlicer release.

The index lists, for each OrcaSlicer printer, the profile files gcoordinator
must download to resolve the printer, its default filament and its default
process. Run this when moving gcoordinator to a new OrcaSlicer release:

    python tools/build_orca_index.py --tag v2.5.3
    python tools/build_orca_index.py --tag v2.5.3 --profiles /path/to/resources/profiles

Without --profiles, the profiles are sparse-cloned with git into a temporary
directory.
"""

import argparse
import gzip
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gcoordinator.machines.orca import INDEX_PATH, build_index  # noqa: E402

ORCA_GIT = "https://github.com/SoftFever/OrcaSlicer.git"


def clone_profiles(tag, dest):
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", tag,
                    "--filter=blob:none", "--sparse", ORCA_GIT, dest], check=True)
    subprocess.run(["git", "-C", dest, "sparse-checkout", "set", "resources/profiles"], check=True)
    return os.path.join(dest, "resources", "profiles")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", required=True, help="OrcaSlicer git tag, e.g. v2.5.3")
    ap.add_argument("--profiles", help="local resources/profiles of that tag")
    ap.add_argument("--out", default=INDEX_PATH)
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        root = args.profiles or clone_profiles(args.tag, os.path.join(tmp, "orca"))
        index, problems = build_index(root, args.tag)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    raw = json.dumps(index, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    with gzip.GzipFile(args.out, "wb", mtime=0) as f:
        f.write(raw)
    print(f"{len(index['machines'])} machines, {len(raw) / 1024:.0f} KiB json, "
          f"{os.path.getsize(args.out) / 1024:.0f} KiB gz -> {args.out}")
    for p in problems:
        print("  note:", p)


if __name__ == "__main__":
    main()
