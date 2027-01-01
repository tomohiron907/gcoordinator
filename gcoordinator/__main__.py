"""python -m gcoordinator guide | check script.py | view script.py | render script.py | selection"""

import sys

USAGE = """usage: python -m gcoordinator guide
       python -m gcoordinator check script.py [--json] [--images DIR]
       python -m gcoordinator view script.py
       python -m gcoordinator render script.py [-o FILE.png] [--style STYLE]
       python -m gcoordinator selection [--json]

  guide   print the guide: how to write gcoordinator code, in one page
          (read it before writing code with gcoordinator)
  check   run script.py and report what each gc.GCode it makes would print:
          size, layers, time, filament, errors and warnings (exit status 1 on
          errors); --images DIR also writes PNG images of it
          (python -m gcoordinator check --help)
  view    run script.py and show it in 3D in the browser (what it passes to
          gc.preview(), or else its last gc.GCode); running it again updates
          the open tab
  render  run script.py and render a picture of what the print will look like,
          with Blender; optional: run it with --setup once before
          (python -m gcoordinator render --help)
  selection
          the paths the person selected in that tab (click a path; Shift,
          Ctrl or Cmd + click adds one): each path's index in the shown
          list, its size and where it is; --json for JSON"""


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["guide"]:
        from gcoordinator._guide import guide
        guide()
        return 0
    if args[:1] == ["check"]:
        from gcoordinator._check import main as check
        return check(args[1:])
    if args[:1] == ["view"]:
        from gcoordinator._viewer import main as view
        return view(args[1:])
    if args[:1] == ["render"]:
        from gcoordinator._render import main as render
        return render(args[1:])
    if args[:1] == ["selection"]:
        from gcoordinator._viewer import selection_main
        return selection_main(args[1:])
    print(USAGE, file=sys.stderr if args else sys.stdout)
    return 2 if args else 0


if __name__ == "__main__":
    sys.exit(main())
