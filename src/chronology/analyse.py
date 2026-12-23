"""Things a good paralegal notices and a tired one does not."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations

from .models import Chronology, Entry, Precision


@dataclass
class Conflict:
    event_key: str
    entries: list[Entry]

    def describe(self) -> str:
        versions = "; ".join(
            f"{e.date_label()} per {e.asserted_by or e.sources[0].label()} ({e.id})"
            for e in self.entries)
        return f"{self.event_key}: {versions}"


@dataclass
class Gap:
    before: Entry
    after: Entry
    days: int
    inside: list[Entry] = field(default_factory=list)  # month, year or approximate entries


def _disagree(a: Entry, b: Entry) -> bool:
    """The dates or times cannot both be right. "May 2024" and 17 May 2024 can."""
    (a1, a2), (b1, b2) = a.span(), b.span()
    if a2 < b1 or b2 < a1:
        return True
    return a.date == b.date and None not in (a.time, b.time) and a.time != b.time


def conflicts(c: Chronology) -> list[Conflict]:
    groups: dict[str, list[Entry]] = defaultdict(list)
    for e in c.entries:
        if e.event_key:
            groups[e.event_key].append(e)
    out = []
    for key, es in groups.items():
        if any(_disagree(a, b) for a, b in combinations(es, 2)):
            out.append(Conflict(key, sorted(es, key=Entry.sort_key)))
    return out


def gaps(c: Chronology, *, days: int) -> list[Gap]:
    es = sorted((e for e in c.entries if e.precision is Precision.DAY), key=Entry.sort_key)
    rough = [e for e in c.entries if e.precision is not Precision.DAY]
    out = []
    for a, b in zip(es, es[1:], strict=False):
        d = (b.date - a.date).days
        if d >= days:
            inside = [e for e in rough if e.span()[1] > a.date and e.span()[0] < b.date]
            out.append(Gap(a, b, d, inside))
    return out


def lint(c: Chronology) -> list[str]:
    warnings = []
    for e in c.entries:
        for s in e.sources:
            if not s.pincite and not s.bundle_ref:
                warnings.append(f"{e.id}: source '{s.doc}' has no pincite or bundle ref")
        if e.disputed and not e.asserted_by:
            warnings.append(f"{e.id}: disputed but `asserted_by` is empty")
        if e.precision is Precision.APPROX and not e.notes:
            warnings.append(f"{e.id}: approximate date with no note explaining the estimate")
        if not e.actors:
            warnings.append(f"{e.id}: no actors")
        if e.event.rstrip().endswith("?"):
            warnings.append(f"{e.id}: event text is a question; chronologies state facts")
    # near-duplicates: same date, events sharing the first 40 chars
    by_day: dict = defaultdict(list)
    for e in c.entries:
        by_day[e.date].append(e)
    for d, es in by_day.items():
        seen: dict[str, str] = {}
        for e in es:
            k = e.event.lower()[:40]
            if k in seen:
                warnings.append(f"{e.id} and {seen[k]} on {d} look like the same entry")
            seen[k] = e.id
    return warnings
