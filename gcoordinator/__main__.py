"""python -m gcoordinator guide: print the usage guide."""

import sys

USAGE = """usage: python -m gcoordinator guide

  guide   print the guide: how to write gcoordinator code, in one page
          (read it before writing code with gcoordinator)"""


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["guide"]:
        from gcoordinator._guide import guide
        guide()
        return 0
    print(USAGE, file=sys.stderr if args else sys.stdout)
    return 2 if args else 0


if __name__ == "__main__":
    sys.exit(main())
