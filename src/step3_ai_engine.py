# =============================================================================
# step3_ai_engine.py: Layer 4: AI Prompt Construction and API Call
# =============================================================================
# Responsibilities:
#   - make_prompt():   construct system + user prompts for Claude, in the
#                      numbers mode asked for (Step 10b); build_prompt()
#                      gives the same as (system, user)
#   - call_claude():   send prompts through src/model_call.py, return its result
#
# This layer knows about: prompting, Anthropic API, token management
# This layer does NOT know about: file loading, forecast calculation, output files
# =============================================================================

import re
from dataclasses import dataclass
from decimal import Decimal

import anthropic

from config import (
    ANTHROPIC_API_KEY,
    CURRENCY_CODE,
    MODEL,
    EFFORT,
    DEFAULT_ENTITY,
    FORECAST_HORIZON,
)
from src.model_call import call_model
from src.slots import (
    FILLED_LINE, MODES, SLOTS_RULE, Line, Num, fill, key_period, numbers_mode,
    render,
)
from src.step2_forecast_engine import derive_figures
from src.step4_output_writer import LOW_WORD_FLOOR, is_short, word_count
from streamlit_app.lib.cost import estimate_cost
from streamlit_app.lib.errors import model_failure_message

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)


# The rule every system prompt gains (Step 10a), word for word, once
NO_NEW_ARITHMETIC = (
    "Use only the figures given. Do not work out any new figure: no totals, "
    "shares, averages, differences, growth rates or what-ifs of your own. If a "
    "figure you want is not given, make the point without a number.")
# And this app's own sentence: its what-ifs are the sensitivity block's
WHAT_IF_RULE = "For a what-if, use only the sensitivity block."

# Each P&L line's code in a slot's key (Step 10b)
LINE_CODES = {
    "Revenue": "revenue",
    "COGS": "cogs",
    "Gross Profit": "gross_profit",
    "Personnel Cost": "personnel",
    "Marketing Spend": "marketing",
    "IT Infrastructure": "it",
    "R&D Expense": "rnd",
    "Total OpEx": "opex",
    "Operating Profit (EBIT)": "ebit",
}
# A driver's own figure in a key: revenue's growth is "growth", any other
# line's rate or amount "<line>.growth", "<line>.margin" or "<line>.amount"
_DRIVER_KIND = {"seasonal_yoy": "growth", "growth_pct": "growth",
                "fixed_growth": "growth", "margin_pct": "margin",
                "fixed": "amount"}
_RATE_METHODS = ("seasonal_yoy", "growth_pct", "fixed_growth", "margin_pct")


@dataclass(frozen=True)
class Prompt:
    """The prompts for one run: the system and user prompts, the numbers
    mode they were built in, and {key: value} for every number the prompt
    gives (the closed list of slots; in "figures" mode it is kept too, and
    nothing reads it)."""
    system: str
    user: str
    mode: str
    slots: dict


def line_code(line):
    """A P&L line's code in a key: "revenue", "gross_profit"."""
    return LINE_CODES.get(line) or re.sub(r"[^a-z0-9]+", "_",
                                          line.lower()).strip("_")


def driver_key(line, method):
    """The key of a line's own driver figure, or None for a schedule."""
    kind = _DRIVER_KIND.get(method)
    if kind is None:
        return None
    if line == "Revenue" and kind == "growth":
        return "growth"
    return "{}.{}".format(line_code(line), kind)


def rate_text(rate):
    """A rate as the prompt writes it: a percentage with the places it
    needs, and no more ("12%", "41.8%", "12.5%")."""
    number = Decimal(str(round(float(rate) * 100, 4))).normalize()
    return "{}%".format(format(number, "f"))


def _money(value):
    return "{:,.0f}".format(value)


def _pct(value):
    return "{:.1f}%".format(value)


# A number in a driver note, as written: a percentage, an amount (with or
# without the currency code) or a count
_NOTE_NUMBER = re.compile(
    r"(?<![\w.,])(?P<cur>" + CURRENCY_CODE + r"\s)?"
    r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?P<pct>%)?(?![\w])")


def _note_parts(line, method, value, note, seen):
    """A driver note as prompt parts: its words, and each number in it a Num.
    A year or a day beside a month stays as words. A number that is the
    line's own driver figure, as the note writes it, has the driver's key;
    any other has a note key of its own."""
    parts, at = [], 0
    for m in _NOTE_NUMBER.finditer(note):
        raw = m.group("num")
        token = m.group(0)
        if not m.group("cur") and not m.group("pct") and (
                _is_year(raw) or _beside_month(note, m)):
            continue
        parts.append(note[at:m.start()])
        number = Decimal(raw.replace(",", ""))
        places = -number.as_tuple().exponent if "." in raw else 0
        key, slot = None, None
        own = driver_key(line, method)
        try:
            driver = Decimal(str(float(value)))
        except (TypeError, ValueError):
            driver = None
        if own and driver is not None and m.group("pct") and (
                method in _RATE_METHODS
                and round(driver * 100, places) == number):
            key, slot = own, rate_text(value)
        elif own and driver is not None and not m.group("pct") and (
                method == "fixed" and round(driver, places) == number):
            key, slot = own, "{} {}".format(CURRENCY_CODE, _money(float(value)))
        if key is None:
            seen[line] = seen.get(line, 0) + 1
            key = "{}.note_{}".format(line_code(line), seen[line])
        parts.append(Num(key, token, money=bool(m.group("cur")), slot=slot))
        at = m.end()
    parts.append(note[at:])
    return parts


def _is_year(raw):
    return len(raw) == 4 and raw.isdigit() and 1900 <= int(raw) <= 2099


_MONTH_WORD = re.compile(
    r"(?:January|February|March|April|May|June|July|August|September|October|"
    r"November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)")


def _beside_month(note, m):
    """A day (1 to 31) with a month name just before or after it."""
    raw = m.group("num")
    if not (raw.isdigit() and 1 <= int(raw) <= 31):
        return False
    after = re.match(r"\s+" + _MONTH_WORD.pattern + r"(?![A-Za-z])",
                     note[m.end():])
    before = re.search(r"(?<![A-Za-z])" + _MONTH_WORD.pattern + r"\.?\s+$",
                       note[:m.start()])
    return bool(after or before)


def _system_prompt(mode):
    rules = "- {}\n- {}\n".format(NO_NEW_ARITHMETIC, WHAT_IF_RULE)
    if mode == "slots":
        rules += "- {}\n".format(SLOTS_RULE)
    return (
        "You are a senior FP&A analyst writing a rolling forecast commentary "
        "for the CFO of Valencia Operations.\n\n"
        "<role_context>\n"
        "You are reviewing a 6-month driver-based rolling forecast for H2 2026. "
        "Actuals through June 2026 are locked. The forecast for July to "
        "December 2026 has been calculated by the model. Every number comes "
        "from the model, not from you.\n"
        "</role_context>\n\n"
        "<the_model>\n"
        "- Revenue: an annual year-on-year growth target spread across months "
        "using seasonality derived from last year's monthly pattern, so it "
        "captures the summer dip and Q4 peak rather than flat growth.\n"
        "- COGS: a percentage of each month's revenue.\n"
        "- Personnel Cost: starting headcount plus planned hires minus attrition, "
        "times the fully-loaded cost per head.\n"
        "- Marketing Spend: target new customers times cost to acquire each, "
        "plus a fixed campaign budget.\n"
        "- IT Infrastructure: fixed monthly contract. R&D: month-on-month growth.\n"
        "</the_model>\n\n"
        "<constraints>\n"
        "- NEVER invent numbers. Only use figures from the data provided.\n"
        + rules +
        "- Write like a trusted advisor speaking to a CFO. Direct, no filler.\n"
        "- Be concise. Every sentence must carry new information. No preamble, "
        "no sign-offs, no restatements of the actuals.\n"
        "- For each driver, compare the assumption against the actual trend where "
        "the data allows. The revenue_seasonality block shows the trailing 12 "
        "month revenue and the annual target, so state whether the growth "
        "assumption is above or below the recent actual run rate. This "
        "comparison is where the useful insight sits.\n"
        "- Use only standard ASCII characters. Do NOT use arrows, em dashes, or "
        "en dashes. Use commas, full stops, or plain words like 'to' and 'becomes'.\n"
        "- All amounts in EUR.\n"
        "</constraints>\n\n"
        "<output_format>\n"
        "Produce output in exactly this structure:\n\n"
        "FORECAST OVERVIEW\n"
        "[3 to 4 sentences. Lead with the P&L, using the exact figures from the "
        "simplified_pnl block. Do not round or approximate them. State H2 "
        "revenue, gross profit and margin, operating profit and margin. Name the "
        "weakest month for operating profit and why. State the overall direction.]\n\n"
        "DRIVER COMMENTARY\n"
        "[One paragraph each for the three driver-based lines, 3 sentences "
        "maximum per paragraph, with a bold label:\n"
        "**Revenue:** the growth assumption versus the actual run rate, the "
        "seasonal shape, the risk.\n"
        "**Personnel Cost:** the headcount build, what it implies, the risk.\n"
        "**Marketing Spend:** the customer target and CAC logic, the risk.\n"
        "Then one final line beginning **Other costs:** covering COGS, IT, and "
        "R&D together in two sentences maximum.]\n\n"
        "KEY RISKS AND RECOMMENDATIONS\n"
        "[2 to 3 bullets. Bold the single most important phrase in each. The "
        "assumption to challenge most, the scenario from the sensitivity block "
        "that would most change the outlook, the metric to watch.]\n\n"
        "DATA FLAGS\n"
        "[List each flag. If none, write: No flags raised.]\n"
        "</output_format>"
    )


def _pnl_lines(pnl_df, forecast_periods):
    lines = []
    for _, row in pnl_df.iterrows():
        code = line_code(row["line"])
        parts = ["  {:24s} ".format(row["line"])]
        for i, p in enumerate(forecast_periods):
            if i:
                parts.append("  ")
            parts.append(Num("{}.{}".format(code, key_period(p)),
                             "{:>12,.0f}".format(row[p]), money=True))
        parts += ["  |  Total ", Num("{}.h2".format(code),
                                     "{:>14,.0f}".format(row["total"]),
                                     money=True)]
        lines.append(Line(parts, table=True))
    return lines


def _seasonality_lines(driver_detail):
    d = driver_detail.get("Revenue")
    if not (isinstance(d, dict) and "indices" in d):
        return ["  Not applicable."]
    lines = [
        Line(["  Trailing 12 months revenue: ",
              Num("revenue.trailing_12m",
                  "{} {}".format(CURRENCY_CODE, _money(d["trailing_12m"])),
                  money=True)], table=True),
        Line(["  Annual growth assumption:   ",
              Num("growth", rate_text(d["yoy_growth"]))], table=True),
        Line(["  Annual target next 12M:     ",
              Num("revenue.annual_target",
                  "{} {}".format(CURRENCY_CODE, _money(d["annual_target"])),
                  money=True)], table=True),
        "  Seasonal indices (from last full calendar year):",
    ]
    for m in sorted(d["indices"].keys()):
        lines.append(Line(["    Month {}: ".format(m),
                           Num("season.{}".format(m),
                               "{:.3f}".format(d["indices"][m]))], table=True))
    return lines


def _headcount_lines(driver_detail):
    lines = ["  Not applicable."]
    for li, detail in driver_detail.items():
        if not (isinstance(detail, dict) and "start_headcount" in detail):
            continue
        start = Num("headcount.start", str(detail["start_headcount"]))
        lines = [Line(["  Starting headcount: ", start], table=True)]
        steps = list(detail["schedule"].items())
        flat = len({s["cph_month"] for _, s in steps}) == 1
        if flat:
            month = steps[0][1]["cph_month"]
            lines.append(Line([
                "  Cost per head: ",
                Num("cost_per_head.year", "{} {}".format(
                    CURRENCY_CODE, _money(month * 12)), money=True),
                " a year (",
                Num("cost_per_head.month", "{} {}".format(
                    CURRENCY_CODE, _money(month)), money=True),
                " a month)"], table=True))
        before = start
        for period, s in steps:
            code = "headcount.{}".format(key_period(period))
            first = before if str(s["start"]) == before.shown else Num(
                code + ".start", str(s["start"]))
            end = Num(code + ".end", str(s["end"]))
            parts = ["    {}: ".format(period), first, " start, +",
                     Num(code + ".hires", str(s["hires"])), " hires, -",
                     Num(code + ".attrition", str(s["attrition"])),
                     " attrition, ", end, " end"]
            if not flat:
                parts += [", cost per head ",
                          Num("cost_per_head.{}".format(key_period(period)),
                              "{} {}".format(CURRENCY_CODE,
                                             _money(s["cph_month"])),
                              money=True),
                          " a month"]
            lines.append(Line(parts, table=True))
            before = end
    return lines


def _cac_lines(driver_detail):
    lines = ["  Not applicable."]
    for li, detail in driver_detail.items():
        if not (isinstance(detail, dict) and any(
                isinstance(v, dict) and "new_customers" in v
                for v in detail.values())):
            continue
        months = list(detail.items())
        flat_cac = len({s["cac"] for _, s in months}) == 1
        flat_fixed = len({s["fixed"] for _, s in months}) == 1
        lines = []
        for period, s in months:
            p = key_period(period)
            lines.append(Line([
                "    {}: ".format(period),
                Num("customers.{}".format(p), str(s["new_customers"])),
                " new customers x ",
                Num("cac" if flat_cac else "cac.{}".format(p),
                    "{} {}".format(CURRENCY_CODE, _money(s["cac"])), money=True),
                " CAC + ",
                Num("campaign_fixed" if flat_fixed
                    else "campaign_fixed.{}".format(p),
                    "{} {}".format(CURRENCY_CODE, _money(s["fixed"])),
                    money=True),
                " fixed"], table=True))
    return lines


def _driver_lines(drivers_df):
    lines, seen = [], {}
    for _, row in drivers_df.iterrows():
        note = row.get("note", "") if "note" in row.index else ""
        head = "  {:20s} | {:16s} | ".format(row["line_item"], row["driver_type"])
        note = "{}".format(note)
        parts = [head] + _note_parts(row["line_item"], row["driver_type"],
                                     row["driver_value"], note, seen)
        if any(isinstance(p, Num) for p in parts):
            lines.append(Line(parts))
        else:
            lines.append("".join(parts))
    return lines


def _derived_lines(full_df, pnl_df, forecast_periods):
    d = derive_figures(full_df, pnl_df, forecast_periods)
    qnames = [name for name, _ in d.quarters]
    spans = ", ".join(
        "{} = {}".format(name, periods[0] if len(periods) == 1
                         else "{} to {}".format(periods[0], periods[-1]))
        for name, periods in d.quarters)
    lines = ["  Quarter totals ({}):".format(spans)]
    for _, row in pnl_df.iterrows():
        line, code = row["line"], line_code(row["line"])
        parts = ["    {:24s}".format(line)]
        for i, q in enumerate(qnames):
            parts += [" " if i == 0 else "   ", "{} ".format(q),
                      Num("{}.{}".format(code, q.lower()),
                          "{:>9,.0f}".format(d.quarter_totals[line][q]),
                          money=True)]
        lines.append(Line(parts, table=True))

    if d.quarter_shares:
        parts = ["  Share of the H2 total: "]
        for i, (line, shares) in enumerate(d.quarter_shares.items()):
            parts.append("; " if i else "")
            for j, q in enumerate(qnames):
                parts += [("{} ".format(line) if j == 0 else ", "),
                          "{} ".format(q),
                          Num("share_{}.{}".format(q.lower(), line_code(line)),
                              _pct(shares[q]))]
        lines.append(Line(parts, table=True, label="  Share of the H2 total:"))

    if d.opex_shares:
        parts = ["  Share of H2 Total OpEx: "]
        for i, (line, share) in enumerate(d.opex_shares.items()):
            parts += [(", " if i else ""), "{} ".format(line),
                      Num("share_opex.{}".format(line_code(line)), _pct(share))]
        lines.append(Line(parts, table=True, label="  Share of H2 Total OpEx:"))

    if d.gross_margins:
        head = "  Margins by month, {} to {}: ".format(forecast_periods[0],
                                                       forecast_periods[-1])
        gross = [Num("gross_margin.{}".format(key_period(p)), _pct(v))
                 for p, v in d.gross_margins.items()]
        parts = [head, "gross "]
        if len({g.shown for g in gross}) == 1:
            parts += [gross[0]] + [Num(g.key, g.shown, silent=True)
                                   for g in gross[1:]] + [" each month"]
        else:
            for i, g in enumerate(gross):
                parts += [", " if i else "", g]
        parts.append("; EBIT ")
        for i, (p, v) in enumerate(d.ebit_margins.items()):
            parts += [", " if i else "",
                      Num("ebit_margin.{}".format(key_period(p)), _pct(v))]
        lines.append(Line(parts, table=True, label=head.rstrip()))
        lines.append(Line([
            "  Margins for H2: gross ",
            Num("gross_margin.h2", _pct(d.half_margins["gross"])),
            ", EBIT ", Num("ebit_margin.h2", _pct(d.half_margins["ebit"]))],
            table=True, label="  Margins for H2:"))

    parts = ["  Monthly average revenue: "]
    if d.trailing_average is not None:
        parts += ["trailing 12 months ",
                  Num("avg_revenue.trailing_12m", _money(d.trailing_average),
                      money=True), "; "]
    parts += ["H2 forecast ", Num("avg_revenue.h2",
                                  _money(d.forecast_average), money=True)]
    lines.append(Line(parts, table=True, label="  Monthly average revenue:"))
    return lines


# The sensitivity block's words for each line's driver
_SENSITIVITY_LABEL = {
    ("Revenue", "seasonal_yoy"): ("Revenue growth", ""),
    ("Revenue", "growth_pct"): ("Revenue month-on-month growth", ""),
    ("Revenue", "fixed_growth"): ("Revenue month-on-month growth", ""),
    ("COGS", "margin_pct"): ("COGS", " of revenue"),
}
_CHANGE_WORDS = (("Revenue", "H2 revenue", "revenue"),
                 ("Gross Profit", "gross profit", "gross_profit"),
                 ("Operating Profit (EBIT)", "EBIT", "ebit"))


def sensitivity_id(line):
    """A sensitivity line's part of a key: "growth_10", "cogs_40_8"."""
    kind = "growth" if line.driver == "Revenue" else line_code(line.driver)
    number = rate_text(line.rate)[:-1].replace(".", "_").replace("-", "minus_")
    return "{}_{}".format(kind, number)


def _sensitivity_lines(sensitivity):
    if not sensitivity:
        return ["  Not applicable."]
    lines = ["  Each line moves one driver and holds the rest, worked by the "
             "forecast engine."]
    for s in sensitivity:
        words, suffix = _SENSITIVITY_LABEL[(s.driver, s.method)]
        key = "sens.{}".format(sensitivity_id(s))
        parts = ["  {} ".format(words), Num(key + ".rate", rate_text(s.rate)),
                 " instead of ", Num(driver_key(s.driver, s.method),
                                     rate_text(s.base)),
                 "{}: ".format(suffix)]
        first = True
        for line, name, code in _CHANGE_WORDS:
            if line not in s.changes:
                continue
            parts += ["" if first else ", ", "{} ".format(name),
                      Num("{}.{}".format(key, code),
                          "{:+,.0f}".format(s.changes[line]), money=True)]
            first = False
        lines.append(Line(parts))
    return lines


def make_prompt(full_df, pnl_df, driver_detail, drivers_df, last_actual,
                forecast_periods, flags, sensitivity=None, mode=None):
    """
    Build the system and user prompts for the rolling forecast commentary.

    The user prompt ships the rolled-up P&L plus the full driver detail
    (seasonality indices, headcount build, CAC breakdown), then the figures
    Python derives from them and the engine's sensitivity (Step 10a), so the
    model narrates without working out any figure of its own.

    sensitivity is run_sensitivity()'s lines for the forecast; None gives the
    block as not applicable. mode is "figures" or "slots" (Step 10b); None
    reads config.NUMBERS_MODE. Returns a Prompt.
    """
    mode = mode or numbers_mode()
    if mode not in MODES:
        raise ValueError("The numbers mode must be 'figures' or 'slots', "
                         "not {!r}.".format(mode))

    flags_block = (
        "\n".join("  - {}".format(f) for f in flags)
        if flags else "  No flags raised."
    )

    blocks = [
        "FORECAST CONTEXT",
        "Entity:          {}".format(DEFAULT_ENTITY),
        "Last actual:     {}".format(last_actual),
        "Forecast period: {} to {}".format(forecast_periods[0],
                                          forecast_periods[-1]),
        "",
        "<simplified_pnl>", *_pnl_lines(pnl_df, forecast_periods),
        "</simplified_pnl>", "",
        "<revenue_seasonality>", *_seasonality_lines(driver_detail),
        "</revenue_seasonality>", "",
        "<headcount_build>", *_headcount_lines(driver_detail),
        "</headcount_build>", "",
        "<customer_acquisition>", *_cac_lines(driver_detail),
        "</customer_acquisition>", "",
        "<driver_assumptions>", *_driver_lines(drivers_df),
        "</driver_assumptions>", "",
        "<derived_figures>", *_derived_lines(full_df, pnl_df, forecast_periods),
        "</derived_figures>", "",
        "<sensitivity>", *_sensitivity_lines(sensitivity),
        "</sensitivity>", "",
        "<data_flags>", flags_block, "</data_flags>", "",
        "Using the simplified P&L and the driver detail above, produce the "
        "rolling forecast commentary in the exact output format specified.",
    ]
    user_prompt, slots = render(blocks, mode)

    print("\n[OK] Prompts built")
    print("     P&L lines:     {}".format(len(pnl_df)))
    print("     Driver detail: {} items".format(len(driver_detail)))
    print("     Flags:         {}".format(len(flags)))
    if mode == "slots":
        print("     Numbers:       slots ({} keys)".format(len(slots)))

    return Prompt(_system_prompt(mode), user_prompt, mode, slots)


def build_prompt(full_df, pnl_df, driver_detail, drivers_df,
                 last_actual, forecast_periods, flags, sensitivity=None,
                 mode=None):
    """make_prompt's system and user prompts, as (system, user)."""
    prompt = make_prompt(full_df, pnl_df, driver_detail, drivers_df,
                         last_actual, forecast_periods, flags,
                         sensitivity=sensitivity, mode=mode)
    return prompt.system, prompt.user


class ModelCallFailed(RuntimeError):
    """A model call that came to a failure code. Its text is the code's one
    plain line (streamlit_app/lib/errors.py); no model text goes with it."""

    def __init__(self, code):
        self.code = code
        super().__init__(model_failure_message(code))


def call_claude(system_prompt, user_prompt, slots=None):
    """
    Send the prompts through src/model_call.py and return its CallResult:
    the commentary, the token counts, the stop reason and the model that
    served it. A failure code raises ModelCallFailed, and nothing the model
    wrote is printed.

    slots is a slots-mode prompt's {key: value} (Step 10b): the commentary
    printed is then the filled text, with the fixed line under it. The
    CallResult keeps the model's own, slotted, text.
    """
    print("\n[..] Calling Claude API ({}, effort {})...".format(MODEL, EFFORT))

    result = call_model(client, system=system_prompt, user=user_prompt)
    if not result.ok:
        raise ModelCallFailed(result.code)

    input_tokens  = result.input_tokens
    output_tokens = result.output_tokens
    shown = result.text if slots is None else fill(result.text, slots).text

    # The short-output rule reads the words shown, not the output tokens,
    # which on the model in config.py include the thinking (Step 9g)
    if is_short(shown):
        print("[WARN] Unusually short commentary ({} words, under {}). "
              "Review output.".format(word_count(shown), LOW_WORD_FLOOR))

    approx_cost = estimate_cost(input_tokens, output_tokens,
                                model=result.costed_model)["usd"]

    print("[OK] Claude responded")
    print("     Model:         {}".format(result.costed_model))
    print("     Stop reason:   {}".format(result.stop_reason))
    print("     Input tokens:  {:,}".format(input_tokens))
    print("     Output tokens: {:,}".format(output_tokens))
    print("     Approx cost:   USD {:.4f}".format(approx_cost))
    print("\n{}".format("=" * 60))
    print("ROLLING FORECAST COMMENTARY — {}".format(DEFAULT_ENTITY))
    print("{}".format("=" * 60))
    print(shown)
    if slots is not None:
        print(FILLED_LINE)
    print("{}".format("=" * 60))

    return result
