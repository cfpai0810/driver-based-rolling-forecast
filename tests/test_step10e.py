"""Step 10e on Project 2: the reviewer's verdict of 13 December, section 5.

Item 1  the cost line from Step 10's live check (13 December 2026, the
        slots call), rebuilt as in 9h;
Item 2  slots is the default on both paths, the page with edited drivers
        included; figures still works when set; the live check's two calls
        do not read the default; the README and How it's built paragraph;
Item 4  the limits say what the check does with direction words;
Item 5  "12 month", "12 months" and "12-month" are a period name for the
        slot counter, which only the live check uses.

No test reaches the network or needs a key: a fake client plays the model.
"""

import re

import pytest

from tests import step9_fakes as fakes
from tests.test_step9 import (  # noqa: F401  (fixtures and helpers)
    APP_DIR, ROOT, TEXT, _app, _home_markdown, _live, _live_check_run, _rebuilt, cli,
)
from tests.test_step10 import (  # noqa: F401  (fixtures and helpers)
    FILLED, FILLED_LINE, SLOTS_RULE, SLOTTED, _figures_of, _prompt, sample,
)

HOW_ITS_BUILT = APP_DIR / "views" / "how_its_built.py"


def _readme():
    return " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())


def _how_its_built():
    """How it's built, rendered: each markdown element's text."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(HOW_ITS_BUILT), default_timeout=180).run()
    assert not at.exception
    return [" ".join(m.value.split()) for m in at.markdown]


def _shipped():
    """Every shipped text file: the README, config.py, main.py, review.py and
    the files under src, streamlit_app and scripts."""
    places = [ROOT / "README.md", ROOT / "config.py", ROOT / "main.py", ROOT / "review.py"]
    places += [path for folder in ("src", "streamlit_app", "scripts")
               for path in sorted((ROOT / folder).rglob("*.py"))]
    return {path.relative_to(ROOT).as_posix(): path.read_text(encoding="utf-8")
            for path in places if path.exists()}


# =============================================================================
# Item 1: the cost line, from the run of 13 December 2026
# =============================================================================

class Test10eItem1TheCostLine:
    def test_the_entry_is_the_slots_call(self):
        import config
        assert config.LIVE_CHECK == {"date": "13 December 2026",
                                     "model": "claude-sonnet-5-5", "input_tokens": 5260,
                                     "output_tokens": 1279, "seconds": 10.4}

    def test_the_home_cost_line_says_13_december_and_never_7(self):
        import config
        shown = _home_markdown()
        (line,) = [v for v in shown if v.startswith("What it costs.")]
        assert "13 December 2026" in line
        assert line.endswith(_rebuilt(config.LIVE_CHECK))
        assert "about 2.3 US cents" in line and "10.4 seconds" in line
        assert not any("7 December 2026" in v for v in shown)

    def test_no_shipped_text_names_7_december(self):
        found = [name for name, text in _shipped().items() if "7 December 2026" in text]
        assert found == []


# =============================================================================
# Item 2: slots is the default
# =============================================================================

class Test10eItem2SlotsIsTheDefault:
    def test_the_default_is_slots_on_both_paths(self, sample, cli, capsys):
        import config
        assert config.NUMBERS_MODE == "slots"
        outcome = fakes.reply([fakes.text_block(SLOTTED)])
        code, stdout, (line,), client, _ = cli(outcome, capsys)
        assert code == 0
        at, page_client = _live(outcome)
        expected = _prompt(sample, "slots")
        for request in (client.requests[0], page_client.requests[0]):
            assert request["system"] == expected.system
            assert request["messages"][0]["content"] == expected.user
            assert request["system"].count(SLOTS_RULE) == 1
        # The command line fills the reply and says so
        assert FILLED in stdout and FILLED_LINE in stdout
        assert line["numbers_mode"] == "slots" and line["filled_text"] == FILLED
        # The page fills it too, with the fixed line under it
        assert FILLED_LINE in [c.value for c in at.tabs[1].caption]
        (row,) = at.session_state["forecast_audit"]
        assert row["slotted_text"] == SLOTTED

    def test_the_default_is_slots_on_the_page_with_edited_drivers(self):
        client = fakes.RecordingClient(fakes.reply([fakes.text_block(SLOTTED)]))
        at = _app()
        at.run()
        at.number_input(key="value_revenue").set_value(15.0)
        next(b for b in at.button if b.label == "Re-forecast").click().run()
        at.session_state["live_client"] = client
        at.run()
        next(b for b in at.button if b.label == "Write commentary").click().run()
        assert not at.exception
        sent = client.requests[0]["messages"][0]["content"]
        assert "  {growth} = 15%" in sent and "  {sens.growth_13.rate} = 13%" in sent
        assert SLOTS_RULE in client.requests[0]["system"]

    def test_figures_still_works_when_set(self, sample, cli, capsys, monkeypatch):
        import config
        from src import slots
        monkeypatch.setattr(config, "NUMBERS_MODE", "figures")
        assert slots.numbers_mode() == "figures"
        outcome = fakes.reply([fakes.text_block(TEXT)])
        code, stdout, (line,), client, read = cli(outcome, capsys)
        assert code == 0
        # The command line's check read the reply as written
        assert read == [TEXT]
        at, page_client = _live(outcome)
        expected = _prompt(sample, "figures")
        for request in (client.requests[0], page_client.requests[0]):
            assert request["system"] == expected.system
            assert request["messages"][0]["content"] == expected.user
            assert SLOTS_RULE not in request["system"]
            assert "{revenue.h2}" not in request["messages"][0]["content"]
        # No fixed line and no slots record, on both paths
        assert FILLED_LINE not in stdout
        assert "numbers_mode" not in line and "slotted_text" not in line
        assert FILLED_LINE not in [c.value for c in at.tabs[1].caption]
        (row,) = at.session_state["forecast_audit"]
        assert "slotted_text" not in row

    def test_figures_still_works_on_the_page_with_edited_drivers(self, monkeypatch):
        import config
        monkeypatch.setattr(config, "NUMBERS_MODE", "figures")
        client = fakes.RecordingClient(fakes.reply([fakes.text_block(TEXT)]))
        at = _app()
        at.run()
        at.number_input(key="value_revenue").set_value(15.0)
        next(b for b in at.button if b.label == "Re-forecast").click().run()
        at.session_state["live_client"] = client
        at.run()
        next(b for b in at.button if b.label == "Write commentary").click().run()
        assert not at.exception
        sent = client.requests[0]["messages"][0]["content"]
        assert "{growth}" not in sent and SLOTS_RULE not in client.requests[0]["system"]
        assert "Revenue growth 13% instead of 15%:" in sent

    @pytest.mark.parametrize("default", ["slots", "figures"])
    def test_the_live_check_does_not_read_the_default(self, default, tmp_path,
                                                      monkeypatch, sample):
        import config
        monkeypatch.setattr(config, "NUMBERS_MODE", default)
        client = fakes.RecordingClient(fakes.reply([fakes.text_block(SLOTTED)]))
        lines, _ = _live_check_run(client, tmp_path, monkeypatch)
        # Step 11: the redraft of the slots commentary follows the two
        # calls, in slots mode, whatever the default
        assert [line["mode"] for line in lines[:2]] == ["figures", "slots"]
        assert lines[2]["call"] == "redraft (slots)" and lines[2]["mode"] == "slots"
        for request, mode in zip(client.requests, ("figures", "slots")):
            assert request["messages"][0]["content"] == _prompt(sample, mode).user

    def test_no_shipped_text_calls_figures_the_default(self):
        said = re.compile(r'"figures"[^.\n]{0,12}\(?the default|figures is the default|'
                          r'"figures", the\s+(?:#\s+)?default', re.IGNORECASE)
        found = [name for name, text in _shipped().items() if said.search(text)]
        assert found == []


# The paragraph's points (the verdict's section 5, item 2)
SLOTS_POINTS = (
    "By default the prompt gives each number as a key with its value, and the model "
    "writes each number as its key in braces",
    "Python then fills in the value, exactly as the prompt writes it.",
    "The figure check skips a filled value where it stands apart, since it is right by "
    "construction, but still reads its direction words and any number the model typed "
    "outside a slot.",
    'A key that names no figure is shown as "[unknown figure: KEY]" and is never filled.',
    "Figures mode, in which the prompt writes each number out and the model types it, "
    "remains as a setting",
)
COMPARISON = ("On the live check of 13 December 2026, slots gave 0 flags against 2 in "
              "figures mode, for 5,260 input tokens against 3,373.")


class Test10eItem2TheParagraph:
    def test_the_readme_says_it_once(self):
        readme = _readme()
        for point in SLOTS_POINTS + (COMPARISON,):
            assert readme.count(point) == 1, point

    def test_how_its_built_says_it_once(self):
        page = " ".join(_how_its_built())
        for point in SLOTS_POINTS + (COMPARISON,):
            assert page.count(point) == 1, point

    def test_no_slot_count_is_given(self):
        for text in (_readme(), " ".join(_how_its_built())):
            assert not re.search(r"\d+\s+(?:slots|keys)\b", text)


# =============================================================================
# Item 4: the limits on direction words
# =============================================================================

LIMIT_PROFIT_AND_LOSS = (
    "Profit and loss words are judged, against the sign of the figure they name, but "
    "words such as rose, fell, favourable and adverse cannot be judged here, as a "
    "forecast has no budget or last year to compare against.")
LIMIT_WHAT_IF = (
    "A direction word about a what-if is read against the forecast line it names, not "
    "against the what-if's change, so \"EBIT would rise by EUR -88,244\" is not flagged, "
    "in either mode.")
OLD_LIMITS = ("check reads direction words but cannot judge them here",
              "so direction words are read but cannot be judged here")


class Test10eItem4TheLimits:
    def test_each_sentence_once_in_the_readme(self):
        readme = _readme()
        for sentence in (LIMIT_PROFIT_AND_LOSS, LIMIT_WHAT_IF):
            assert readme.count(sentence) == 1, sentence
        for old in OLD_LIMITS:
            assert old not in readme

    def test_each_sentence_once_on_how_its_built(self):
        shown = _how_its_built()
        for sentence in (LIMIT_PROFIT_AND_LOSS, LIMIT_WHAT_IF):
            assert shown.count("- " + sentence) == 1, sentence
            assert " ".join(shown).count(sentence) == 1, sentence
        for old in OLD_LIMITS:
            assert old not in " ".join(shown)

    def test_what_the_sentences_say_holds(self, sample):
        """On the sample: a profit or loss word against the figure's sign is
        flagged; a what-if's direction word is not, whichever way it points,
        in either mode."""
        from src import figures, slots
        run = _figures_of(sample)
        assert [(f.kind, f.text, f.figure) for f in figures.check(
            "H2 EBIT is a loss.", run)] == [("direction", "loss", "EBIT")]
        assert figures.check("H2 EBIT is a profit.", run) == []
        table = _prompt(sample, "slots").slots
        for word in ("rise", "fall"):
            assert figures.check("EBIT would {} by EUR -88,244.".format(word), run) == []
            filled = slots.fill("EBIT would {} by {{sens.growth_10.ebit}}.".format(word),
                                table)
            assert filled.text == "EBIT would {} by EUR -88,244.".format(word)
            assert figures.check_filled(filled, run) == []


# =============================================================================
# Item 5: "12 month" is a period name for the slot counter
# =============================================================================

class Test10eItem5TwelveMonths:
    @pytest.mark.parametrize("text", [
        "trailing 12 month revenue", "the trailing 12 months", "a 12-month view",
        "over the last 12 Months", "trailing 12 month revenue of {revenue.h2}"])
    def test_a_trailing_12_months_counts_no_digit(self, text):
        from src.slots import digits_outside_slots
        assert digits_outside_slots(text) == 0

    @pytest.mark.parametrize("text, digits", [
        ("the last 13 months", 2), ("24 months ahead", 2), ("112 months", 3),
        ("12 monthly payments", 2), ("1.12 months", 3), ("12 weeks", 2)])
    def test_only_the_number_12_beside_month(self, text, digits):
        from src.slots import digits_outside_slots
        assert digits_outside_slots(text) == digits

    def test_only_the_live_check_uses_the_counter(self):
        users = sorted(name for name, text in _shipped().items()
                       if "digits_outside_slots" in text)
        assert users == ["scripts/live_check.py", "src/slots.py"]


class TestEverything:
    def test_no_key_prefix_in_this_file(self):
        prefix = "-".join(("sk", "ant"))
        assert prefix not in (ROOT / "tests" / "test_step10e.py").read_text(encoding="utf-8")
