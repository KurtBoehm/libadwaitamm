#!/usr/bin/env python3
"""Update the list of types in extra_defs_gen/generate_defs_libadwaita.cc.

The list has to name every GObject type that a .hg file wraps; the signals and
properties of the others would be missing from libadwaita_signals.defs. This
adds and removes types to match libadwaita/src/*.hg. The version guards of types
that are already listed are kept.

Afterwards, run `ninja -C <builddir> gen-signals`.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from adw_paths import find_header_dir

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent

# The macros for types with properties and signals: _CLASS_*(Foo, AdwFoo, ADW_FOO
CLASS_RE = re.compile(
    r"_CLASS_(?:GOBJECT|GTKOBJECT|INTERFACE)\s*\(\s*\w+\s*,\s*\w+\s*,\s*ADW_(\w+)"
)
NEWIN_RE = re.compile(r'newin\s+"(\d+)\.(\d+)"')
DEFINE_RE = re.compile(r"#\s*define\s+(ADW_TYPE_\w+)\b")
REQUIRED_RE = re.compile(r"libadwaita_req\s*=\s*'>=\s*(\d+)\.(\d+)")
GET_DEFS_RE = re.compile(r"get_defs\((ADW_TYPE_\w+)\)")

Version = tuple[int, int]


def find_wrapped_types(hg_dir: Path) -> dict[str, Version | None]:
    """Every wrapped ADW_TYPE_* and the oldest version that its members are
    marked with, or None if no member is."""
    types: dict[str, Version | None] = {}
    for path in sorted(hg_dir.glob("*.hg")):
        # The parts are: text before the first class, then name, body, name, body...
        parts = CLASS_RE.split(path.read_text())
        for name, body in zip(parts[1::2], parts[2::2]):
            versions = [(int(x), int(y)) for x, y in NEWIN_RE.findall(body)]
            types[f"ADW_TYPE_{name}"] = min(versions, default=None)
    return types


def parse_guards(lines: list[str]) -> dict[str, str | None]:
    """The listed types and the #if line around each."""
    guards: dict[str, str | None] = {}
    guard = None
    for line in lines:
        if line.startswith("#if"):
            guard = line
        elif line.startswith("#endif"):
            guard = None
        elif match := GET_DEFS_RE.search(line):
            guards.setdefault(match[1], guard)
    return guards


def render(guards: dict[str, str | None]) -> list[str]:
    lines: list[str] = []
    for name, guard in sorted(guards.items()):
        call = f"  std::cout << get_defs({name});"
        lines += [guard, call, "#endif"] if guard else [call]
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--cc-file",
        type=Path,
        default=TOOLS_DIR / "extra_defs_gen" / "generate_defs_libadwaita.cc",
    )
    parser.add_argument(
        "--hg-dir", type=Path, default=REPO_ROOT / "libadwaita" / "src"
    )
    parser.add_argument(
        "--header-dir", type=Path, help="directory with the adw-*.h headers"
    )
    parser.add_argument("--meson-file", type=Path, default=REPO_ROOT / "meson.build")
    parser.add_argument("--dry-run", action="store_true", help="print, do not write")
    parser.add_argument(
        "--check", action="store_true", help="exit with 1 if the list is out of date"
    )
    args = parser.parse_args()

    header_dir = args.header_dir or find_header_dir()
    if header_dir is None or not header_dir.is_dir():
        sys.exit("error: no libadwaita headers found; pass --header-dir")
    defined = {
        name
        for path in header_dir.glob("*.h")
        for name in DEFINE_RE.findall(path.read_text())
    }
    match = REQUIRED_RE.search(args.meson_file.read_text())
    if match is None:
        sys.exit(f"error: no libadwaita_req in {args.meson_file}")
    required = (int(match[1]), int(match[2]))

    old_text = args.cc_file.read_text()
    lines = old_text.splitlines()
    start = next(i for i, line in enumerate(lines) if "adw_init();" in line) + 1
    end = max(i for i, line in enumerate(lines) if line.strip() == "}")
    wrapped = find_wrapped_types(args.hg_dir)
    listed = parse_guards(lines[start:end])

    guards = {name: guard for name, guard in listed.items() if name in wrapped}
    for name in sorted(listed.keys() - wrapped.keys()):
        print(f"- {name}")
    for name in sorted(wrapped.keys() - listed.keys()):
        if name not in defined:
            print(f"warning: {name} is not in the installed headers", file=sys.stderr)
            continue
        print(f"+ {name}")
        guards[name] = None
        if (version := wrapped[name]) and version > required:
            guards[name] = f"#if ADW_CHECK_VERSION({version[0]}, {version[1]}, 0)"

    text = "\n".join([*lines[:start], "", *render(guards), *lines[end:]]) + "\n"
    if args.check:
        sys.exit(text != old_text)
    if args.dry_run:
        print(text, end="")
    elif text != old_text:
        args.cc_file.write_text(text)
        print(f"Updated {args.cc_file}")
    else:
        print("Already up to date.")


if __name__ == "__main__":
    main()
