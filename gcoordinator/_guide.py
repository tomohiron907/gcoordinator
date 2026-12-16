"""The usage guide for people and coding agents (gcoordinator/llms.txt)."""

from importlib import resources


def guide_text() -> str:
    """The guide: how to write gcoordinator code, in one page (Markdown)."""
    return resources.files("gcoordinator").joinpath("llms.txt").read_text(encoding="utf-8")


def guide() -> None:
    """
    Print the guide: everything needed to write gcoordinator code, in one page.
    The same text: python -m gcoordinator guide
    """
    print(guide_text())
