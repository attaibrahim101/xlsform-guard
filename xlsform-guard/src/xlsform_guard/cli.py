import argparse
import json
import sys
from dataclasses import asdict

from . import __version__
from .diff import LEVELS, compare
from .form import FormError, load


def _cell(text):
    text = " ".join(text.split())
    for char, safe in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ("|", "\\|")):
        text = text.replace(char, safe)
    return text


def render(changes, style):
    if style == "json":
        return json.dumps([asdict(c) for c in changes], indent=2)
    if style == "markdown":
        rows = [f"| {c.level} | {_cell(c.path)} | {_cell(c.message)} |" for c in changes]
        return "\n".join(["| Level | Field | Change |", "|---|---|---|", *rows])
    one_line = [(c.level.upper(), " ".join(c.path.split()), " ".join(c.message.split())) for c in changes]
    lines = [f"{level:<9}{path}: {message}" for level, path, message in one_line]
    counts = ", ".join(f"{sum(c.level == level for c in changes)} {level}" for level in reversed(LEVELS))
    return "\n".join([*lines, counts])


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="xlsform-guard",
        description="Compare two XLSForm versions and flag changes that affect collected data.")
    parser.add_argument("old", help="published form (.xlsx)")
    parser.add_argument("new", help="proposed form (.xlsx)")
    parser.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    parser.add_argument("--fail-on", choices=("breaking", "review", "never"), default="breaking")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        changes = compare(load(args.old), load(args.new))
    except FormError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(render(changes, args.format))
    if args.fail_on == "never":
        return 0
    threshold = LEVELS.index(args.fail_on)
    return int(any(LEVELS.index(c.level) >= threshold for c in changes))


if __name__ == "__main__":
    sys.exit(main())
