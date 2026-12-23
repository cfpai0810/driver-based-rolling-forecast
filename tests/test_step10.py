"""Step 10 on Project 2, line by line (the brief's section 6).

10a  no new arithmetic: the rule in the system prompt, the derived figures
     and the engine's sensitivity in the prompt, on both call paths, and
     every new figure in the figure list;
10b  the slot pilot: config.NUMBERS_MODE, the slots prompt, filling, the
     check on the filled text, the audit line, the sign-off and the page;
10c  Step 9's carried items: the exact-half sentence, no truncated reason,
     the README's rates;
10d  the live check, twice: figures, then slots.

No test reaches the network or needs a key: a fake client plays the model.
"""

import json
import re
from decimal import Decimal

import pytest

from tests import step9_fakes as fakes
from tests.test_step9 import (  # noqa: F401  (fixtures and helpers)
    EXAMPLE_FLAGS, INPUTS, OUTCOMES, IDS, ROOT, TEXT, _app, _base_run, _flags_of,
    _live, _live_check_run, _run_markdown, base_run, cli,
)

# The rule, word for word (the brief's section 3), and P2's own sentence
RULE = ("Use only the figures given. Do not work out any new figure: no totals, "
        "shares, averages, differences, growth rates or what-ifs of your own. If a "
        "figure you want is not given, make the point without a number.")
WHAT_IF = "For a what-if, use only the sensitivity block."
SLOTS_RULE = ("Write every number as its key in braces, exactly as listed, for example "
              "{revenue.h2}. Never type a digit yourself, except in a date or a period "
              "name. Python fills in each value.")
FILLED_LINE = ("In this text, every number in a slot was filled in by Python from its "
               "own figures.")
RISK_BULLET = ("The assumption to challenge most, the scenario from the sensitivity "
               "block that would most change the outlook, the metric to watch.")

# The two blocks for the sample, exactly as the prompt gives them. The
# brief's lines, plus "Margins for H2" (the output format asks for the H2
# margins); the COGS lines put "of revenue" after both rates
DERIVED_BLOCK = """\
  Quarter totals (Q3 = 2026-07 to 2026-09, Q4 = 2026-10 to 2026-12):
    Revenue                  Q3 3,825,037   Q4 4,665,835
    COGS                     Q3 1,598,866   Q4 1,950,319
    Gross Profit             Q3 2,226,172   Q4 2,715,516
    Personnel Cost           Q3   841,750   Q4   890,500
    Marketing Spend          Q3   243,000   Q4   291,000
    IT Infrastructure        Q3   135,000   Q4   135,000
    R&D Expense              Q3   850,403   Q4 1,012,844
    Total OpEx               Q3 2,070,153   Q4 2,329,344
    Operating Profit (EBIT)  Q3   156,018   Q4   386,172
  Share of the H2 total: Revenue Q3 45.0%, Q4 55.0%; Operating Profit (EBIT) Q3 28.8%, Q4 71.2%
  Share of H2 Total OpEx: Personnel Cost 39.4%, Marketing Spend 12.1%, IT Infrastructure 6.1%, R&D Expense 42.4%
  Margins by month, 2026-07 to 2026-12: gross 58.2% each month; EBIT 4.5%, 1.9%, 5.6%, 5.9%, 7.6%, 11.0%
  Margins for H2: gross 58.2%, EBIT 6.4%
  Monthly average revenue: trailing 12 months 1,206,250; H2 forecast 1,415,145"""
SENSITIVITY_BLOCK = """\
  Each line moves one driver and holds the rest, worked by the forecast engine.
  Revenue growth 10% instead of 12%: H2 revenue -151,623, gross profit -88,244, EBIT -88,244
  Revenue growth 14% instead of 12%: H2 revenue +151,623, gross profit +88,244, EBIT +88,244
  COGS 40.8% instead of 41.8% of revenue: gross profit +84,909, EBIT +84,909
  COGS 42.8% instead of 41.8% of revenue: gross profit -84,909, EBIT -84,909"""
# The brief's own lines of the derived block, word for word
BRIEF_DERIVED_LINES = [line for line in DERIVED_BLOCK.splitlines()
                       if not line.startswith("  Margins for H2")]
# The sensitivity, as the brief gives it: (driver, rate, base, changes)
BRIEF_SENSITIVITY = [
    ("Revenue", "10%", "12%", {"Revenue": -151623, "Gross Profit": -88244,
                               "Operating Profit (EBIT)": -88244}),
    ("Revenue", "14%", "12%", {"Revenue": 151623, "Gross Profit": 88244,
                               "Operating Profit (EBIT)": 88244}),
    ("COGS", "40.8%", "41.8%", {"Gross Profit": 84909, "Operating Profit (EBIT)": 84909}),
    ("COGS", "42.8%", "41.8%", {"Gross Profit": -84909, "Operating Profit (EBIT)": -84909}),
]
# The stored example's file, byte for byte as on main
EXAMPLE_SHA256 = "c1b1d79261899e58eacbba962c1a2638e6448bfeeafbf6ccc56cad24d5f9f679"


def _engine_inputs():
    from config import (ACTUALS_FILE, CUSTOMER_FILE, DRIVER_FILE, HEADCOUNT_FILE,
                        OPERATIONAL_FILE)
    from src.step1_data_loader import (detect_boundary, load_actuals, load_customer_targets,
                                       load_drivers, load_headcount_schedule,
                                       load_operational_actuals)
    actuals = load_actuals(ACTUALS_FILE)
    last, periods = detect_boundary(actuals)
    return dict(actuals=actuals, drivers=load_drivers(DRIVER_FILE),
                operational=load_operational_actuals(OPERATIONAL_FILE),
                headcount=load_headcount_schedule(HEADCOUNT_FILE),
                customers=load_customer_targets(CUSTOMER_FILE),
                last=last, periods=periods, seasonal_year=int(last[:4]) - 1)


def _forecast(overrides=None):
    """The forecast, its P&L and its sensitivity, with any driver overrides."""
    from src.step2_forecast_engine import build_pnl, calculate_forecast, run_sensitivity
    e = _engine_inputs()
    args = (e["actuals"], e["drivers"], e["operational"], e["headcount"], e["customers"],
            e["last"], e["periods"], e["seasonal_year"])
    full, detail, flags = calculate_forecast(*args, driver_overrides=overrides)
    pnl = build_pnl(full, e["periods"])
    sens = run_sensitivity(*args, driver_overrides=overrides)
    return dict(e, full=full, detail=detail, flags=flags, pnl=pnl, sens=sens)


@pytest.fixture(scope="module")
def sample():
    return _forecast()


def _prompt(run, mode="figures", drivers=None):
    from src.step3_ai_engine import make_prompt
    return make_prompt(run["full"], run["pnl"], run["detail"],
                       run["drivers"] if drivers is None else drivers,
                       run["last"], run["periods"], run["flags"],
                       sensitivity=run["sens"], mode=mode)


def _block(text, tag):
    return text.split("<{}>\n".format(tag))[1].split("\n</{}>".format(tag))[0]


def _figures_of(run, **kwargs):
    from src import figures
    return figures.build(run["full"], run["pnl"], run["detail"], run["drivers"],
                         run["flags"], run["last"], run["periods"], run["headcount"],
                         run["customers"], sensitivity=run["sens"], **kwargs)


# =============================================================================
# 10a: no new arithmetic
# =============================================================================

class Test10aTheRule:
    """Line 1: the rule text once in the system prompt, and P2's sentence."""

    @pytest.mark.parametrize("mode", ["figures", "slots"])
    def test_line1_the_rule_once(self, sample, mode):
        from src.step3_ai_engine import NO_NEW_ARITHMETIC, WHAT_IF_RULE
        assert NO_NEW_ARITHMETIC == RULE and WHAT_IF_RULE == WHAT_IF
        system = _prompt(sample, mode).system
        assert system.count(RULE) == 1
        assert system.count(WHAT_IF) == 1
        assert system.count(SLOTS_RULE) == (1 if mode == "slots" else 0)

    def test_line3_the_risk_bullet_names_the_sensitivity_block(self, sample):
        system = _prompt(sample).system
        assert " ".join(system.split()).count(RISK_BULLET) == 1
        assert "the scenario that would most change" not in system

    def test_the_sentences_go_to_the_model_on_both_paths(self, cli, capsys):
        outcome = fakes.reply([fakes.text_block(TEXT)])
        code, _, _, client, _ = cli(outcome, capsys)
        assert code == 0
        cli_request = client.requests[0]
        at, page_client = _live(outcome)
        page_request = page_client.requests[0]
        for request in (cli_request, page_request):
            assert request["system"].count(RULE) == 1
            assert request["system"].count(WHAT_IF) == 1
        # The same prompt on both paths
        assert cli_request["system"] == page_request["system"]
        assert cli_request["messages"] == page_request["messages"]


class Test10aTheBlocks:
    """Line 3: the two blocks hold the brief's values; the sensitivity is the
    engine's own; the edited-drivers page path builds them from its drivers."""

    def test_line3_the_blocks_for_the_sample(self, sample):
        user = _prompt(sample).user
        assert _block(user, "derived_figures") == DERIVED_BLOCK
        assert _block(user, "sensitivity") == SENSITIVITY_BLOCK
        for line in BRIEF_DERIVED_LINES:
            assert line in user.splitlines()
        # After <driver_assumptions>, before <data_flags>
        order = [user.index(tag) for tag in ("</driver_assumptions>", "<derived_figures>",
                                             "<sensitivity>", "<data_flags>")]
        assert order == sorted(order)

    def test_line3_the_sensitivity_values(self, sample):
        from src.step3_ai_engine import rate_text
        got = [(s.driver, rate_text(s.rate), rate_text(s.base),
                {line: round(v) for line, v in s.changes.items()}) for s in sample["sens"]]
        assert got == BRIEF_SENSITIVITY

    def test_line3_each_sensitivity_line_rerun_through_the_engine(self, sample):
        """Each line again, by hand: the engine rerun with that one driver
        moved, every other as the run has it, against the base P&L."""
        from src.step2_forecast_engine import build_pnl, calculate_forecast
        e = sample
        base = {row["line"]: float(row["total"]) for _, row in sample["pnl"].iterrows()}
        methods = {row["line_item"]: row["driver_type"] for _, row in e["drivers"].iterrows()}
        assert len(sample["sens"]) == 4
        for s in sample["sens"]:
            full, _, _ = calculate_forecast(
                e["actuals"], e["drivers"], e["operational"], e["headcount"],
                e["customers"], e["last"], e["periods"], e["seasonal_year"],
                driver_overrides={s.driver: {"method": methods[s.driver], "value": s.rate}})
            totals = {row["line"]: float(row["total"])
                      for _, row in build_pnl(full, e["periods"]).iterrows()}
            for line, change in s.changes.items():
                assert change == pytest.approx(totals[line] - base[line], abs=1e-6)
            if s.driver == "COGS":
                assert totals["Revenue"] == base["Revenue"]

    def test_the_steps_live_in_config(self, sample):
        import config
        assert config.SENSITIVITY_GROWTH_STEP == 0.02
        assert config.SENSITIVITY_COGS_STEP == 0.01
        rates = [(s.driver, round(s.rate - s.base, 10)) for s in sample["sens"]]
        assert rates == [("Revenue", -0.02), ("Revenue", 0.02),
                         ("COGS", -0.01), ("COGS", 0.01)]

    def test_each_figure_is_rounded_once(self, sample):
        """A quarter total is the months' exact values summed, then rounded:
        Q3 revenue is 3,825,037.25, though its rounded months sum to
        3,825,037; EBIT's Q4 is 386,172.06."""
        from src.step2_forecast_engine import derive_figures
        d = derive_figures(sample["full"], sample["pnl"], sample["periods"])
        assert d.quarter_totals["Revenue"]["Q3"] == pytest.approx(3825037.25)
        assert d.quarter_totals["Operating Profit (EBIT)"]["Q4"] == pytest.approx(386172.06)
        assert d.trailing_average == 1206250.0

    def test_line3_the_page_path_with_edited_drivers(self, sample, monkeypatch):
        """Re-forecast with revenue growth at 15% and COGS at 40%: the prompt
        the page sends gives the blocks worked from those drivers. In figures
        mode, set since slots became the default (Step 10e); the slots page
        path with edited drivers is line 8's test."""
        import config
        from src.slots import render
        from src.step3_ai_engine import _derived_lines, _sensitivity_lines
        monkeypatch.setattr(config, "NUMBERS_MODE", "figures")
        client = fakes.RecordingClient(fakes.reply([fakes.text_block(TEXT)]))
        at = _app()
        at.run()
        at.number_input(key="value_revenue").set_value(15.0)
        at.number_input(key="value_cogs").set_value(40.0)
        next(b for b in at.button if b.label == "Re-forecast").click().run()
        at.session_state["live_client"] = client
        at.run()
        next(b for b in at.button if b.label == "Write commentary").click().run()
        assert not at.exception
        sent = client.requests[0]["messages"][0]["content"]
        overrides = at.session_state["_adj_overrides"]
        edited = _forecast(overrides)
        expected = {
            "derived_figures": render(_derived_lines(edited["full"], edited["pnl"],
                                                     edited["periods"]), "figures")[0],
            "sensitivity": render(_sensitivity_lines(edited["sens"]), "figures")[0],
        }
        for tag in ("derived_figures", "sensitivity"):
            assert _block(sent, tag) == expected[tag]
            assert _block(sent, tag) != _block(_prompt(sample).user, tag)
        assert "  Revenue growth 13% instead of 15%: " in sent
        assert "  COGS 39% instead of 40% of revenue: " in sent
        assert "Share of the H2 total: Revenue Q3 45.0%" in sent


# The key's line name, as a text names it (line 6)
_KEY_NAMES = {
    "revenue": "Revenue", "cogs": "COGS", "gross_profit": "Gross Profit",
    "personnel": "Personnel Cost", "marketing": "Marketing Spend",
    "it": "IT Infrastructure", "rnd": "R&D Expense", "opex": "Total OpEx",
    "ebit": "Operating Profit (EBIT)",
}


def _new_numbers(prompt):
    """{key: value} for every number Step 10a added to the prompt: the
    derived block, the sensitivity block and the cost per head."""
    keys = set()
    for tag in ("derived_figures", "sensitivity"):
        keys |= set(re.findall(r"\{([^{}\n]+)\} = ", _block(prompt.user, tag)))
    keys |= {k for k in prompt.slots if k.startswith("cost_per_head.")}
    return {k: prompt.slots[k] for k in prompt.slots if k in keys}


def _sentence(key, value):
    head, _, tail = key.partition(".")
    if head in ("share_q3", "share_q4", "share_opex"):
        name = _KEY_NAMES[tail]
    elif head == "gross_margin":
        name = "gross margin"
    elif head == "ebit_margin":
        name = "EBIT"
    elif head in ("avg_revenue",):
        name = "Revenue"
    elif head == "cost_per_head":
        name = "Personnel Cost"
    elif head == "sens":
        part = key.split(".")[-1]
        name = ({"rate": "Revenue" if ".growth_" in key else "COGS"}.get(part)
                or _KEY_NAMES[part])
    elif head in ("growth",):
        name = "Revenue"
    elif head == "cogs" and tail == "margin":
        name = "COGS"
    else:
        name = _KEY_NAMES[head]
    return "{} is {}.".format(name, value)


class Test10aTheFigureList:
    """Line 6: a text that uses every number 10a added, as the prompt writes
    it, gives no flag; line 7: the stored example's flags are unchanged."""

    def test_line6_every_new_number_gives_no_flag(self, sample):
        from src import figures
        prompt = _prompt(sample, "slots")
        new = _new_numbers(prompt)
        assert len(new) == 58
        run = _figures_of(sample)
        # With the currency code, as a slot writes it, and without, as the
        # figures prompt writes it
        for text in (" ".join(_sentence(k, v) for k, v in new.items()),
                     " ".join(_sentence(k, v.replace("EUR ", "")) for k, v in new.items())):
            assert figures.check(text, run) == [], text

    def test_line6_the_prompts_own_lines_give_no_flag(self, sample):
        """The new blocks' lines, each as a sentence, read by the check."""
        from src import figures
        user = _prompt(sample).user
        run = _figures_of(sample)
        lines = [line.strip() for tag in ("derived_figures", "sensitivity")
                 for line in _block(user, tag).splitlines()]
        lines.append("Cost per head: EUR 78,000 a year (EUR 6,500 a month)")
        for line in lines:
            assert figures.check(line.rstrip(".") + ".", run) == [], line

    def test_line6_an_opex_share_reads_against_total_opex_too(self, sample):
        """7 December's sentence: its 42.4% now passes; its EUR 1,863,247
        still binds to total OpEx, the name in its clause (a known limit)."""
        from src import figures
        text = ("R&D compounds at 6% a month from EUR 267,120 to EUR 357,467, making it "
                "EUR 1,863,247 or 42.4% of total OpEx.")
        assert [f.text for f in figures.check(text, _figures_of(sample))] == ["EUR 1,863,247"]
        assert figures.check("Total OpEx is 42.4% R&D.", _figures_of(sample)) == []

    def test_line7_the_stored_example_is_checked_as_before(self, base_run):
        from streamlit_app.lib.example_run import EXAMPLE
        assert _flags_of(EXAMPLE["commentary"], base_run) == EXAMPLE_FLAGS
        # Against 10a's figures its "10%" would pass: the sensitivity gives
        # 10% now, but the text was written before the prompt gave it
        from src import figures
        live = figures.check(EXAMPLE["commentary"], _figures_of(_forecast()))
        assert ("numeric", "10%", "Revenue") not in [(f.kind, f.text, f.figure)
                                                     for f in live]

    def test_line7_the_worked_example_on_the_page(self, base_run):
        from src import figures
        from streamlit_app.lib.example_run import EXAMPLE
        from streamlit_app.lib.figure_box import figure_box_html
        at = _app()
        at.run()
        run = figures.build(base_run["full"], base_run["pnl"], base_run["detail"],
                            base_run["drivers"], base_run["flags"], base_run["last"],
                            base_run["periods"], base_run["headcount"],
                            base_run["customers"], derived=False)
        flags = figures.check(EXAMPLE["commentary"], run)
        assert [(f.kind, f.text, f.figure) for f in flags] == EXAMPLE_FLAGS
        boxes = [m.value for m in at.tabs[0].markdown if "Figures and words to check" in m.value]
        assert boxes == [figure_box_html(flags)]

    def test_line7_the_stored_example_is_byte_for_byte(self):
        from src.hashing import file_sha256
        assert file_sha256(ROOT / "streamlit_app" / "lib" / "example_run.py") == EXAMPLE_SHA256


# =============================================================================
# 10b: the slot pilot
# =============================================================================

def _defs(user):
    """Every "{key} = value" line of a slots prompt, in order."""
    return re.findall(r"^  \{([^{}\n]+)\} = (.+)$", user, flags=re.MULTILINE)


# A number in the figures prompt that is a label's, not a figure: a period,
# a year, a month's index name, "12 months", "12M"
_LABEL_NUMBERS = re.compile(
    r"\d{4}-\d{2}|(?<![\d,.])(?:19|20)\d{2}(?![\d,.])|Month \d{2}|[QH]\d"
    r"|12 months|12M|6-month")
_NUMBER = re.compile(r"(?<![\w.])[-+]?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(%)?")


def _numbers(text):
    """The figures in a text, as (size, per cent): sign and currency left out."""
    text = _LABEL_NUMBERS.sub(" ", text)
    return {(Decimal((m.group(1) + (m.group(2) or "")).replace(",", "")), bool(m.group(3)))
            for m in _NUMBER.finditer(text)}


class Test10bTheSlotsPrompt:
    """Line 8: the mode switch, and the closed list of keys."""

    def test_line8_slots_is_the_default(self):
        """Step 10e: slots became the default (the verdict of 13 December)."""
        import config
        from src import slots
        assert config.NUMBERS_MODE == "slots"
        assert slots.numbers_mode() == "slots"
        assert slots.MODES == ("figures", "slots")

    def test_line8_an_unknown_mode_stops(self, monkeypatch):
        import config
        from src import slots
        monkeypatch.setattr(config, "NUMBERS_MODE", "digits")
        with pytest.raises(ValueError, match="must be 'figures' or 'slots'"):
            slots.numbers_mode()

    def test_line8_every_number_has_one_key_that_resolves(self, sample):
        prompt = _prompt(sample, "slots")
        defs = _defs(prompt.user)
        keys = [k for k, _ in defs]
        # Each key defined once, each with the value the table fills in
        assert len(keys) == len(set(keys)) == len(prompt.slots) == 165
        assert dict(defs) == prompt.slots
        # Every key named anywhere resolves
        named = set(re.findall(r"\{([^{}\n]+)\}", prompt.user))
        assert named <= set(prompt.slots)
        # No number is left outside a key, but a date or a period name
        from src.slots import digits_outside_slots
        body = re.sub(r"^  \{[^{}\n]+\} = .+$", "", prompt.user, flags=re.MULTILINE)
        assert digits_outside_slots(body) == 0

    def test_line8_the_keys_are_exactly_the_figures_prompts_numbers(self, sample):
        figures_user = _prompt(sample, "figures").user
        slots_prompt = _prompt(sample, "slots")
        assert _numbers(figures_user) == {
            n for value in slots_prompt.slots.values() for n in _numbers(value)}

    def test_line8_the_brief_keys(self, sample):
        slots = _prompt(sample, "slots").slots
        assert slots["revenue.h2"] == "EUR 8,490,872"
        for code in ("revenue", "cogs", "gross_profit", "personnel", "marketing", "it",
                     "rnd", "opex", "ebit"):
            for period in ("2026_07", "2026_08", "2026_09", "2026_10", "2026_11",
                           "2026_12", "q3", "q4", "h2"):
                assert "{}.{}".format(code, period) in slots
        assert slots["share_q3.revenue"] == "45.0%"
        assert slots["share_opex.rnd"] == "42.4%"
        assert slots["gross_margin.2026_07"] == "58.2%"
        assert slots["growth"] == "12%" and slots["cac"] == "EUR 1,200"
        assert slots["campaign_fixed"] == "EUR 25,000"
        assert slots["cost_per_head.month"] == "EUR 6,500"
        assert [slots["season.{:02d}".format(m)] for m in (1, 12)] == ["0.859", "1.227"]
        assert slots["sens.growth_10.ebit"] == "EUR -88,244"
        assert slots["sens.cogs_42_8.gross_profit"] == "EUR -84,909"

    def test_line8_both_paths_use_the_slots_prompt(self, sample, cli, capsys, monkeypatch):
        import config
        monkeypatch.setattr(config, "NUMBERS_MODE", "slots")
        outcome = fakes.reply([fakes.text_block(SLOTTED)])
        code, _, _, client, _ = cli(outcome, capsys)
        assert code == 0
        at, page_client = _live(outcome)
        expected = _prompt(sample, "slots")
        for request in (client.requests[0], page_client.requests[0]):
            assert request["system"] == expected.system
            assert request["messages"][0]["content"] == expected.user

    def test_line8_the_page_path_with_edited_drivers_in_slots(self, monkeypatch):
        import config
        monkeypatch.setattr(config, "NUMBERS_MODE", "slots")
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


# Fake slotted replies (line 9)
SLOTTED = ("FORECAST OVERVIEW\nH2 2026 revenue is {revenue.h2}, with gross profit of "
           "{gross_profit.h2} at a {gross_margin.h2} margin and operating profit of "
           "{ebit.h2} at {ebit_margin.h2}. August is the weakest month at "
           "{ebit.2026_08}. Q4 carries {share_q4.ebit} of H2 operating profit.\n\n"
           "KEY RISKS AND RECOMMENDATIONS\n- **Revenue growth of "
           "{sens.growth_10.rate} instead of {growth}** would move EBIT by "
           "{sens.growth_10.ebit}.\n\nDATA FLAGS\nNo flags raised.")
FILLED = ("FORECAST OVERVIEW\nH2 2026 revenue is EUR 8,490,872, with gross profit of "
          "EUR 4,941,688 at a 58.2% margin and operating profit of EUR 542,191 at "
          "6.4%. August is the weakest month at EUR 22,354. Q4 carries 71.2% of H2 "
          "operating profit.\n\nKEY RISKS AND RECOMMENDATIONS\n- **Revenue growth of "
          "10% instead of 12%** would move EBIT by EUR -88,244.\n\nDATA FLAGS\n"
          "No flags raised.")
UNKNOWN = SLOTTED.replace("{share_q4.ebit}", "{share_q5.ebit}")
UNKNOWN_FILLED = FILLED.replace("71.2%", "[unknown figure: share_q5.ebit]")
UNKNOWN_REASON = "The model named a figure that does not exist: share_q5.ebit."
TYPED = SLOTTED.replace("August is the weakest month at {ebit.2026_08}.",
                        "August is the weakest month at EUR 23,354.")
WORDED = SLOTTED.replace("August is the weakest month at {ebit.2026_08}.",
                        "August EBIT is a loss of {ebit.2026_08}.")
LONE = SLOTTED.replace("No flags raised.", "No flags raised { as the data shows.")


def _kinds(flags):
    return [(f.kind, f.text, f.figure) for f in flags]


class Test10bFilling:
    """Line 9: the fakes, unit by unit; each also on both paths below."""

    def test_all_known_slots_fill_exactly(self, sample):
        from src import figures, slots
        prompt = _prompt(sample, "slots")
        filled = slots.fill(SLOTTED, prompt.slots)
        assert filled.text == FILLED
        assert filled.unknown == ()
        assert filled.used == ("revenue.h2", "gross_profit.h2", "gross_margin.h2", "ebit.h2",
                               "ebit_margin.h2", "ebit.2026_08", "share_q4.ebit",
                               "sens.growth_10.rate", "growth", "sens.growth_10.ebit")
        assert figures.check_filled(filled, _figures_of(sample)) == []

    def test_an_unknown_slot_is_never_filled(self, sample):
        from src import figures, slots
        filled = slots.fill(UNKNOWN, _prompt(sample, "slots").slots)
        assert filled.text == UNKNOWN_FILLED and filled.unknown == ("share_q5.ebit",)
        flags = figures.check_filled(filled, _figures_of(sample))
        assert [f.reason for f in flags] == [UNKNOWN_REASON]
        assert figures.box_lines(flags) == [UNKNOWN_REASON]

    @pytest.mark.parametrize("slot", ["{Revenue.h2}", "{ revenue.h2 }", "{revenue.H2}",
                                      "{revenue.h2.}", "{revenue h2}", "{8,490,872}"])
    def test_a_near_miss_is_unknown_not_guessed(self, sample, slot):
        from src import slots
        filled = slots.fill("Revenue is {}.".format(slot), _prompt(sample, "slots").slots)
        assert filled.text == "Revenue is [unknown figure: {}].".format(slot[1:-1])
        assert "8,490,872" not in filled.text.replace(slot[1:-1], "")

    @pytest.mark.parametrize("text", ["No flags { raised.", "No flags } raised.",
                                      "Revenue is {revenue.h2", "Revenue is revenue.h2}",
                                      "{}", "{\n}"])
    def test_a_lone_brace_is_left_as_written(self, sample, text):
        from src import slots
        filled = slots.fill(text, _prompt(sample, "slots").slots)
        assert filled.text == text and filled.used == filled.unknown == ()

    def test_a_slot_inside_braces(self, sample):
        from src import slots
        filled = slots.fill("{{revenue.h2}}", _prompt(sample, "slots").slots)
        assert filled.text == "{EUR 8,490,872}"

    def test_a_wrong_number_typed_outside_a_slot_is_flagged(self, sample):
        from src import figures, slots
        filled = slots.fill(TYPED, _prompt(sample, "slots").slots)
        assert _kinds(figures.check_filled(filled, _figures_of(sample))) == [
            ("numeric", "EUR 23,354", None)]

    def test_a_wrong_direction_word_beside_a_slot_is_flagged(self, sample):
        from src import figures, slots
        filled = slots.fill(WORDED, _prompt(sample, "slots").slots)
        assert _kinds(figures.check_filled(filled, _figures_of(sample))) == [
            ("direction", "loss", "EBIT")]

    def test_a_filled_value_never_hides_a_typed_number(self, sample):
        """A filled "2" (the hires) does not mask the "2" of a typed "2.5%"."""
        from src import figures, slots
        filled = slots.fill("Personnel Cost: {headcount.2026_07.hires} hires, and "
                            "personnel is 2.9% of revenue.", _prompt(sample, "slots").slots)
        assert filled.text.startswith("Personnel Cost: 2 hires")
        assert _kinds(figures.check_filled(filled, _figures_of(sample))) == [
            ("numeric", "2.9%", "personnel")]

    def test_a_filled_value_is_skipped_whatever_its_sentence_names(self, sample):
        """Read as typed, EBIT's value beside "Revenue" would be flagged; filled, it is
        right by construction and the numeric check skips it."""
        from src import figures, slots
        filled = slots.fill("Revenue is {ebit.h2} in H2.", _prompt(sample, "slots").slots)
        assert filled.text == "Revenue is EUR 542,191 in H2."
        assert _kinds(figures.check(filled.text, _figures_of(sample))) == [
            ("numeric", "EUR 542,191", "Revenue")]
        assert figures.check_filled(filled, _figures_of(sample)) == []

    def test_a_typed_number_equal_to_a_filled_value_is_read(self, sample):
        """Only the filled span is skipped, never the same text typed elsewhere."""
        from src import figures, slots
        filled = slots.fill("H2 EBIT is {ebit.h2}; Revenue is EUR 542,191.",
                            _prompt(sample, "slots").slots)
        assert _kinds(figures.check_filled(filled, _figures_of(sample))) == [
            ("numeric", "EUR 542,191", "Revenue")]

    @pytest.mark.parametrize("text, flagged", [
        ("H2 EBIT is -{ebit.h2}.", ("numeric", "-EUR 542,191", "EBIT")),
        ("H2 EBIT is \u2212{ebit.h2}.", ("numeric", "\u2212EUR 542,191", "EBIT")),
        ("H2 revenue is 1{revenue.h2}.", ("numeric", "1EUR", "Revenue")),
        ("H2 revenue is {revenue.h2}0.", ("numeric", "8720", "Revenue")),
        ("H2 revenue is {revenue.h2}m.", ("numeric", "EUR 8,490,872m", "Revenue")),
    ])
    def test_a_sign_or_digit_typed_against_a_slot_is_read_as_typed(self, sample, text,
                                                                   flagged):
        from src import figures, slots
        filled = slots.fill(text, _prompt(sample, "slots").slots)
        assert _kinds(figures.check_filled(filled, _figures_of(sample))) == [flagged]

    @pytest.mark.parametrize("text", ["H2 EBIT is {ebit.h2}.", "H2 EBIT is +{ebit.h2}.",
                                      "H2 revenue ({revenue.h2}) and EBIT ({ebit.h2}).",
                                      "Margins: {gross_margin.h2}, {ebit_margin.h2}."])
    def test_a_slot_that_stands_apart_is_skipped(self, sample, text):
        from src import figures, slots
        filled = slots.fill(text, _prompt(sample, "slots").slots)
        assert figures.check_filled(filled, _figures_of(sample)) == []

    def test_digits_outside_slots(self):
        from src.slots import digits_outside_slots
        assert digits_outside_slots(SLOTTED) == 0
        assert digits_outside_slots(TYPED) == 5
        assert digits_outside_slots("In 2026-08, Q3 and H2 2026, on 15 June: 3 hires") == 1


def _signed(at):
    at.text_input(key="_signoff_reviewer").input("A. Reviewer").run()
    at.text_input(key="_signoff_sign").input("SIGN").run()
    at.button(key="_signoff_button").click().run()
    assert not at.exception


class Test10bOnBothPaths:
    """Lines 9 and 10: the fakes on the command line and the page, the audit
    line, the sign-off and the fixed line."""

    @pytest.fixture(autouse=True)
    def slots_mode(self, monkeypatch):
        import config
        monkeypatch.setattr(config, "NUMBERS_MODE", "slots")

    @pytest.mark.parametrize("reply, shown, kinds", [
        (SLOTTED, FILLED, []),
        (UNKNOWN, UNKNOWN_FILLED, [("slot", "[unknown figure: share_q5.ebit]", None)]),
        (TYPED, FILLED.replace("EUR 22,354", "EUR 23,354"),
         [("numeric", "EUR 23,354", None)]),
        (WORDED, FILLED.replace("August is the weakest month at EUR 22,354.",
                                "August EBIT is a loss of EUR 22,354."),
         [("direction", "loss", "EBIT")]),
        (LONE, FILLED.replace("No flags raised.", "No flags raised { as the data shows."),
         []),
    ], ids=["all known", "unknown", "typed number", "direction word", "lone brace"])
    def test_line9_on_the_command_line(self, cli, capsys, reply, shown, kinds):
        from src.lineage import text_sha256
        code, stdout, (line,), client, read = cli(
            fakes.reply([fakes.text_block(reply)]), capsys)
        assert code == 0
        assert shown in stdout and FILLED_LINE in stdout
        assert reply not in stdout
        assert [(f["kind"], f["text"], f["figure"]) for f in line["figure_check"]] == kinds
        if kinds and kinds[0][0] == "slot":
            assert UNKNOWN_REASON in stdout
        # Line 10: the audit line keeps both texts, hashed, and the slots
        assert line["numbers_mode"] == "slots"
        assert line["slotted_text"] == reply and line["filled_text"] == shown
        assert line["slotted_text_sha256"] == text_sha256(reply)
        assert line["filled_text_sha256"] == text_sha256(shown)
        assert line["commentary_sha256"] == text_sha256(shown)
        assert line["slots_unknown"] == (["share_q5.ebit"] if reply == UNKNOWN else [])
        assert "revenue.h2" in line["slots_used"]

    def test_line10_the_command_line_sign_off_signs_the_filled_text(self, cli, capsys,
                                                                    monkeypatch):
        import review
        import src.step4_output_writer as writer
        from src.lineage import text_sha256
        code, _, (line,), _, _ = cli(fakes.reply([fakes.text_block(SLOTTED)]), capsys)
        monkeypatch.setattr(review, "AUDIT_LOG", writer.AUDIT_LOG)
        review.mark_reviewed("A. Reviewer")
        signed = json.loads(writer.AUDIT_LOG.read_text(encoding="utf-8").splitlines()[-1])
        assert signed["signed_text_sha256"] == text_sha256(FILLED)
        assert signed["signed_text_sha256"] != text_sha256(SLOTTED)

    @pytest.mark.parametrize("reply, shown, kinds", [
        (SLOTTED, FILLED, []),
        (UNKNOWN, UNKNOWN_FILLED, [("slot", "[unknown figure: share_q5.ebit]", None)]),
        (TYPED, FILLED.replace("EUR 22,354", "EUR 23,354"),
         [("numeric", "EUR 23,354", None)]),
        (WORDED, FILLED.replace("August is the weakest month at EUR 22,354.",
                                "August EBIT is a loss of EUR 22,354."),
         [("direction", "loss", "EBIT")]),
        (LONE, FILLED.replace("No flags raised.", "No flags raised { as the data shows."),
         []),
    ], ids=["all known", "unknown", "typed number", "direction word", "lone brace"])
    def test_line9_on_the_page(self, reply, shown, kinds):
        from src.lineage import text_sha256
        from streamlit_app.lib.figure_box import figure_box_html
        at, _ = _live(fakes.reply([fakes.text_block(reply)]))
        assert at.session_state["_commentary_text"] == shown
        flags = at.session_state["_commentary_flags"]
        assert _kinds(flags) == kinds
        assert figure_box_html(flags) in _run_markdown(at)
        if reply == UNKNOWN:
            assert UNKNOWN_REASON in figure_box_html(flags)
        # The fixed line, under the text
        assert FILLED_LINE in [c.value for c in at.tabs[1].caption]
        # Line 10: the session audit row, then the sign-off of the filled text
        (row,) = at.session_state["forecast_audit"]
        assert row["slotted_text"] == reply and row["filled_text"] == shown
        assert row["slotted_text_sha256"] == text_sha256(reply)
        assert row["filled_text_sha256"] == text_sha256(shown)
        assert row["slots_unknown"] == (["share_q5.ebit"] if reply == UNKNOWN else [])
        _signed(at)
        (row,) = at.session_state["forecast_audit"]
        assert row["status"] == "final"
        assert row["signed_text_sha256"] == text_sha256(shown)

    @pytest.mark.parametrize("name, outcome, code, shown", OUTCOMES[2:], ids=IDS[2:])
    def test_line9_every_failure_shows_nothing_on_the_command_line(
            self, cli, capsys, name, outcome, code, shown):
        exit_code, stdout, lines, _, read = cli(outcome, capsys)
        assert exit_code == 1 and lines == [] and read == []
        assert FILLED_LINE not in stdout

    @pytest.mark.parametrize("name, outcome, code, shown", OUTCOMES[2:], ids=IDS[2:])
    def test_line9_every_failure_shows_nothing_on_the_page(self, name, outcome, code,
                                                            shown):
        at, _ = _live(outcome)
        assert "_commentary_text" not in at.session_state
        assert FILLED_LINE not in [c.value for c in at.tabs[1].caption]
        try:
            rows = at.session_state["forecast_audit"]
        except KeyError:
            rows = []
        assert rows == []

    def test_the_figures_mode_page_shows_no_fixed_line(self, monkeypatch):
        import config
        monkeypatch.setattr(config, "NUMBERS_MODE", "figures")
        at, _ = _live(fakes.reply([fakes.text_block(TEXT)]))
        assert FILLED_LINE not in [c.value for c in at.tabs[1].caption]
        (row,) = at.session_state["forecast_audit"]
        assert "slotted_text" not in row


# =============================================================================
# 10c: Step 9's carried items
# =============================================================================

HALF = ("A figure that falls exactly on a half is also accepted as the prompt rounds it, "
        "so at that half a written value with more places than the prompt shows can pass.")


class Test10cCarriedItems:
    def test_line12_the_exact_half_sentence(self):
        readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
        assert readme.count(HALF) == 1
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / "streamlit_app" / "views" / "how_its_built.py"),
                               default_timeout=180).run()
        assert not at.exception
        assert [m.value for m in at.markdown].count("- " + HALF) == 1

    def test_line14_no_truncated_review_reason(self):
        from src.step4_output_writer import check_requires_review
        for path in ("src/step4_output_writer.py", "streamlit_app/views/forecast.py",
                     "main.py", "streamlit_app/lib/audit.py"):
            source = (ROOT / path).read_text(encoding="utf-8")
            assert "truncated" not in source.lower(), path
            assert "Consider raising MAX_TOKENS" not in source
            assert '== "max_tokens"' not in source
        assert not check_requires_review([], "max_tokens", "word " * 200, True)

    def test_line14_a_cut_off_reply_still_ends_with_reply_cut_off(self, cli, capsys):
        from streamlit_app.lib.errors import model_failure_message
        outcome = fakes.reply([fakes.thinking_block()], stop_reason="max_tokens")
        code, stdout, lines, _, _ = cli(outcome, capsys)
        assert code == 1 and lines == []
        assert stdout.rstrip().endswith(model_failure_message("reply_cut_off"))
        at, _ = _live(outcome)
        assert [e.value for e in at.tabs[1].error] == [model_failure_message("reply_cut_off")]

    def test_line15_the_readmes_rates_are_configs(self):
        import config
        readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
        rates = config.MODEL_RATES_USD_PER_MTOK
        rin, rout = rates[config.MODEL]
        assert ("`{}` at USD {:g} per million input tokens and USD {:g} per million "
                "output tokens".format(config.MODEL, rin, rout)) in readme
        from streamlit_app.lib.example_run import EXAMPLE
        ein, eout = rates[EXAMPLE["model"]]
        assert ("was written by `{}` and is costed at that model's rates, USD {:g} and "
                "USD {:g}".format(EXAMPLE["model"], ein, eout)) in readme


# =============================================================================
# 10d: the live check, prepared
# =============================================================================

class Test10dTheLiveCheck:
    def test_line16_two_calls_on_the_new_prompts(self, tmp_path, monkeypatch, sample):
        client = fakes.RecordingClient(fakes.reply([fakes.text_block(SLOTTED)]))
        lines, raw = _live_check_run(client, tmp_path, monkeypatch)
        # The two commentary calls first; Step 11's redraft follows them
        assert [line["mode"] for line in lines[:2]] == ["figures", "slots"]
        for request, mode in zip(client.requests, ("figures", "slots")):
            expected = _prompt(sample, mode)
            assert request["system"] == expected.system
            assert request["messages"][0]["content"] == expected.user
        figures_line, slots_line = lines[:2]
        # The figures call reads the reply as written: its braces are text
        assert figures_line["text"] == SLOTTED and "slotted_text" not in figures_line
        # The slots line: the filled text, the slotted text, the unknown
        # slots and the digits typed outside a slot
        assert slots_line["text"] == FILLED
        assert slots_line["slotted_text"] == SLOTTED
        assert slots_line["unknown_slots"] == []
        assert slots_line["digits_outside_slots"] == 0
        assert slots_line["flags"] == []

    def test_line16_the_slots_line_counts_what_was_typed(self, tmp_path, monkeypatch):
        client = fakes.RecordingClient(fakes.reply([fakes.text_block(TYPED.replace(
            "{share_q4.ebit}", "{share_q5.ebit}"))]))
        lines, _ = _live_check_run(client, tmp_path, monkeypatch)
        slots_line = lines[1]
        assert slots_line["unknown_slots"] == ["share_q5.ebit"]
        assert slots_line["digits_outside_slots"] == 5
        assert [f["kind"] for f in slots_line["flags"]] == ["slot", "numeric"]

    @pytest.mark.parametrize("name, outcome, code, shown", OUTCOMES[2:], ids=IDS[2:])
    def test_line16_a_failure_in_slots(self, name, outcome, code, shown, tmp_path,
                                       monkeypatch):
        lines, _ = _live_check_run(fakes.RecordingClient(outcome), tmp_path, monkeypatch)
        slots_line = lines[1]
        assert slots_line["code"] == code and slots_line["text"] is None
        assert (slots_line["slotted_text"], slots_line["unknown_slots"],
                slots_line["digits_outside_slots"]) == (None, None, None)

    def test_line16_the_branch_is_step10(self):
        from tests.test_step9 import _live_check
        # Step 11 moved the live check on to its own branch
        assert _live_check().BRANCH == "step11"


# =============================================================================
# Everything
# =============================================================================

class TestEverything:
    def test_line19_the_check_is_unchanged(self):
        from src.hashing import file_sha256
        assert file_sha256(ROOT / "src" / "checks.py") == (
            "cf4b2daa5505a420fd572e3c0780b1545396509b94f126d0f49a1d37d5428aba")

    def test_line20_no_key_prefix_in_this_file(self):
        prefix = "-".join(("sk", "ant"))
        assert prefix not in (ROOT / "tests" / "test_step10.py").read_text(encoding="utf-8")
