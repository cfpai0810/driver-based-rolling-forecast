# =============================================================================
# src/figures.py: the figures a run's commentary is checked against (Step 9b)
# =============================================================================
# The figure check (src/checks.py, P7's check, copied byte for byte) reads the
# digits, units, signs and direction words in a model's text and flags any
# that the figures Python computed do not support. It flags for the reviewer:
# it never blocks and never changes a sentence.
#
# This module builds those figures for one run, from the run's computed
# values only, never from the model's text:
# - every number the prompt gives the model (src/step3_ai_engine.py): the P&L
#   by month and in total, the revenue seasonality, the headcount build, the
#   customer acquisition plan and the driver assumptions;
# - every figure the forecast page shows for the run: the H1 and H2 tiles
#   with their margins and half-on-half changes, the P&L table (in EUR
#   thousands, with YTD, YTG, FY and % of revenue) and the operational inputs;
# - since Step 10a, every figure the prompt derives for the model: quarter
#   totals, each quarter's share of the half, each OpEx line's share of Total
#   OpEx, the margins, the average monthly revenue, the cost per head and the
#   sensitivity block.
# A forecast has no budget or last year to compare against. The sensitivity
# block's changes are each against the forecast (variances, with the line's
# polarity), and every step is given both ways, so a direction word always
# agrees with one of them and none is judged against them.
#
# The worked example is checked against the figures of the prompt it was
# written from, without Step 10a's (build(..., derived=False)): its text is a
# record, and its pinned flags do not change.
#
# Each line's figures carry every name the app shows for that line, plus the
# short forms the stored example uses ("EBIT" and "operating profit", "R&D",
# "personnel"). No name is an ordinary short word: the check matches names
# in any case, so a figure named "IT" would bind to the pronoun "it". IT
# Infrastructure is named in full only.
#
# The labels (the entity's name, the period names and the data flags' own
# text) are masked before the check reads a text, so their digits are never
# read as figures.
# =============================================================================

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from config import (
    COGS_ITEMS, CURRENCY_CODE, DEFAULT_ENTITY, OPEX_ITEMS, REVENUE_ITEMS,
)
from src.checks import COUNT, MONEY, PERCENT, Figure, Flag, check_text
from src.hashing import file_sha256
from src.slots import blank_filled, unknown_flags
from src.step2_forecast_engine import derive_figures

CHECKS_FILE = Path(__file__).with_name("checks.py")

# Words the check would match in ordinary prose: no figure may be named one
SHORT_WORDS = ("a", "an", "as", "at", "by", "in", "is", "it", "of", "on", "or",
               "the", "to")

# The names each P&L line goes by: the name the app shows, then the short
# forms the stored example uses
LINE_NAMES = {
    "Revenue": ("Revenue",),
    "COGS": ("COGS",),
    "Gross Profit": ("Gross Profit", "gross margin"),
    "Personnel Cost": ("Personnel Cost", "personnel", "headcount"),
    "Marketing Spend": ("Marketing Spend", "marketing", "CAC"),
    "IT Infrastructure": ("IT Infrastructure",),
    "R&D Expense": ("R&D Expense", "R&D"),
    "Total OpEx": ("Total OpEx", "OpEx", "operating expenses"),
    "Operating Profit (EBIT)": ("Operating Profit (EBIT)", "EBIT",
                                "operating profit"),
}
# The driver-detail figures belong to the line their driver forecasts
SEASONALITY_NAMES = ("seasonal indices", "seasonal index")

NOTHING_TO_FLAG = "The figure check found nothing to flag."
BOX_TITLE = "Figures and words to check"


@dataclass(frozen=True)
class RunFigures:
    """The figures and labels one run's text is checked against."""
    figures: tuple
    labels: tuple
    currency: str = CURRENCY_CODE


def _dec(value, places=2) -> Decimal:
    return Decimal(str(round(float(value), places)))


# A money figure as the prompt writes it (Step 9h). The prompt gives each
# amount with Python's own formatting ("{:,.0f}" in
# src/step3_ai_engine.py), which rounds half to even; the check rounds a
# figure half up at the precision written. The two differ only at an exact
# half (1,207,906.50 is written "1,207,906"), so there a money figure is also
# registered at the value the prompt shows. The check itself is unchanged.
PROMPT_MONEY_FORMAT = ".0f"


def _values(value, unit, places):
    """The values a figure is registered at: its own, to places; for money,
    also the value the prompt writes it at, where the check's own rounding of
    the first would not give that value."""
    own = _dec(value, places)
    if unit != MONEY:
        return (own,)
    shown = Decimal(format(float(value), PROMPT_MONEY_FORMAT))
    if own.quantize(shown, rounding=ROUND_HALF_UP) == shown:
        return (own,)
    return (own, shown)


class _Builder:
    def __init__(self):
        self.figures: list[Figure] = []
        self._seen: set[Figure] = set()

    def add(self, line, value, unit, places=2, names=None, against=None,
            higher_is_better=None):
        for name in (names or LINE_NAMES[line]):
            for number in _values(value, unit, places):
                figure = Figure(name, number, unit, against, higher_is_better)
                if figure not in self._seen:
                    self._seen.add(figure)
                    self.figures.append(figure)


def _actual_sum(full_df, items, periods):
    return float(full_df[(full_df["type"] == "actual")
                         & (full_df["line_item"].isin(items))
                         & (full_df["period"].isin(periods))]["value"].sum())


def build(full_df, pnl_df, driver_detail, drivers_df, flags, last_actual,
          forecast_periods, headcount_df=None, customer_df=None,
          sensitivity=None, derived=True) -> RunFigures:
    """The figures and labels for one run, from what Python computed for it.
    sensitivity is the run's run_sensitivity() lines, as its prompt gives
    them; derived=False leaves out Step 10a's derived figures, for the
    worked example, whose text was written before the prompt gave them."""
    b = _Builder()
    rows = {row["line"]: row for _, row in pnl_df.iterrows()}

    # The P&L the prompt gives and the page's table shows: each month and the
    # half's total, in euros and in the table's EUR thousands
    for line, row in rows.items():
        for period in forecast_periods + ["total"]:
            b.add(line, row[period], MONEY)
            b.add(line, round(float(row[period]) / 1000.0), COUNT, 0)

    # Margins and each line's share of revenue, by month and for the half
    revenue = rows["Revenue"]
    for line, row in rows.items():
        for period in forecast_periods + ["total"]:
            if float(revenue[period]):
                b.add(line, float(row[period]) / float(revenue[period]) * 100,
                      PERCENT, 1)

    # The page's H1 tiles and the table's YTD, FY and % Rev columns
    year = forecast_periods[0][:4]
    ytd_periods = sorted(full_df[(full_df["type"] == "actual")
                                 & (full_df["period"].str.startswith(year))]
                         ["period"].unique())
    h1_rev = _actual_sum(full_df, REVENUE_ITEMS, ytd_periods)
    h1_cogs = _actual_sum(full_df, COGS_ITEMS, ytd_periods)
    h1_opex = _actual_sum(full_df, OPEX_ITEMS, ytd_periods)
    ytd = {"Revenue": h1_rev, "COGS": h1_cogs, "Gross Profit": h1_rev - h1_cogs,
           "Total OpEx": h1_opex,
           "Operating Profit (EBIT)": h1_rev - h1_cogs - h1_opex}
    for line in OPEX_ITEMS:
        ytd[line] = _actual_sum(full_df, [line], ytd_periods)
    fy_rev = h1_rev + float(revenue["total"])
    for line, h1 in ytd.items():
        if line not in rows:
            continue
        h2 = float(rows[line]["total"])
        fy = h1 + h2
        for value in (h1, fy):
            b.add(line, value, MONEY)
            b.add(line, round(value / 1000.0), COUNT, 0)
        if h1_rev:
            b.add(line, h1 / h1_rev * 100, PERCENT, 1)
        if fy_rev:
            b.add(line, fy / fy_rev * 100, PERCENT, 1)
        if h1:
            b.add(line, (h2 - h1) / abs(h1) * 100, PERCENT, 1)

    # The revenue driver: the trailing twelve months, the growth assumption,
    # the annual target, the monthly base and the seasonal indices
    rev = driver_detail.get("Revenue")
    if isinstance(rev, dict) and "indices" in rev:
        b.add("Revenue", rev["trailing_12m"], MONEY)
        b.add("Revenue", rev["annual_target"], MONEY)
        b.add("Revenue", rev["monthly_base"], MONEY)
        b.add("Revenue", float(rev["yoy_growth"]) * 100, PERCENT, 1)
        for index in rev["indices"].values():
            b.add("Revenue", index, COUNT, 3,
                  names=LINE_NAMES["Revenue"] + SEASONALITY_NAMES)

    # The headcount build and the customer acquisition plan
    for line, detail in driver_detail.items():
        if not isinstance(detail, dict) or line not in LINE_NAMES:
            continue
        if "start_headcount" in detail:
            b.add(line, detail["start_headcount"], COUNT, 0)
            schedule = detail["schedule"].values()
            for step in schedule:
                for key in ("start", "hires", "attrition", "end"):
                    b.add(line, step[key], COUNT, 0)
                b.add(line, step["avg"], COUNT, 1)
                b.add(line, step["cph_month"], MONEY)
                b.add(line, step["cph_month"] * 12, MONEY)
            b.add(line, sum(s["hires"] for s in schedule), COUNT, 0)
            b.add(line, sum(s["attrition"] for s in schedule), COUNT, 0)
        elif any(isinstance(v, dict) and "new_customers" in v
                 for v in detail.values()):
            months = [v for v in detail.values() if isinstance(v, dict)]
            for step in months:
                b.add(line, step["new_customers"], COUNT, 0)
                b.add(line, step["cac"], MONEY)
                b.add(line, step["fixed"], MONEY)
                b.add(line, step["variable"], MONEY)
            b.add(line, sum(s["new_customers"] for s in months), COUNT, 0)
            b.add(line, sum(s["fixed"] for s in months), MONEY)
            b.add(line, sum(s["variable"] for s in months), MONEY)

    # The driver assumptions: each line's own rate or amount
    for _, row in drivers_df.iterrows():
        line, kind = row["line_item"], row["driver_type"]
        if line not in LINE_NAMES:
            continue
        value = float(row["driver_value"])
        if kind in ("seasonal_yoy", "margin_pct", "growth_pct", "fixed_growth"):
            b.add(line, value * 100, PERCENT, 1)
        elif kind == "fixed":
            b.add(line, value, MONEY)

    # The operational inputs the page shows: the attrition rate by month
    if headcount_df is not None and "Personnel Cost" in LINE_NAMES:
        for rate in headcount_df["attrition_rate"]:
            b.add("Personnel Cost", float(rate) * 100, PERCENT, 1)

    # Step 10a: what the prompt derives, and the engine's sensitivity
    if derived:
        _add_derived(b, derive_figures(full_df, pnl_df, forecast_periods))
    for line in sensitivity or ():
        _add_sensitivity(b, line)

    labels = [DEFAULT_ENTITY, last_actual] + list(forecast_periods) + [
        str(flag) for flag in flags]
    return RunFigures(tuple(b.figures), tuple(dict.fromkeys(labels)))


# The sensitivity's changes are against the forecast, and on every line it
# gives (revenue, gross profit, EBIT) higher is better
SENSITIVITY_AGAINST = "forecast"


def _add_derived(b, d):
    """The derived figures block (Step 10a), each under its line's names: an
    OpEx line's share of Total OpEx under Total OpEx's names too, as the text
    says it ("42.4% of total OpEx")."""
    for line, totals in d.quarter_totals.items():
        if line in LINE_NAMES:
            for value in totals.values():
                b.add(line, value, MONEY)
    for line, shares in d.quarter_shares.items():
        for value in shares.values():
            b.add(line, value, PERCENT, 1)
    for line, share in d.opex_shares.items():
        b.add(line, share, PERCENT, 1)
        b.add(line, share, PERCENT, 1, names=LINE_NAMES["Total OpEx"])
    for value in d.gross_margins.values():
        b.add("Gross Profit", value, PERCENT, 1)
    for value in d.ebit_margins.values():
        b.add("Operating Profit (EBIT)", value, PERCENT, 1)
    if d.half_margins:
        b.add("Gross Profit", d.half_margins["gross"], PERCENT, 1)
        b.add("Operating Profit (EBIT)", d.half_margins["ebit"], PERCENT, 1)
    if d.trailing_average is not None:
        b.add("Revenue", d.trailing_average, MONEY)
    b.add("Revenue", d.forecast_average, MONEY)


def _add_sensitivity(b, s):
    """One sensitivity line (Step 10a): the driver's rate and the rate it
    moved to, under the driver's line, at the places the prompt can write a
    rate with; and each line's change, a variance against the forecast."""
    b.add(s.driver, float(s.rate) * 100, PERCENT, 4)
    b.add(s.driver, float(s.base) * 100, PERCENT, 4)
    for line, change in s.changes.items():
        b.add(line, change, MONEY, against=SENSITIVITY_AGAINST,
              higher_is_better=True)


def check(text, run: RunFigures) -> list[Flag]:
    """The figure check over one model text: the flags, in order. The text is
    never changed. strict_names is left at its default, False."""
    return check_text(text, run.figures, currency=run.currency,
                      labels=run.labels)


def check_filled(filled, run: RunFigures) -> list[Flag]:
    """The figure check over a slots-mode reply, filled (Step 10b): first one
    flag per slot that names no key ("The model named a figure that does not
    exist: KEY."), then the check over the filled text with each filled
    value blanked. The filled values are right by construction, so the
    numeric check skips them; direction words are still read, and a number
    typed outside a slot is read as in figures mode, as is a filled value
    with a sign, a digit or a letter typed against it (slots.blank_filled)."""
    return unknown_flags(filled) + check_text(
        blank_filled(filled), run.figures, currency=run.currency,
        labels=run.labels)


def flag_records(flags) -> list[dict]:
    """The flags as the audit line and the sign-off record keep them."""
    return [{"kind": f.kind, "text": f.text, "figure": f.figure,
             "reason": f.reason} for f in flags]


def checks_sha256() -> str:
    """SHA-256 of src/checks.py, the check that ran."""
    return file_sha256(CHECKS_FILE)


def figure_check_record(flags) -> dict:
    """The audit line's figure_check and checks_sha256."""
    return {"figure_check": flag_records(flags), "checks_sha256": checks_sha256()}


def box_lines(flags) -> list[str]:
    """The lines of the "Figures and words to check" box: one per flag, giving
    its own reason; or the one line that says nothing was flagged."""
    return [f.reason for f in flags] or [NOTHING_TO_FLAG]
