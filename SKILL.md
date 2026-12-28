---
name: chronology-extraction
description: Build a litigation chronology from documents (correspondence, affidavits, pleadings, contracts) as chronology-schema YAML with a pincite on every entry; then merge sources, flag date conflicts and evidential gaps, and render. Use when asked for "a chronology", "timeline of events", "what happened when", or to reconcile two accounts of events.
---

# chronology-extraction

You are producing the chronology a trial team will rely on. Every entry must be traceable
to a page. Your job is to record what the documents say happened, not to decide what
happened.

## Before you start

- Work only from the documents the user gave you or named. List the user's own folder to find
  them. Never use a file from a skills folder (`.claude/skills/` and similar) as a source. If you
  cannot find the documents, ask.
- Run `chronology validate` early; the tool is usually installed already. Only if the command is
  not found, install it from GitHub, not by its bare name, which could fetch an unrelated package:
  `pip install "chronology @ git+https://github.com/kevanwee/chronology.git"`. If that is not
  possible, still write the YAML and the table, and tell the user the checks were not run.
- Read Word files with `chronology text <file.docx>`. Affidavits and pleadings are usually numbered
  automatically, so the paragraph numbers are missing if you extract the text any other way, and
  counting them yourself gives wrong references. Pass on what it says it did not read. A `WARNING`
  means the file holds text a reader cannot see on the page: report it first, quoted, and do not
  enter it as an event without saying so. A `CHECK` about fonts means the page may show other words
  than the file: tell the user which dates and names to compare in Word.
- List every document you were given, and say in the report if you could not read one or part of
  one (a scan, an image, an attachment). Do not skip it silently.

## Workflow

### 1. One file per source

Create a separate YAML (`schema/chronology.schema.json`) for each source document or
bundle section: `from-correspondence.yaml`, `from-lim-affidavit.yaml`, and so on. The
merge step reconciles them; keeping them separate preserves *who says what*.

### 2. Extraction rules

For each dated fact in the source, one entry:

| Field | Rule |
|---|---|
| `id` | kebab-case, meaningful (`complaint-email`, not `e17`) |
| `date` | the date the **event** happened, not the date of the document describing it. A letter dated 14 Nov describing a meeting on 3 Sep produces an entry dated 3 Sep sourced to the letter. Sending a letter of demand, notice or key email is also an event, on its own date. |
| `precision` | `day` if the source gives a day; `month` (date = 1st) or `year` (date = 1 Jan) if vaguer; `approx` with a `notes` explanation for "around", "circa", "shortly after". Never upgrade precision. |
| `time` | `HH:MM`, 24-hour, only if the source gives it (emails, SMS, call logs). For "about 6 pm", use `"18:00"`, keep `precision: day`, and put the words "about 6 pm" in `event`. |
| `event` | one fact, past tense, neutral wording. Not "Beta breached the contract"; rather "Beta withheld payment of invoice 2291". |
| `actors` | people and entities who acted. |
| `sources` | **at least one, with `pincite` or `bundle_ref`.** Page, paragraph, or bundle page. An entry you cannot pin to a page does not go in. |
| `disputed` / `asserted_by` | set when the fact is one party's account (affidavits, pleadings). `asserted_by` is the party. |
| `event_key` | when you recognise the same real-world event already recorded from another source, give both the same key. The tool flags the pair if dates differ. |

Dates that need care:

- **"03/04/2024"**: day first in Singapore and UK documents, month first in US ones. If the source
  does not settle it, say in `notes` which reading you used and tell the user.
- **"the following Monday", "two days later"**: work it out from the date in the source and put the
  original words in `notes`.
- **"on or about 5 May"**: `approx`, with those words in `notes`.
- **Copied and forwarded emails**: use the date and time of the message itself, not of the forward.

Before you go on, reread each document and check that every dated event in it that matters to the
dispute has an entry: deliveries, payments, due dates, meetings, calls, notices and demands.

If a source gives no date for something that matters, do not guess. Record it in `notes` on
the nearest dated entry, or leave it out and tell the user.

### 3. Merge, check, render

```bash
chronology validate from-*.yaml
chronology lint from-*.yaml              # pincites, disputed flags, near-duplicates, CONFLICTS
chronology merge from-*.yaml -o merged.yaml
chronology gaps merged.yaml --days 60    # stretches with no documented events
chronology render merged.yaml -o chronology.md
chronology render merged.yaml --format csv -o chronology.csv    # opens in Excel
```

`merge` joins two entries only when nothing in them disagrees. If two files used one id for
different entries, both are kept and the second is renamed (`meeting-2`). Conflicts are found only
between entries that share an `event_key`, so check that rival accounts have the same key. "May
2024" and 17 May 2024 are not a conflict; two different times on one day are.

### 4. Report

Give the user: the rendered table; every **conflict** (same event, different dates, with
who says which); every **gap** longer than the threshold with a one-line note on what
evidence might fill it; and every lint warning you could not resolve. State how many
entries are disputed.

## Rules

- Pincite or it does not exist. No exceptions for "obvious" facts.
- Event date, not document date.
- Do not turn a plan into an event. "Beta will withhold payment" becomes "Beta said it would
  withhold payment", not "Beta withheld payment".
- Describe a document only as it describes itself. Do not call minutes "signed" or an email "agreed"
  unless the document shows it.
- Neutral wording. The chronology is shared with the other side and the court; adjectives
  are for submissions.
- Never merge two accounts of one event into a single entry by picking a date. Give them
  the same `event_key` and let the conflict show.
- Never infer or interpolate a date to fill a gap. Report the gap.
