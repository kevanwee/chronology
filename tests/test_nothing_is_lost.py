"""Nothing a source says may disappear or change on its way to the table. Synthetic data."""

import zipfile
from datetime import time

import pytest

from chronology import Chronology, conflicts, gaps, lint, load_chronology, merge, render_markdown
from chronology.cli import main


def chron(*entries, matter="M"):
    base = {"id": "a", "date": "2024-09-03", "event": "Units inspected at Tuas.", "actors": ["x"],
            "sources": [{"doc": "Minutes", "pincite": "p 1"}]}
    return Chronology(matter=matter, entries=[{**base, **e} for e in entries])


def write(path, body, matter="M"):
    path.write_text(f"matter: {matter}\nentries:\n  - id: a\n    date: 2024-08-19\n"
                    "    event: Something happened here.\n    actors: [x]\n"
                    f"    sources: [{{ doc: D, pincite: p 1 }}]\n{body}", encoding="utf-8")
    return str(path)


# -- merge --------------------------------------------------------------------------------


def test_same_id_on_different_dates_keeps_both_and_reports_the_conflict():
    a, b = chron({}), chron({"date": "2024-09-05"})
    m = merge(a, b)
    assert [(e.id, str(e.date)) for e in m.entries] == [("a", "2024-09-03"), ("a-2", "2024-09-05")]
    assert len(conflicts(m)) == 1
    assert a.entries[0].event_key is None and b.entries[0].id == "a"  # inputs untouched


def test_same_id_for_unrelated_events_keeps_both():
    m = merge(chron({"id": "meeting"}),
              chron({"id": "meeting", "event": "Invoice 2291 was issued to Beta."}))
    assert [e.event for e in m.entries] == ["Units inspected at Tuas.",
                                            "Invoice 2291 was issued to Beta."]


def test_a_renamed_id_never_takes_one_already_in_use():
    m = merge(chron({}, {"id": "a-2", "date": "2024-01-01"}), chron({"date": "2024-09-05"}),
              chron({"date": "2024-09-06"}, {"id": "a-3", "date": "2024-02-02"}))
    assert len(m.entries) == 5 and len({e.id for e in m.entries}) == 5


def test_events_in_other_scripts_are_not_treated_as_the_same():
    m = merge(chron({"event": "双方在新加坡开会讨论。"}),
              chron({"id": "b", "event": "买方支付了合同定金。"}))
    assert len(m.entries) == 2


def test_amounts_and_signs_keep_events_apart():
    m = merge(chron({"event": "Beta paid S$1.50 per unit."}),
              chron({"id": "b", "event": "Beta paid S$150 per unit."}))
    assert len(m.entries) == 2


@pytest.mark.parametrize("change", [
    {"time": "16:00"}, {"precision": "approx", "notes": "est"}, {"asserted_by": "Beta"}])
def test_a_different_time_precision_or_party_keeps_entries_apart(change):
    first = {"time": "09:00"} if "time" in change else (
        {"asserted_by": "Alpha"} if "asserted_by" in change else {})
    assert len(merge(chron(first), chron({"id": "b", **change})).entries) == 2


def test_merging_one_fact_keeps_all_notes_categories_sources_and_the_time():
    m = merge(chron({"notes": "Short but material", "sources": [{"doc": "R", "url": "https://a"}]}),
              chron({"id": "b", "event": "units inspected at  Tuas", "notes": "A much longer note",
                     "time": "09:00", "category": "meeting",
                     "sources": [{"doc": "R", "url": "https://b"}]}))
    (e,) = m.entries
    assert "Short but material" in e.notes and "much longer" in e.notes
    assert e.category == "meeting" and e.time == time(9) and len(e.sources) == 2


# -- conflicts ----------------------------------------------------------------------------


@pytest.mark.parametrize(("one", "two", "expected"), [
    ({}, {"date": "2024-09-05"}, 1),
    ({"time": "09:00"}, {"time": "18:00"}, 1),
    ({"time": "09:00"}, {}, 0),
    ({}, {"event": "The rejected units were examined."}, 0),  # only the wording differs
    ({"date": "2024-09-01", "precision": "month"}, {"date": "2024-09-17"}, 0),
    ({"date": "2024-09-01", "precision": "month"}, {"date": "2024-10-02"}, 1),
    ({"date": "2024-01-01", "precision": "year"}, {"date": "2024-09-01", "precision": "month"}, 0),
    ({"date": "2023-01-01", "precision": "year"}, {"date": "2024-09-01", "precision": "month"}, 1),
    ({"precision": "approx", "notes": "n"}, {"date": "2024-09-05"}, 1),  # for counsel to judge
])
def test_conflict_means_the_dates_or_times_cannot_both_be_right(one, two, expected):
    c = chron({"event_key": "k", **one}, {"id": "b", "event_key": "k", **two})
    assert len(conflicts(c)) == expected


# -- reading ------------------------------------------------------------------------------


@pytest.mark.parametrize(("written", "expected"), [
    ("16:42", time(16, 42)), ('"16:42"', time(16, 42)), ("09:30", time(9, 30)),
    ("16:42:10", time(16, 42, 10)), ("00:05", time(0, 5))])
def test_an_unquoted_time_is_read_as_written(tmp_path, written, expected):
    # YAML reads an unquoted 16:42 as the number 1002, which used to become 00:16:42.
    path = write(tmp_path / "a.yaml", f"    time: {written}\n")
    assert load_chronology(path).entries[0].time == expected


@pytest.mark.parametrize("typo", ["dispute: true", "asserted-by: Beta", "pincite: p 4"])
def test_a_misspelt_field_is_an_error_not_a_silent_loss(tmp_path, typo, capsys):
    with pytest.raises(SystemExit) as stop:
        main(["validate", write(tmp_path / "a.yaml", f"    {typo}\n")])
    assert stop.value.code == 2
    assert typo.split(":")[0] in capsys.readouterr().err


@pytest.mark.parametrize("body", [None, "matter: [x\n", "", "just text\n"])
def test_an_unreadable_file_gives_one_clear_message(tmp_path, body, capsys):
    path = tmp_path / "bad.yaml"
    if body is not None:
        path.write_text(body, encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        main(["validate", str(path)])
    assert stop.value.code == 2 and "bad.yaml" in capsys.readouterr().err


# -- output -------------------------------------------------------------------------------


def test_table_cells_survive_line_breaks_and_pipes():
    md = render_markdown(chron({"notes": "one\n\ntwo | three", "actors": ["A | B"],
                                "sources": [{"doc": "Deed | copy", "pincite": "p 1"}]}))
    row = md.splitlines()[-1]
    assert row.startswith("| 03 Sep 2024 |") and row.count(" | ") == 4
    assert "one<br>two \\| three" in row and "Deed \\| copy" in row


def test_pincite_bundle_ref_and_link_are_all_shown():
    sources = [{"doc": "Lim affidavit", "pincite": "[19]", "bundle_ref": "AB-300"},
               {"doc": "Notice", "url": "https://example.com/n"}]
    md = render_markdown(chron({"sources": sources}))
    assert "Lim affidavit, [19], AB-300; Notice, https://example.com/n" in md


def test_gap_mentions_entries_that_only_have_a_rough_date():
    c = chron({}, {"id": "b", "date": "2024-11-01", "precision": "month"},
              {"id": "c", "date": "2025-02-01"})
    (g,) = gaps(c, days=60)
    assert [e.id for e in g.inside] == ["b"]


def test_cli_says_when_it_found_nothing_and_what_it_could_not_place(tmp_path, capsys):
    a = write(tmp_path / "a.yaml", "")
    assert main(["conflicts", a]) == 0 and main(["gaps", a]) == 0
    out = capsys.readouterr().out
    assert "no conflicts" in out and "no gaps" in out


def test_merge_reports_conflicts_other_matters_and_never_overwrites_a_source(tmp_path, capsys):
    a = write(tmp_path / "a.yaml", "    event_key: k\n")
    b = write(tmp_path / "b.yaml", "    event_key: k\n    time: 10:00\n", matter="Other v Matter")
    text = (tmp_path / "b.yaml").read_text("utf-8").replace("2024-08-19", "2024-08-20")
    (tmp_path / "b.yaml").write_text(text, "utf-8")
    assert main(["merge", a, b, "-o", str(tmp_path / "out.yaml")]) == 0
    got = capsys.readouterr()
    assert "1 conflict" in got.out and "Other v Matter" in got.err
    with pytest.raises(SystemExit) as stop:
        main(["merge", a, b, "-o", a])
    assert stop.value.code == 2 and "source file" in capsys.readouterr().err
    assert len(load_chronology(a).entries) == 1


def test_render_to_a_file_opens_in_excel_and_keeps_other_scripts(tmp_path):
    path = tmp_path / "a.yaml"
    write(path, "    notes: 双方 → 已付\n")
    assert main(["render", str(path), "--format", "csv", "-o", str(tmp_path / "o.csv")]) == 0
    raw = (tmp_path / "o.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and "双方 → 已付" in raw.decode("utf-8-sig")


def test_lint_flags_the_same_fact_kept_apart():
    m = merge(chron({"asserted_by": "Alpha"}), chron({"id": "b", "asserted_by": "Beta"}))
    assert any("look like the same entry" in w for w in lint(m))


# -- paragraph numbers in Word files ------------------------------------------------------


def test_text_gives_the_paragraph_numbers_word_shows(tmp_path, capsys):
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    num = '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
    body = "".join(f"<w:p>{ppr}<w:r><w:t>{text}</w:t></w:r></w:p>" for ppr, text in [
        ("", "I, Lim, affirm:"), (num, "I am a director."), (num, "We signed on 1 March.")])
    struck = (f"<w:p>{num}".replace("</w:pPr>", '<w:rPr><w:del w:id="9"/></w:rPr></w:pPr>')
              + "<w:del><w:r><w:delText>Struck.</w:delText></w:r></w:del></w:p>")
    body = body.replace(f"<w:p>{num}", f"{struck}<w:p>{num}", 1)
    path = tmp_path / "affidavit.docx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {w}><w:body>{body}</w:body></w:document>")
        z.writestr("word/numbering.xml", f'<w:numbering {w}><w:abstractNum w:abstractNumId="0">'
                   '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
                   '<w:lvlText w:val="%1."/></w:lvl></w:abstractNum><w:num w:numId="1">'
                   '<w:abstractNumId w:val="0"/></w:num></w:numbering>')
        z.writestr("word/footnotes.xml", f"<w:footnotes {w}><w:t>See exhibit 2</w:t></w:footnotes>")
    assert main(["text", str(path)]) == 0
    got = capsys.readouterr()
    assert "\nI, Lim, affirm:\n1 I am a director.\n2 We signed on 1 March.\n" in got.out
    assert "footnotes" in got.err


def test_text_warns_about_words_a_reader_cannot_see(tmp_path, capsys):
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    path = tmp_path / "letter.docx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {w}><w:body><w:p>"
                   "<w:r><w:t>We paid. </w:t></w:r>"
                   "<w:r><w:rPr><w:vanish/></w:rPr><w:t>We were late.</w:t></w:r>"
                   "</w:p></w:body></w:document>")
    assert main(["text", str(path)]) == 0
    assert 'letter.docx: WARNING: Text a reader cannot see on the page (formatted as hidden): ' \
        '"We were late."' in capsys.readouterr().err


def test_text_refuses_what_it_cannot_read(tmp_path, capsys):
    (tmp_path / "a.pdf").write_bytes(b"%PDF")
    (tmp_path / "b.docx").write_bytes(b"not a zip")
    for name in ("a.pdf", "b.docx", "missing.docx"):
        assert main(["text", str(tmp_path / name)]) == 2
        assert name in capsys.readouterr().err
