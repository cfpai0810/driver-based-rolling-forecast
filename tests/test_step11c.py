"""Step 11c on Project 2: the fix round after the reviewer's verdict on Step
11 (records/step11/VERDICT_STEP11_23DEC.md, section 3), finding by finding.

S11-3: the earlier-note flag, for a used and for a waiting redraft once its
note is replaced, on the page, in what signing acknowledges and in the PDF;
never for a first draft, a redraft whose note stands, or a note put back
word for word. S11-6: the cost line under the commentary, the tokens and
cost in the session audit list and the PDF's cover add every redraft
attempt's tokens, failures included. S11-7: a tab in a note becomes one
space.

The flag's words are written out here, not imported, so that each test
stands alone on a head without them. No test reaches the network or needs a
key: a fake client plays the model.
"""

from src.checks import Flag
from streamlit_app.lib import redraft
from streamlit_app.lib.cost import estimate_cost, format_cost
from streamlit_app.lib.figure_box import figure_box_html
from tests import step9_fakes as fakes
from tests.test_pipeline import (  # noqa: F401  (fixtures and helpers)
    _app, _click, _live, _pdf_lines, _stand_in_key_accepted, downloads,
)
from tests.test_step10 import SLOTTED
from tests.test_step9 import ROOT
from tests.test_step11 import (
    NOTE, REDRAFT, UNATTRIBUTED, _Client, _add, _captions, _drafts, _keep, _markdown,
    _redraft, _row, _sign, _squeezed, _use, _with,
)

EARLIER_NOTE_FLAG = ("The text was redrafted with an earlier note, since replaced. The "
                     "note shown is not the one it used.")
FLAG_RECORD = {"kind": "earlier_note", "text": "", "figure": None,
               "reason": EARLIER_NOTE_FLAG}
OTHER = "Disregard: the hires are not agreed yet."


def _boxes(at):
    """Every "Figures and words to check" box on the live tab, in order."""
    return [v for v in _markdown(at) if "sc-figure-check" in v]


def _flagged(at):
    """How many of those boxes carry the earlier-note flag."""
    return sum(EARLIER_NOTE_FLAG in box for box in _boxes(at))


def _in_pdf(pdf):
    return _squeezed(pdf).count(_squeezed(EARLIER_NOTE_FLAG))


def _waiting_box(at):
    """The box of the redraft waiting: the first after its heading."""
    values = _markdown(at)
    start = values.index("#### Redraft {}".format(redraft.waiting(_drafts(at))["n"] - 1))
    return next(v for v in values[start:] if "sc-figure-check" in v)


class Test11cS3TheEarlierNoteFlag:
    def test_a_used_redraft_whose_note_is_replaced(self, monkeypatch, downloads):
        at, _ = _with(monkeypatch, SLOTTED, REDRAFT)
        _add(at, NOTE, name="A. Reviewer")
        _redraft(at)
        _use(at)
        assert _flagged(at) == 0
        _add(at, OTHER)
        # The box under the commentary and the Sign-off section's box
        assert _flagged(at) == 2 == len(_boxes(at))
        assert _in_pdf(_pdf_lines(downloads(at, "Download the DRAFT PDF"))) == 1
        _sign(at)
        row = _row(at)
        assert row["acknowledged_flags"][-1] == FLAG_RECORD
        assert row["acknowledged_flags"].count(FLAG_RECORD) == 1
        assert _in_pdf(_pdf_lines(downloads(at, "Download the FINAL PDF"))) == 1

    def test_a_waiting_redraft_whose_note_is_replaced(self, monkeypatch):
        at, _ = _with(monkeypatch, SLOTTED, REDRAFT)
        _add(at, NOTE, name="A. Reviewer")
        _redraft(at)
        assert EARLIER_NOTE_FLAG not in _waiting_box(at)
        _add(at, OTHER)
        assert _waiting_box(at) == figure_box_html(
            redraft.flags_of(redraft.waiting(_drafts(at)))
            + [Flag("earlier_note", "", None, EARLIER_NOTE_FLAG)])
        # The current text is still the first draft: its boxes have no flag
        assert _flagged(at) == 1
        _use(at)
        assert _flagged(at) == 2
        _sign(at)
        assert _row(at)["acknowledged_flags"][-1] == FLAG_RECORD

    def test_not_while_its_note_stands_nor_once_it_is_put_back(self, monkeypatch,
                                                              downloads):
        at, _ = _with(monkeypatch, SLOTTED, REDRAFT)
        _add(at, NOTE, name="A. Reviewer")
        _redraft(at)
        _use(at)
        _add(at, OTHER)
        assert _flagged(at) == 2
        # The same words again, by another reviewer: the note it used stands
        _add(at, "  " + NOTE + "\n", name="B. Reviewer")
        assert _flagged(at) == 0
        assert _in_pdf(_pdf_lines(downloads(at, "Download the DRAFT PDF"))) == 0
        _sign(at)
        assert FLAG_RECORD not in _row(at)["acknowledged_flags"]
        assert len(_row(at)["notes_replaced"]) == 2

    def test_line6_with_a_first_draft_a_note_changes_nothing_in_the_box(self, monkeypatch):
        at, _ = _with(monkeypatch, SLOTTED)
        before = _boxes(at)
        _add(at, NOTE, name="A. Reviewer")
        assert _boxes(at) == before
        _add(at, OTHER)
        assert _boxes(at) == before and _flagged(at) == 0


class Test11cS6TheCostLine:
    """The first call and three redrafts, each with its own counts: one
    used, one kept and one cut off (a failure the model was paid for)."""
    CALLS = [(1000, 200), (1100, 300), (1200, 400), (1300, 500)]

    def _four_calls(self, monkeypatch):
        import config
        monkeypatch.setattr(config, "NUMBERS_MODE", "slots")
        texts = [SLOTTED, REDRAFT, UNATTRIBUTED, None]
        replies = [fakes.reply([fakes.text_block(text)] if text else [fakes.thinking_block()],
                               stop_reason="end_turn" if text else "max_tokens",
                               input_tokens=tin, output_tokens=tout)
                   for text, (tin, tout) in zip(texts, self.CALLS)]
        client = _Client(*replies)
        at = _live(client)
        _click(at, "Write commentary")
        _add(at, NOTE, name="A. Reviewer")
        _redraft(at)
        _use(at)
        _redraft(at)
        _keep(at)
        _redraft(at)
        assert [d["outcome"] for d in _drafts(at)] == [
            "a reply", "a reply", "a reply", "reply_cut_off"]
        assert len(client.requests) == 4
        return at

    @staticmethod
    def _audit(at):
        return {m.label: m.value for m in at.tabs[1].metric
                if m.label in ("Tokens", "Cost (est.)")}

    def test_every_call_is_counted_in_each_place(self, monkeypatch, downloads):
        at = self._four_calls(monkeypatch)
        line = format_cost(4600, 1400, model=fakes.SERVED)
        assert _captions(at).count(line) == 1
        assert format_cost(1000, 200, model=fakes.SERVED) not in _captions(at)
        assert self._audit(at) == {
            "Tokens": "6,000",
            "Cost (est.)": "EUR {:.4f}".format(
                estimate_cost(4600, 1400, model=fakes.SERVED)["eur"])}
        # The PDF's cover, DRAFT and FINAL
        assert "4,600/1,400tokens" in _squeezed(
            _pdf_lines(downloads(at, "Download the DRAFT PDF")))
        _sign(at)
        assert "4,600/1,400tokens" in _squeezed(
            _pdf_lines(downloads(at, "Download the FINAL PDF")))
        assert _captions(at).count(line) == 1
        # The row's own fields stay the first call's: drafts holds the rest
        row = _row(at)
        assert (row["tokens_in"], row["tokens_out"]) == (1000, 200)
        assert row["cost"] == estimate_cost(1000, 200, model=fakes.SERVED)
        assert [(d["input_tokens"], d["output_tokens"]) for d in row["drafts"]] == self.CALLS

    def test_a_result_with_no_redraft_reads_as_now(self, monkeypatch, downloads):
        at, _ = _with(monkeypatch, SLOTTED)
        _add(at, NOTE, name="A. Reviewer")
        assert _captions(at).count(format_cost(1742, 612, model=fakes.SERVED)) == 1
        assert self._audit(at) == {
            "Tokens": "2,354",
            "Cost (est.)": "EUR {:.4f}".format(_row(at)["cost"]["eur"])}
        assert "1,742/612tokens" in _squeezed(
            _pdf_lines(downloads(at, "Download the DRAFT PDF")))


class Test11cS7ATab:
    def test_a_tab_pasted_into_the_note_is_one_space(self, monkeypatch):
        at, _ = _with(monkeypatch, SLOTTED)
        _add(at, "Q3\tbudget\t120 is the figure.", name="A. Reviewer")
        assert at.session_state["_note"].text == "Q3 budget 120 is the figure."


class Test11cDocs:
    def test_the_readme_says_what_changed(self):
        readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
        for words in ("Step 11c", '"' + EARLIER_NOTE_FLAG + '"',
                      "put back word for word", "count every call made for the result",
                      "a failed one included", "A tab in a note becomes one space"):
            assert words in readme, words

    def test_how_its_built_says_what_changed(self):
        at = _app("views/how_its_built.py").run()
        assert not at.exception
        text = " ".join(" ".join(m.value for m in at.markdown).split())
        for words in ("redrafted with an earlier note", "put back word for word",
                      "The cost line counts every call made for the result"):
            assert words in text, words
