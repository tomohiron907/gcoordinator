"""python -m gcoordinator guide | check script.py"""

import sys

USAGE = """usage: python -m gcoordinator guide
       python -m gcoordinator check script.py [--json] [--images DIR]

  guide   print the guide: how to write gcoordinator code, in one page
          (read it before writing code with gcoordinator)
  check   run script.py and report what each gc.GCode it makes would print:
          size, layers, time, filament, errors and warnings (exit status 1 on
          errors); --images DIR also writes PNG images of it
          (python -m gcoordinator check --help)"""


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["guide"]:
        from gcoordinator._guide import guide
        guide()
        return 0
    if args[:1] == ["check"]:
        from gcoordinator._check import main as check
        return check(args[1:])
    print(USAGE, file=sys.stderr if args else sys.stdout)
    return 2 if args else 0


if __name__ == "__main__":
    sys.exit(main())
