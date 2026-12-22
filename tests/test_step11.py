"""Step 11 on Project 2: the reviewer's note on the live commentary of the
Forecast page, line by line (the brief's section 6).

Stage 1, the note: the section under the commentary and its box; the
refusals and the cleaning on the page; the saved note with its line; the
sign-off record (reviewer_note, signed_note_sha256, notes_replaced); a note
clears nothing; the note in the DRAFT and the FINAL PDF, once; read only
after sign-off; a new result has no note.

No test reaches the network or needs a key: a fake client plays the model.
"""

import hashlib

from src import lineage
from src.review_note import (
    NOTE_EMPTY_REFUSAL, NOTE_HEADING, NOTE_LIMIT, NOTE_MEANS, NOTE_NAME_REFUSAL,
    NOTE_SIGNED_REFUSAL, clean_note,
)
from src.signoff import when_text
from streamlit_app.lib.figure_box import figure_box_html
from streamlit_app.lib.note_box import note_html
from tests.test_pipeline import (  # noqa: F401  (fixtures and helpers)
    _CommentaryClient, _STAND_IN_COMMENTARY, _click, _live, _pdf_lines, _section,
    _stand_in_key_accepted, downloads,
)
from tests.test_step9 import ROOT

# The shared parts, the same bytes in all five projects (section 2)
SHARED = {
    "src/review_note.py":
        "0928d09a595311a625f48fc05a2d217dd31486831ff66c8c566b5b3bc86c9629",
    "tests/test_review_note.py":
        "b2fc1e7fbb597ed82eae8f2a0832a380c01b65b1d9751b9a15de385ed2485a3d",
    "src/lineage.py":
        "b3af93b4a8d261c982bc81f8d18db9fda561811609c445af54d0a0d94958f599",
    "streamlit_app/lib/note_box.py":
        "667b6f5cab32e1dcac8d3ca1a060ffefc20744d3d30ea4c0309c4154fffd67b7",
}
NOTE = ("The October and November hires are for the new Madrid office, agreed at "
        "the September steering meeting. R&D is unchanged.")
HEADING = "#### " + NOTE_HEADING
REFUSALS = (NOTE_NAME_REFUSAL, NOTE_EMPTY_REFUSAL, NOTE_SIGNED_REFUSAL)
# The stand-in commentary with one number typed wrong, so the check flags it
FLAGGED = _STAND_IN_COMMENTARY.replace(
    "Stand-in client: commentary for the tests.",
    "Stand-in client: H2 2026 revenue is EUR 6,000.")
NAME_BOX, SIGN_BOX, SIGN_BUTTON = "_signoff_reviewer", "_signoff_sign", "_signoff_button"
NOTE_BOX, NOTE_BUTTON = "_note_text", "_note_button"


def _written(text=_STAND_IN_COMMENTARY):
    """The Forecast page with Write commentary clicked, the stand-in replying."""
    at = _live(_CommentaryClient(text=text))
    _click(at, "Write commentary")
    return at


def _name(at, name):
    at.text_input(key=NAME_BOX).input(name).run()


def _add(at, text, name=None):
    """Writes the note (set_value, so a note over the limit still reaches the
    page) and presses Add note."""
    if name is not None:
        _name(at, name)
    at.text_area(key=NOTE_BOX).set_value(text).run()
    at.button(key=NOTE_BUTTON).click().run()
    assert not at.exception, at.exception


def _sign(at, name=None):
    if name is not None:
        _name(at, name)
    at.text_input(key=SIGN_BOX).input("SIGN").run()
    at.button(key=SIGN_BUTTON).click().run()
    assert not at.exception, at.exception


def _note_section(at):
    """The Reviewer's note section in "Run it yourself", from its heading to
    the review status or the next heading, as (element type, text) pairs."""
    found, inside = [], False
    for node in at.tabs[1].children.values():
        value = getattr(node, "value", None)
        if node.type == "markdown" and value == HEADING:
            inside = True
        elif inside and node.type == "markdown" and (
                value.startswith("#### ") or value.startswith("<div class=\"sc-exp")):
            break
        if inside:
            found.append((node.type, node.label if node.type in (
                "text_area", "button") else value))
    return found


def _note_refusals(at):
    return [w.value for w in at.tabs[1].warning if w.value in REFUSALS]


def _squeezed(text):
    return "".join(text.split())


def _row(at, n=0):
    return at.session_state["forecast_audit"][n]


EMPTY_SECTION = [("markdown", HEADING), ("markdown", NOTE_MEANS),
                 ("text_area", "Note"), ("button", "Add note")]


class Test11Shared:
    def test_line1_the_shared_files_are_the_series_bytes(self):
        for rel, sha in SHARED.items():
            assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == sha, rel


class Test11Stage1TheNote:
    def test_the_section_sits_under_the_commentary_and_its_box(self):
        at = _written(FLAGGED)
        values = [m.value for m in at.tabs[1].markdown]
        box = figure_box_html(at.session_state["_commentary_flags"])
        assert at.session_state["_commentary_flags"]
        assert values.index(box) < values.index(HEADING) < values.index("#### Sign-off")
        assert _note_section(at) == EMPTY_SECTION
        (area,) = at.tabs[1].text_area
        assert (area.key, area.max_chars, area.value) == (NOTE_BOX, NOTE_LIMIT, "")
        assert not at.button(key=NOTE_BUTTON).disabled
        # No section before there is commentary
        before = _live(_CommentaryClient())
        assert HEADING not in [m.value for m in before.markdown]

    def test_line3_the_refusals_on_the_page(self):
        at = _written()
        for name in ("", "\x07\x1b "):
            _add(at, NOTE, name=name)
            assert _note_refusals(at) == [NOTE_NAME_REFUSAL]
            assert "_note" not in at.session_state
        for text in ("   \n  ", "\x00\x07\x1b"):
            _add(at, text, name="A. Reviewer")
            assert _note_refusals(at) == [NOTE_EMPTY_REFUSAL]
            assert "_note" not in at.session_state
        assert "reviewer_note" not in _row(at) and "notes_replaced" not in _row(at)
        # A refusal shows once, under Add note
        assert _note_section(at) == EMPTY_SECTION + [("warning", NOTE_EMPTY_REFUSAL)]
        at.run()
        assert _note_section(at) == EMPTY_SECTION

    def test_line3_the_cleaning_on_the_page(self):
        at = _written()
        raw = "  \x07Line one\n\nLine\ttwo \x1b  "
        _add(at, raw, name="A. Reviewer")
        assert at.session_state["_note"].text == clean_note(raw) == "Line one\n\nLinetwo"
        assert not _note_refusals(at)
        _add(at, "x" * (NOTE_LIMIT + 1))
        assert at.session_state["_note"].text == "x" * NOTE_LIMIT

    def test_line4_a_saved_note_shows_under_the_heading_with_its_line(self):
        at = _written()
        _add(at, NOTE, name="A. Reviewer")
        note = at.session_state["_note"]
        assert (note.by, note.text) == ("A. Reviewer", NOTE)
        assert note.line == "Added by A. Reviewer on {}.".format(when_text(note.at))
        assert _note_section(at) == [EMPTY_SECTION[0], EMPTY_SECTION[1],
                                     ("markdown", note_html(note))] + EMPTY_SECTION[2:]
        assert "R&amp;D" in note_html(note) and note.line in note_html(note)

    def test_line5_the_record_with_a_note_and_a_replaced_note(self):
        at = _written()
        _add(at, "A first note.", name="A. Reviewer")
        first = at.session_state["_note"]
        assert _row(at)["reviewer_note"] == first.record()
        assert _row(at)["notes_replaced"] == []
        _add(at, NOTE)
        note = at.session_state["_note"]
        assert _note_section(at)[2] == ("markdown", note_html(note))
        assert _row(at)["notes_replaced"] == [first.record()]
        _sign(at)
        row = _row(at)
        assert row["status"] == "final"
        assert row["reviewer_note"] == note.record() == {
            "text": NOTE, "by": "A. Reviewer", "at": note.at.isoformat(),
            "sha256": lineage.text_sha256(NOTE)}
        assert row["signed_note_sha256"] == lineage.text_sha256(NOTE)
        assert row["notes_replaced"] == [first.record()]
        assert row["signed_text_sha256"] == lineage.text_sha256(
            at.session_state["_commentary_text"])

    def test_line5_without_a_note_both_are_null(self):
        at = _written()
        _sign(at, "A. Reviewer")
        row = _row(at)
        assert row["status"] == "final"
        assert row["reviewer_note"] is None and row["signed_note_sha256"] is None
        assert row["notes_replaced"] == []

    def test_line6_a_note_clears_nothing(self):
        def run(with_note):
            at = _live(_CommentaryClient(text=FLAGGED))
            at.number_input(key="value_cogs").set_value(120.0).run()
            _click(at, "Re-forecast")
            _click(at, "Write commentary")
            assert at.session_state["_commentary_flags"]
            if with_note:
                _add(at, "This explains the COGS flags.", name="A. Reviewer")
                assert "_note" in at.session_state
            else:
                _name(at, "A. Reviewer")
            section = _section(at)
            assert ("markdown", "Outstanding before you sign:") in section
            _sign(at)
            row = _row(at)
            return section, row["acknowledged_flags"], row["acknowledged_at_sign_off"]

        without, with_note = run(False), run(True)
        assert with_note == without
        assert without[1] and without[2]

    def test_line7_the_pdf_holds_the_note_once_in_draft_and_final(self, downloads):
        at = _written()
        assert NOTE_HEADING.upper() not in _pdf_lines(downloads(at, "Download the DRAFT PDF"))
        _add(at, NOTE + "\nA second line.", name="Zo\u00eb \u674e")
        note = at.session_state["_note"]
        line = "Added by Zo\u00eb ? on {}.".format(when_text(note.at))
        said = " ".join(note.text.split())

        def holds_it_once(pdf):
            # The PDF draws "R&D" in three runs, so the words are compared
            # without their spaces
            for part in (NOTE_HEADING.upper(), said, line):
                assert _squeezed(pdf).count(_squeezed(part)) == 1, part
            pdf = _squeezed(pdf)
            said_, line_ = _squeezed(said), _squeezed(line)
            assert (pdf.index("KEYRISKSANDRECOMMENDATIONS")
                    < pdf.index(_squeezed(NOTE_HEADING.upper())) < pdf.index(said_)
                    < pdf.index(line_) < pdf.index("FIGURESANDWORDSTOCHECK"))

        draft = _pdf_lines(downloads(at, "Download the DRAFT PDF"))
        assert "DRAFT: not signed off" in draft
        holds_it_once(draft)
        _sign(at)
        final = _pdf_lines(downloads(at, "Download the FINAL PDF"))
        assert "FINAL: signed off by Zo\u00eb ?" in final
        holds_it_once(final)

    def test_line8_after_signoff_the_note_cannot_change(self):
        at = _written()
        _add(at, NOTE, name="A. Reviewer")
        note = at.session_state["_note"]
        _sign(at)
        assert _note_section(at) == [
            ("markdown", HEADING), ("markdown", NOTE_MEANS), ("markdown", note_html(note)),
            ("button", "Add note"), ("caption", NOTE_SIGNED_REFUSAL)]
        assert not at.tabs[1].text_area
        assert at.button(key=NOTE_BUTTON).disabled
        at.button(key=NOTE_BUTTON).click().run()
        assert not at.exception
        assert _note_refusals(at) == [NOTE_SIGNED_REFUSAL]
        assert at.session_state["_note"] is note
        assert _row(at)["reviewer_note"] == note.record()
        assert _row(at)["notes_replaced"] == []

    def test_line9_a_new_result_has_no_note(self):
        at = _written()
        _add(at, NOTE, name="A. Reviewer")
        note = at.session_state["_note"]
        # Re-forecast on changed drivers clears the commentary; Write
        # commentary is a new result, a new DRAFT with no note
        at.number_input(key="value_revenue").set_value(15.0).run()
        _click(at, "Re-forecast")
        assert HEADING not in [m.value for m in at.markdown]
        _click(at, "Write commentary")
        assert "_note" not in at.session_state
        assert _note_section(at) == EMPTY_SECTION
        assert at.text_area(key=NOTE_BOX).value == ""
        assert at.text_input(key=NAME_BOX).value == "A. Reviewer"
        new, old = at.session_state["forecast_audit"]
        assert "reviewer_note" not in new
        assert old["reviewer_note"] == note.record()


class TestEverything:
    def test_no_key_prefix_in_this_file(self):
        prefix = "-".join(("sk", "ant"))
        assert prefix not in (ROOT / "tests" / "test_step11.py").read_text(encoding="utf-8")
