"""
Survey: for how many OrcaSlicer printer profiles can gcoordinator render the
start/end G-code? Uses the same code as GCode(..., machine=...).

    python tools/orca_profile_survey.py --profiles /path/to/OrcaSlicer/resources/profiles
    python tools/orca_profile_survey.py --profiles DIR --json report.json

Without --profiles, the files listed in the bundled index are downloaded
(slow the first time: about 2,000 files).
"""

import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import tempfile  # noqa: E402

from gcoordinator.machines import macro, orca  # noqa: E402
from gcoordinator.machines.profile import MachineProfile  # noqa: E402
from gcoordinator.settings import resolve_settings  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profiles", help="local OrcaSlicer resources/profiles of the indexed tag")
    ap.add_argument("--json", metavar="PATH", help="write the per-machine report as JSON")
    args = ap.parse_args()
    if args.profiles:
        os.environ["GCOORDINATOR_ORCA_PROFILES"] = args.profiles

    # the Orca profiles only, not local start/end G-code files of this computer
    os.environ["GCOORDINATOR_CONFIG_DIR"] = tempfile.mkdtemp(prefix="gcoordinator-survey-")

    index = orca.load_index()
    results = []
    for name, entry in sorted(index["machines"].items()):
        res = {"vendor": entry["vendor"], "machine": name}
        try:
            # the settings in effect with the printer's default filament, process and bed
            resolved = resolve_settings(machine=name)
            profile = resolved.machine
            values = dict(resolved.values, bed_type=resolved.bed_type)
            out = profile.render(values, profile.dummy_print_info(), filament=resolved.filament)
            res.update(status="ok", heats=MachineProfile.start_heats(out["start"]))
        except orca.MachineProfileError as e:
            if isinstance(e.__cause__, macro.MacroError):
                res.update(status=e.__cause__.category, error=str(e.__cause__))
            else:
                res.update(status="load_error", error=str(e))
        except (OSError, ValueError) as e:
            res.update(status="load_error", error=str(e))
        results.append(res)

    total = len(results)
    print(f"OrcaSlicer {index['tag']}: {total} printers")
    for st, c in collections.Counter(r["status"] for r in results).most_common():
        print(f"  {st:18s} {c:5d}  ({c / total:6.1%})")
    ok = [r for r in results if r["status"] == "ok"]
    print(f"  start G-code heats / calls PRINT_START: {sum(r['heats'] for r in ok)} of {len(ok)}")

    vend = collections.defaultdict(lambda: [0, 0])
    for r in results:
        vend[r["vendor"]][1] += 1
        vend[r["vendor"]][0] += r["status"] == "ok"
    print("\nVendors with failures (ok / total):")
    for v, (o, t) in sorted(vend.items(), key=lambda kv: kv[1][0] / kv[1][1]):
        if o < t:
            print(f"  {v:24s} {o:4d} / {t:4d}")
    print("\nErrors:")
    for e, c in collections.Counter(r["error"] for r in results if "error" in r).most_common(20):
        print(f"  {c:4d}  {e}")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)


def _text(v):
    return "\n".join(v) if isinstance(v, list) else (v or "")


if __name__ == "__main__":
    main()
