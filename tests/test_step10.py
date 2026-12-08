"""Step 10 on Project 2, line by line (the brief's section 6).

10a  no new arithmetic: the rule in the system prompt, the derived figures
     and the engine's sensitivity in the prompt, on both call paths, and
     every new figure in the figure list.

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


def _prompt(run, drivers=None):
    from src.step3_ai_engine import make_prompt
    return make_prompt(run["full"], run["pnl"], run["detail"],
                       run["drivers"] if drivers is None else drivers,
                       run["last"], run["periods"], run["flags"],
                       sensitivity=run["sens"])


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

    def test_line1_the_rule_once(self, sample):
        from src.step3_ai_engine import NO_NEW_ARITHMETIC, WHAT_IF_RULE
        assert NO_NEW_ARITHMETIC == RULE and WHAT_IF_RULE == WHAT_IF
        system = _prompt(sample).system
        assert system.count(RULE) == 1
        assert system.count(WHAT_IF) == 1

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

    def test_line3_the_page_path_with_edited_drivers(self, sample):
        """Re-forecast with revenue growth at 15% and COGS at 40%: the prompt
        the page sends gives the blocks worked from those drivers."""
        from src.slots import render
        from src.step3_ai_engine import _derived_lines, _sensitivity_lines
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
                                                     edited["periods"]))[0],
            "sensitivity": render(_sensitivity_lines(edited["sens"]))[0],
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


def _new_numbers(run, prompt):
    """{key: value} for every number Step 10a added to the prompt: the keys
    first met in the derived block and the sensitivity block, and the cost
    per head."""
    from src.slots import render
    from src.step3_ai_engine import (_cac_lines, _driver_lines, _headcount_lines,
                                     _pnl_lines, _seasonality_lines)
    _, earlier = render([*_pnl_lines(run["pnl"], run["periods"]),
                         *_seasonality_lines(run["detail"]),
                         *_headcount_lines(run["detail"]), *_cac_lines(run["detail"]),
                         *_driver_lines(run["drivers"])])
    return {k: v for k, v in prompt.slots.items()
            if k not in earlier or k.startswith("cost_per_head.")}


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
        prompt = _prompt(sample)
        new = _new_numbers(sample, prompt)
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
