"""The owner's live check (Step 10d; Step 11): the app's model path on the
sample, with the owner's own key, twice: in "figures" mode, then in "slots"
mode; then one redraft of the slots commentary.

    python scripts/live_check.py --expect-head <step11 head> --out <results.jsonl>

It writes the base forecast's commentary, as python main.py does, through
src/model_call.py, the one function that makes the app's model calls, from
the prompt of Step 10a (the derived figures and the engine's sensitivity),
once in each numbers mode (Step 10b), whatever config.NUMBERS_MODE says.

For each call it writes one JSON line to --out: the numbers mode, the model
asked for and the model served, the stop reason, the effort, the input and
output tokens, the failure code if any, the figure check's flags on the
commentary, the input files' SHA-256, the text (exactly the commentary the
app would show, filled in slots mode, or null for a failure) and the seconds
the call took, to one decimal place (Step 9g). The slots line also gives the
reply as the model wrote it (slotted_text), the slots that named no key
(unknown_slots) and the digits typed outside a slot, those in a date or a
period name left out (digits_outside_slots); each is null for a failure.

Then (Step 11) it asks for one redraft of the slots commentary, "redraft
(slots)", with the note in REDRAFTS, as the page's Redraft with this note
asks (streamlit_app/lib/redraft.py): the reply as the model wrote it is the
draft, and the redraft is filled and checked as the first was. Its line also
holds its note, its attribution flag (or null) and the SHA-256 of the draft
it came from (parent_sha256); a slot in it that names no figure is never
filled, and its line has the code unknown_slot and null text. A slots call
that fails leaves no draft, so no redraft is asked for. It
writes no key, no request id and no model text beyond what the app itself
shows (a flag quotes the words it flags, as the app's box does). It writes
nothing else, anywhere: no report, no CSV and no audit line.

Before anything is sent it checks that the clone is on branch step11, at
the head given, with no change to a tracked file; and that --out is outside
the clone. The key is read from ANTHROPIC_API_KEY only, and no .env file is
read. The client is built
for https://api.anthropic.com with no retries, whatever ANTHROPIC_BASE_URL
says.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

API_URL = "https://api.anthropic.com"
BRANCH = "step11"
APP = "P2"
# The redraft call (Step 11): its name and its note, exactly
REDRAFTS = [
    ("redraft (slots)", "The October and November hires are for the new Madrid "
                        "office, agreed at the September steering meeting."),
]
NOTE_BY = "The owner (live check)"
# The page's code for a redraft whose slot names no figure
UNKNOWN_SLOT = "unknown_slot"


def _git(*args) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()


def head_problems(expected_head: str) -> list[str]:
    """What stops the check before anything is sent: another branch, another
    head, or a change to a tracked file."""
    problems = []
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    if branch != BRANCH:
        problems.append("the clone is on {}, not {}".format(branch, BRANCH))
    head = _git("rev-parse", "HEAD")
    if head != expected_head:
        problems.append("the head is {}, not {}".format(head, expected_head))
    if _git("status", "--porcelain", "--untracked-files=no"):
        problems.append("a tracked file has changed")
    return problems


def out_problem(out: Path):
    """The results file must sit outside the clone."""
    try:
        out.resolve().relative_to(ROOT)
    except ValueError:
        return None
    return "the results file is inside the clone"


def _no_env_file():
    """The app's modules call load_dotenv(); here it reads nothing, so the key
    and every setting come from the environment the launcher set."""
    import dotenv
    dotenv.load_dotenv = lambda *args, **kwargs: False


def build_client():
    """The owner's key from the environment only; api.anthropic.com, no retries."""
    import anthropic
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise SystemExit("ANTHROPIC_API_KEY is not set. Nothing was sent.")
    return anthropic.Anthropic(api_key=key, base_url=API_URL, max_retries=0)


def _line(call, result, flags, input_files, text, seconds, mode="figures",
          filled=None) -> dict:
    """One call's line: text is what the app shows for it (None for a
    failure), seconds the call's elapsed time. A slots line (Step 10b) also
    gives the slotted text, the unknown slots and the digits typed outside a
    slot, from filled (None for a failure)."""
    from src import figures, slots
    extra = {}
    if mode == "slots":
        extra = {
            "slotted_text": None if filled is None else filled.slotted,
            "unknown_slots": None if filled is None else list(filled.unknown),
            "digits_outside_slots": (None if filled is None else
                                     slots.digits_outside_slots(filled.slotted)),
        }
    return {
        "app": APP, "call": call, "mode": mode,
        "model_asked": result.model, "model_served": result.served_by,
        "stop_reason": result.stop_reason, "effort": result.effort,
        "input_tokens": result.input_tokens, "output_tokens": result.output_tokens,
        "code": result.code,
        "flags": None if flags is None else figures.flag_records(flags),
        "input_files": input_files,
        "text": text,
        "seconds": round(seconds, 1),
        **extra,
    }


def _redraft_lines(client, prompt, draft, slotted, run_figures,
                   input_files) -> list[dict]:
    """The redraft of the slots commentary (Step 11), asked with its note
    as the page asks, never retried: the slotted text goes in as the draft,
    and the reply is filled and checked with check_filled, as the first
    was. draft is the commentary as shown, which parent_sha256 names."""
    from datetime import datetime, timezone
    from src import figures, lineage, slots
    from src.review_note import Note, attribution_flag
    from streamlit_app.lib import redraft
    lines = []
    for call, said in REDRAFTS:
        note = Note(NOTE_BY, said, datetime.now(timezone.utc))
        _, _, result, seconds = redraft.ask(client, prompt.system, prompt.user,
                                            slotted, note)
        flags = text = filled = None
        code = result.code
        if result.ok:
            filled = slots.fill(result.text, prompt.slots)
            if filled.unknown:
                code = UNKNOWN_SLOT          # never filled, never shown
            else:
                text = filled.text           # the redraft as shown
                flags = figures.check_filled(filled, run_figures)
        line = _line(call, result, flags, input_files, text, seconds,
                     mode="slots", filled=filled)
        line.update({"code": code, "note": note.text,
                     "attribution": None if text is None else attribution_flag(text, note),
                     "parent_sha256": lineage.text_sha256(draft)})
        lines.append(line)
    return lines


def run(client, out: Path) -> list[dict]:
    """The base commentary, in "figures" then "slots" mode, then the redraft
    of the slots commentary, each line written to out as its call ends.
    Returns the lines."""
    from config import (ACTUALS_FILE, CUSTOMER_FILE, DRIVER_FILE, HEADCOUNT_FILE,
                        OPERATIONAL_FILE)
    from src import figures, slots
    from src.model_call import call_model
    from src.step1_data_loader import (
        detect_boundary, load_actuals, load_customer_targets, load_drivers,
        load_headcount_schedule, load_operational_actuals,
    )
    from src.step2_forecast_engine import (
        build_pnl, calculate_forecast, run_sensitivity,
    )
    from src.step3_ai_engine import make_prompt
    from src.step4_output_writer import run_input_files

    input_files = run_input_files()
    actuals_df = load_actuals(ACTUALS_FILE)
    drivers_df = load_drivers(DRIVER_FILE)
    operational_df = load_operational_actuals(OPERATIONAL_FILE)
    headcount_df = load_headcount_schedule(HEADCOUNT_FILE)
    customer_df = load_customer_targets(CUSTOMER_FILE)
    last_actual, forecast_periods = detect_boundary(actuals_df)
    seasonal_year = int(last_actual.split("-")[0]) - 1
    full_df, driver_detail, flags = calculate_forecast(
        actuals_df, drivers_df, operational_df, headcount_df, customer_df,
        last_actual, forecast_periods, seasonal_year)
    pnl_df = build_pnl(full_df, forecast_periods)
    sensitivity = run_sensitivity(
        actuals_df, drivers_df, operational_df, headcount_df, customer_df,
        last_actual, forecast_periods, seasonal_year)
    run_figures = figures.build(
        full_df, pnl_df, driver_detail, drivers_df, flags,
        last_actual, forecast_periods, headcount_df, customer_df,
        sensitivity=sensitivity)

    lines = []
    for mode in slots.MODES:
        prompt = make_prompt(full_df, pnl_df, driver_detail, drivers_df,
                             last_actual, forecast_periods, flags,
                             sensitivity=sensitivity, mode=mode)
        started = time.monotonic()
        result = call_model(client, system=prompt.system, user=prompt.user)
        seconds = time.monotonic() - started
        figure_flags = text = filled = None
        if result.ok and mode == "slots":
            filled = slots.fill(result.text, prompt.slots)
            text = filled.text              # the commentary as shown
            figure_flags = figures.check_filled(filled, run_figures)
        elif result.ok:
            text = result.text              # the commentary as shown
            figure_flags = figures.check(text, run_figures)
        line = _line("commentary", result, figure_flags, input_files, text,
                     seconds, mode=mode, filled=filled)
        with open(out, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(line) + "\n")
        lines.append(line)
        if mode == "slots" and text is not None:
            for redrafted in _redraft_lines(client, prompt, text, filled.slotted,
                                            run_figures, input_files):
                with open(out, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write(json.dumps(redrafted) + "\n")
                lines.append(redrafted)
    return lines


def main(argv=None) -> int:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--expect-head", required=True)
    args.add_argument("--out", required=True, type=Path)
    opts = args.parse_args(argv)
    _no_env_file()
    problems = head_problems(opts.expect_head)
    if out_problem(opts.out):
        problems.append(out_problem(opts.out))
    if problems:
        print("[STOP] Nothing was sent: {}.".format("; ".join(problems)))
        return 2
    lines = run(build_client(), opts.out)
    for line in lines:
        print("[OK] {} ({}): {}, stop reason {}, {} flag(s)".format(
            line["call"], line["mode"], line["code"] or "a reply",
            line["stop_reason"], len(line["flags"] or [])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
