"""CLI: text, validate, schema, lint, merge, render, gaps, conflicts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml
from pydantic import ValidationError

from . import __version__
from .analyse import conflicts, gaps, lint
from .docx_text import docx_not_read, docx_text
from .merge import merge
from .models import json_schema, load_chronology
from .render import render_csv, render_markdown


def _load(path: Path):
    try:
        return load_chronology(path)
    except (ValidationError, yaml.YAMLError, OSError, UnicodeDecodeError) as e:
        print(f"cannot read chronology {path}:\n{e}", file=sys.stderr)
        sys.exit(2)


def _load_many(paths: list[Path], matter: str | None = None):
    cs = [_load(p) for p in paths]
    names = sorted({c.matter for c in cs})
    if len(names) > 1:
        print(f"warning: these files name different matters: {'; '.join(names)}", file=sys.stderr)
    return cs[0] if len(cs) == 1 and matter is None else merge(*cs, matter=matter)


def _write(path: Path, text: str, inputs: list[Path], encoding: str = "utf-8"):
    """Source files are the audit trail for who said what, so never write over one."""
    if path.resolve() in {p.resolve() for p in inputs}:
        print(f"error: {path} is a source file; choose another output name", file=sys.stderr)
        sys.exit(2)
    path.write_text(text, encoding=encoding, newline="\n")
    print(f"wrote {path}")


def cmd_validate(a):
    for p in a.chronology:
        c = _load(p)
        print(f"ok  {p}  ({c.matter}, {len(c.entries)} entries)")
    return 0


def cmd_schema(a):
    print(json.dumps(json_schema(), indent=2))
    return 0


def cmd_text(a):
    for p in a.document:
        if p.suffix.lower() != ".docx":
            raise ValueError(f"{p}: only Word .docx files can be read this way")
        print(f"=== {p.name}\n{docx_text(p)}")
        for note in docx_not_read(p):
            print(f"{p.name}: {note}", file=sys.stderr)
    return 0


def cmd_lint(a):
    c = _load_many(a.chronology)
    ws = lint(c)
    for w in ws:
        print(f"warn: {w}")
    cf = conflicts(c)
    for x in cf:
        print(f"CONFLICT: {x.describe()}")
    print(f"{len(ws)} warning(s), {len(cf)} conflict(s)")
    return 1 if (cf or (ws and a.strict)) else 0


def cmd_merge(a):
    c = _load_many(a.chronology, a.matter)
    text = yaml.safe_dump(c.model_dump(mode="json", exclude_none=True), sort_keys=False,
                          allow_unicode=True, width=100)
    if a.output:
        _write(a.output, text, a.chronology)
        print(f"{len(c.entries)} entries, {len(conflicts(c))} conflict(s)")
    else:
        print(text)
    return 0


def cmd_render(a):
    c = _load_many(a.chronology)
    text = render_csv(c) if a.format == "csv" else render_markdown(c, show_ids=a.ids) + "\n"
    if a.output:  # Excel needs the byte-order mark to read a UTF-8 csv
        _write(a.output, text, a.chronology, "utf-8-sig" if a.format == "csv" else "utf-8")
    else:
        sys.stdout.write(text)
    return 0


def cmd_gaps(a):
    c = _load_many(a.chronology)
    found = gaps(c, days=a.days)
    for g in found:
        print(f"{g.days:4} days  {g.before.date} ({g.before.id}) -> {g.after.date} ({g.after.id})")
        for e in g.inside:
            print(f"           but {e.date_label()} may fall inside it ({e.id})")
    if not found:
        print(f"no gaps of {a.days} days or more")
    return 0


def cmd_conflicts(a):
    c = _load_many(a.chronology)
    cf = conflicts(c)
    for x in cf:
        print(x.describe())
    if not cf:
        print("no conflicts between entries that share an event_key")
    return 1 if cf else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="chronology", description="Litigation chronologies as data.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate")
    v.add_argument("chronology", type=Path, nargs="+")
    v.set_defaults(fn=cmd_validate)

    s = sub.add_parser("schema")
    s.set_defaults(fn=cmd_schema)

    t = sub.add_parser("text", help="Word file as text, with the paragraph numbers Word shows")
    t.add_argument("document", type=Path, nargs="+")
    t.set_defaults(fn=cmd_text)

    li = sub.add_parser("lint", help="pincites, disputed flags, near-duplicates, conflicts")
    li.add_argument("chronology", type=Path, nargs="+")
    li.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    li.set_defaults(fn=cmd_lint)

    m = sub.add_parser("merge", help="merge several files into one")
    m.add_argument("chronology", type=Path, nargs="+")
    m.add_argument("-o", "--output", type=Path)
    m.add_argument("--matter")
    m.set_defaults(fn=cmd_merge)

    r = sub.add_parser("render")
    r.add_argument("chronology", type=Path, nargs="+")
    r.add_argument("--format", choices=["md", "csv"], default="md")
    r.add_argument("-o", "--output", type=Path)
    r.add_argument("--ids", action="store_true", help="show entry ids in markdown")
    r.set_defaults(fn=cmd_render)

    g = sub.add_parser("gaps", help="periods with no day-precision entries")
    g.add_argument("chronology", type=Path, nargs="+")
    g.add_argument("--days", type=int, default=60)
    g.set_defaults(fn=cmd_gaps)

    cf = sub.add_parser("conflicts", help="same event_key, dates or times that disagree")
    cf.add_argument("chronology", type=Path, nargs="+")
    cf.set_defaults(fn=cmd_conflicts)

    a = p.parse_args(argv)
    # Windows consoles and redirected files default to a legacy code page.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        return a.fn(a)
    except (ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
