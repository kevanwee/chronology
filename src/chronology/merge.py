"""Merge chronologies built from different sources into one.

Two entries are the *same* entry only if nothing in them disagrees: same date and precision,
same event wording (ignoring case, spacing and a final full stop), and no clash of time,
party, category or `event_key`. Merging then keeps everything both of them say.

Anything else stays as a separate entry. If two sources used one id for entries that differ,
the later one is renamed (`meeting-2`) and both get a shared `event_key`, so a difference in
date is surfaced by `analyse.conflicts` instead of being lost.
"""

from __future__ import annotations

import unicodedata

from .models import Chronology, Entry


def _norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split()).rstrip(".。")


def _fact(e: Entry) -> tuple:
    return e.date, e.precision, _norm(e.event)


def _compatible(a: Entry, b: Entry) -> bool:
    return all(x is None or y is None or x == y for x, y in (
        (a.time, b.time), (a.asserted_by, b.asserted_by), (a.category, b.category),
        (a.event_key, b.event_key)))


def _combine(a: Entry, b: Entry) -> Entry:
    notes = [n for n in (a.notes, b.notes) if n]
    return a.model_copy(update={
        "sources": a.sources + [s for s in b.sources if s not in a.sources],
        "actors": sorted(set(a.actors) | set(b.actors)),
        "tags": sorted(set(a.tags) | set(b.tags)),
        "notes": "\n\n".join(dict.fromkeys(notes)) or None,
        "disputed": a.disputed or b.disputed,
        "time": a.time or b.time,
        "category": a.category or b.category,
        "event_key": a.event_key or b.event_key,
        "asserted_by": a.asserted_by or b.asserted_by,
    })


def merge(*chronos: Chronology, matter: str | None = None) -> Chronology:
    if not chronos:
        raise ValueError("nothing to merge")
    by_id: dict[str, Entry] = {}
    by_fact: dict[tuple, list[str]] = {}
    taken = {e.id for c in chronos for e in c.entries}
    for c in chronos:
        for e in c.entries:
            same = [i for i in by_fact.get(_fact(e), []) if _compatible(by_id[i], e)]
            if len(same) == 1:
                by_id[same[0]] = _combine(by_id[same[0]], e)
                continue
            if e.id in by_id:
                first = by_id[e.id]
                key = first.event_key or e.event_key or f"same-id-{e.id}"
                by_id[e.id] = first.model_copy(update={"event_key": first.event_key or key})
                n = 2
                while f"{e.id}-{n}" in taken:
                    n += 1
                e = e.model_copy(update={"id": f"{e.id}-{n}", "event_key": e.event_key or key})
                taken.add(e.id)
            by_id[e.id] = e
            by_fact.setdefault(_fact(e), []).append(e.id)
    parties = sorted({p for c in chronos for p in c.parties})
    return Chronology(matter=matter or chronos[0].matter, parties=parties,
                      entries=sorted(by_id.values(), key=Entry.sort_key))
