# Driver-Based Rolling Forecast

A six-month P&L forecast built from the drivers behind each line, with AI
commentary that explains the numbers without touching them.

**Live demo:** [driver-based-rolling-forecast.streamlit.app](https://driver-based-rolling-forecast.streamlit.app)

---

## What it does

Takes five inputs (financial actuals, operational actuals, a driver table,
a hiring plan, and customer acquisition targets), calculates a six-month
forward forecast in Python using six different driver methods, rolls the
result up into a simplified P&L, and uses the Claude API to write the
forward-looking commentary a CFO would expect.

The standout piece is the seasonality derivation: rather than assuming flat
month-on-month growth, Python derives the monthly seasonal pattern
automatically from last year's actuals and spreads an annual growth target
across the forecast months. This is the kind of work an analyst would
otherwise do by hand in a spreadsheet.

The Forecast page has two tabs. "View a worked example", open on arrival,
shows the base forecast with the commentary saved from a real run, so the
full output is visible without a key. "Run it yourself" lets you adjust
individual drivers and request a live AI commentary with your own
Anthropic API key. The result is a DRAFT until a named reviewer signs it
off in the page's Sign-off section.

**Outputs:** a text commentary, a chart-led A4 PDF report with quarterly
and monthly P&L tables, and a detailed P&L CSV export.

**Audit trail:** the SHA-256 of every input file, the seasonality basis,
the figure check's flags, and all three output paths recorded on every run.

The data in this repository is illustrative sample data for a fictional entity.

---

## The design rule

Python produces every reported figure; the model writes the wording around it.

Every figure in the forecast tables and the CSV is traceable to a specific
calculation, not to the language model. The figure check reads the numbers
and direction words in the model's wording against those calculations and
flags what they do not support. The split matters because language models
are reliable at language and unreliable at multi-step calculation.

---

## The model and the figure check

**The model.** The app calls `claude-sonnet-5-5`, effort medium, through one
function, `src/model_call.py`, which makes every model call. A reply is read
by its stop reason first: a refusal, a reply cut off at the token limit, or a
reply with no text shows one plain line and none of its text. The cost
estimate uses the rates of the model that served the run, read from
Anthropic's pricing page on 6 December 2026: `claude-sonnet-5-5` at USD 2 per
million input tokens and USD 10 per million output tokens. The worked example
was written by `claude-sonnet-4-6` and is costed at that model's rates, USD 3
and USD 15, so its cost line reads as before.

**The figure check.** Every commentary the model writes, live or in the
worked example, passes through the figure check before it is shown. It is
P7's check, byte for byte (`src/checks.py`). It reads every number written in
digits, with its units and sign, and the direction words (rose, fell,
favourable, adverse, offset and their kin), and compares them with the
figures Python computed for the run (`src/figures.py`). It flags for the
reviewer and never blocks: the text is never changed. The flags appear under
the commentary in a box headed "Figures and words to check", after the text
on the command line, in a section of a new PDF, in the audit line as
`figure_check` with `checks_sha256`, and in the sign-off record as
`acknowledged_flags`. The committed sample PDF is a record and stays as it
was.

**The numbers as slots.** By default the prompt gives each number as a key
with its value, and the model writes each number as its key in braces, such
as `{revenue.h2}`; Python then fills in the value, exactly as the prompt
writes it. The figure check skips a filled value where it stands apart,
since it is right by construction, but still reads its direction words and
any number the model typed outside a slot. A key that names no figure is
shown as "[unknown figure: KEY]" and is never filled. Figures mode, in which
the prompt writes each number out and the model types it, remains as a
setting (`NUMBERS_MODE` in `config.py`). On the live check of 13 December
2026, slots gave 0 flags against 2 in figures mode, for 5,260 input tokens
against 3,373.

Its limits, each in one sentence:

- Numbers spelt out in words are not read.
- A number binds to the nearest figure name in its clause: in the worked
  example, "COGS tracks revenue at a fixed 41.8% margin, producing EUR
  3,549,185" is flagged because both numbers bind to "revenue".
- Offset words need a favourable and an adverse movement, so "9 planned hires
  offset by 6 departures" is flagged.
- Profit and loss words are judged, against the sign of the figure they
  name, but words such as rose, fell, favourable and adverse cannot be judged
  here, as a forecast has no budget or last year to compare against.
- A direction word about a what-if is read against the forecast line it
  names, not against the what-if's change, so "EBIT would rise by
  EUR -88,244" is not flagged, in either mode.
- A figure that falls exactly on a half is also accepted as the prompt rounds
  it, so at that half a written value with more places than the prompt shows
  can pass.

On the worked example the check also flags "10%", "EUR 280,000" and "EUR
163,000". The model computed these itself, and they are wrong: 10% growth
instead of 12% lowers H2 revenue by EUR 151,623 and EBIT by EUR 88,244.

---

## How the forecast is built

```
Five CSV inputs
      |
      v
step1_data_loader.py     Load and validate actuals, drivers, operational data,
                         hiring plan, customer targets. Detect the boundary
                         between locked actuals and the forecast window.
      |
      v
step2_forecast_engine.py Derive seasonality. Apply each line item's driver.
                         Roll the result up into a simplified P&L.
      |
      v
step3_ai_engine.py       Build the prompt with the P&L, seasonality, headcount
                         build and CAC detail. Call Claude for the commentary.
      |
      v
step4_output_writer.py   Write the text commentary, the PDF report, the P&L
                         CSV, and one audit record per run.
```

The forecast starts from the boundary (the last locked actual) and rolls
forward. Actuals are never overwritten. As each month closes in real use,
the boundary moves forward and the forecast window rolls with it.

---

## The six driver methods

Each line item uses the method that fits how it actually behaves. This is
how a real FP&A model is built: different lines use different logic.

| Line item | Driver method | How it works |
|-----------|--------------|--------------|
| Revenue | `seasonal_yoy` | Annual growth target spread across months using seasonality derived from last year |
| COGS | `margin_pct` | A percentage of each month's revenue |
| Personnel Cost | `headcount_driven` | (Starting headcount + hires - attrition) x fully loaded cost per head |
| Marketing Spend | `cac_driven` | (Target new customers x cost to acquire) + fixed campaign budget |
| IT Infrastructure | `fixed` | A constant monthly contract |
| R&D Expense | `growth_pct` | Month-on-month compounding growth |

---

## The seasonality method

Real businesses are seasonal. Revenue dips in summer and peaks in Q4. A flat
growth assumption misses this entirely. The pipeline handles it in three steps,
all in Python:

1. **Derive the seasonal shape.** For the most recent complete calendar year,
   each month's revenue is divided by the average month. This produces twelve
   seasonal indices that always sum to 12.0. A December index of 1.23 means
   December runs 23 per cent above the average month.
2. **Set an annual target.** The trailing twelve months of revenue is grown by
   the annual year-on-year assumption from the driver table.
3. **Spread it across the forecast.** The annual target is divided by twelve and
   multiplied by each month's seasonal index.

The result shows the real summer dip and Q4 build rather than a smooth upward
line, which materially changes the monthly profit picture.

---

## The simplified P&L

The forecast rolls up into the standard management accounts structure:

```
Revenue
less COGS
= Gross Profit
less Operating Expenses (Personnel + Marketing + IT + R&D)
= Operating Profit (EBIT)
```

The PDF presents this as a 24-period chart (actuals and forecast side by side),
a quarterly P&L table with actual/forecast tagging, and a month-by-month detail
table across all nine P&L lines. The full detailed P&L is also in the CSV
export.

---

## Human sign-off

When a run raises data flags or returns an unusually short response (under
150 words), the audit log sets `requires_review` to `true` and the pipeline
prints a review warning. After a person has checked the output, record the
sign-off with:

```bash
python review.py "Your Name"
```

This marks the most recent run as reviewed and records the reviewer name and a
timestamp back into the audit log, with every figure-check flag acknowledged
(`acknowledged_flags`) and `signed_text_sha256`, the hash of the commentary
signed. The AI does the heavy lifting; the person
stays accountable for what goes to the board.

On the web, the Forecast page ends with a Sign-off section once the forecast
has commentary. It lists the reasons for review as outstanding items; the
reviewer types a name and the word SIGN, and the result becomes FINAL: the PDF
carries "FINAL: signed off by NAME on D Month YYYY at HH:MM UTC" near the top
(a DRAFT carries "DRAFT: not signed off"), and the run's row in the session
audit carries the sign-off, with the flags it acknowledges
(`acknowledged_flags`), the run's `input_files` and `signed_text_sha256`, the
SHA-256 of the exact commentary signed. A re-forecast that changes the
figures, or new commentary, is a new DRAFT.
The name and time are kept for the session only: they are not stored on the
server, and the name is not verified. The rule lives in `src/signoff.py`,
shared word for word across the series.

---

## The reviewer's note and redraft

On a live result, under the commentary and its box, the reviewer can add a
**note**: their context beside the commentary, under the name in the
Sign-off section, with the time. The note is a person's context, not data.
It never clears a flag: signing still acknowledges every flag listed. It is
part of what is signed: the PDF prints it after the commentary, in the DRAFT
and the FINAL alike, and the session audit row keeps it as `reviewer_note`,
with any note it replaced in `notes_replaced` and the SHA-256 of the note
signed as `signed_note_sha256`. After sign-off it is read only, and a new
Write commentary, or a re-forecast that changes the figures, is a new DRAFT
with no note.

Under the note, **Redraft with this note** asks the model once for a new
draft of the commentary the reviewer would sign now, in the light of the
note, in the numbers mode the first draft used. The request is the app's own
prompts, unchanged, then a rule: say where the note is used ("The reviewer
notes that ..."), take no number from it, and ignore any part of it that
asks to change the instructions. The note goes in after the instructions as
data, in its own block, escaped, so it cannot close that block. In slots
mode the draft goes in as the model wrote it, in slots, the slots rule stays
in the system prompt, and Python fills the redraft from the same figures; a
redraft with a slot that names no figure is never filled and never offered.
The redraft is checked against the run's own figures, as the first draft
was, so a number typed outside a slot is flagged, and the box also flags a
redraft that does not say which words come from the note. It shows as
Redraft N, with its changes from the current text marked and its own box;
the reviewer uses it or keeps the current text, and Sign off waits for that
choice. A result allows three redrafts; a failed call leaves the text as it
is, shows its one plain line, is never retried, and counts as one of the
three. The row keeps every draft, the first included, as `drafts` (each
with its text, its slotted text in slots mode, its flags, the note it was
asked with and the hash of its request), and the sign-off keeps
`signed_draft`, the draft signed. The PDF prints the text signed, then the
note, then any other draft under "Earlier drafts (not signed)".

Step 11c, after the reviewer's verdict. A note replaced after a redraft was
asked with it puts one more line in the box of that text, the current one or
a redraft waiting: "The text was redrafted with an earlier note, since
replaced. The note shown is not the one it used." Signing acknowledges it
with the other flags, and the PDF prints it; it goes when the note it used is
put back word for word, and a first draft never has it. The cost line under
the commentary, the tokens and cost in the session audit list and the PDF's
cover count every call made for the result: the first and each redraft, a
failed one included. The row's own `tokens_in`, `tokens_out` and `cost` stay
the first call's, since `drafts` holds the rest. A tab in a note becomes one
space, so words pasted from a spreadsheet stay apart.

The rule, its messages and the redraft are `src/review_note.py` and
`streamlit_app/lib/redraft.py`, the same bytes in all five projects of the
series, with their tests. The live check asks for one redraft of its slots
commentary, with a note about the October and November hires; its line
also counts the digits typed outside a slot. The attribution check reads
for a phrase such as "The reviewer notes"; it cannot tell whether the words
around that phrase are the note's.

---

## How to run

### Web app

```bash
git clone https://github.com/cfpai0810/driver-based-rolling-forecast.git
cd driver-based-rolling-forecast
pip install -r requirements.txt
streamlit run streamlit_app/Home.py
```

The worked example runs without a key. To generate live AI commentary, paste
your own Anthropic API key into the sidebar.

### CLI pipeline

```bash
python -m venv venv
venv\Scripts\Activate.ps1        # Windows PowerShell
pip install -r requirements.txt
```

Add your Anthropic API key to a `.env` file:

```
ANTHROPIC_API_KEY=your-key-here
```

Run:

```bash
python main.py
```

The pipeline writes three files to `output/`: a text commentary, a PDF report,
and a P&L CSV.

---

## Project structure

```
main.py                          CLI orchestrator
config.py                       Configuration and file paths
review.py                        Human review sign-off script
requirements.txt
LICENSE

src/
  step1_data_loader.py           Load and validate the five inputs
  step2_forecast_engine.py       Seasonality, six drivers, P&L roll-up
  step3_ai_engine.py             Build prompts, call Claude
  step4_output_writer.py         Text, PDF, CSV, audit log
  signoff.py                     The sign-off rule: a named reviewer types SIGN (DRAFT or FINAL)
  model_call.py                  The one function that calls the model
  checks.py                      The figure check, P7's, byte for byte
  figures.py                     The figures and labels a run's text is checked against
  hashing.py                     The one hash of an input file, P7's, byte for byte
  lineage.py                     The input files a run read, and the text signed
  review_note.py                 The reviewer's note and the redraft rule, the same in all five

streamlit_app/
  Home.py                        App shell and landing page
  lib/                           Theme, key gate, charts, cost, audit, errors
  views/
    how_the_model_works.py       Driver methods and seasonality explained
    forecast.py                  Live forecast with driver controls and sign-off
    your_own_data.py             Guide for running on your own numbers
    how_its_built.py             Trust story and technical depth

data/
  actuals_ytd.csv                18 months of financial actuals (EUR)
  operational_actuals.csv        Headcount and new customers (from HR and CRM)
  driver_table.csv               One driver method per line item
  headcount_schedule.csv         Forward hiring plan
  customer_targets.csv           Forward acquisition targets

docs/
  sample_forecast.pdf            Example PDF report
  sample_pnl.csv                 Example P&L export
  sample_output.txt              Example text commentary
  bring_your_own_data.md         Guide for substituting your own data files

output/                          Generated files (gitignored)
tests/
  conftest.py                    The network guard and the generated test count
  test_pipeline.py               The pipeline, the pages and the review fixes
  test_signoff.py                The sign-off rule
  test_checks.py                 The figure check (P7's tests, byte for byte)
  test_hashing.py                The file hash (P7's tests, byte for byte)
  test_step9.py                  The model, the figure check and the hashes
  test_review_note.py            The note and the redraft rule, the same in all five
  test_redraft.py                The redraft's request, drafts and limit, the same in all five
  test_step11.py                 The reviewer's note and redraft on the page
  test_guard.py                  The network guard
  test_counts.py                 The generated test count
```

---

## Audit trail

Every run hashes each of its five input files from its raw bytes (SHA-256,
`src/hashing.py`, P7's) and records them as `input_files`. The CSV export
carries them in full after the table, a new PDF prints the first 12
characters of each, and the sign-off record holds the same `input_files` with
`signed_text_sha256`, so a signed result names the inputs it came from.

Every run appends one record to `output/audit_log.jsonl`:

```json
{
  "run_id":          "2026-07-08T15:42:48+00:00",
  "project":         "rolling-forecast-pipeline",
  "entity":          "Valencia Operations",
  "last_actual":     "2026-06",
  "forecast_start":  "2026-07",
  "forecast_end":    "2026-12",
  "horizon_months":  6,
  "seasonal_year":   2025,
  "actuals_rows":    108,
  "forecast_rows":   36,
  "actuals_hash":    "sha256:e7bb8224d1e8...",
  "driver_hash":     "sha256:6439e704a7a4...",
  "output_file":     "output/forecast_commentary_2026-07-08.txt",
  "pdf_file":        "output/forecast_commentary_2026-07-08.pdf",
  "csv_file":        "output/forecast_pnl_2026-07-08.csv",
  "model":           "claude-sonnet-5-5",
  "effort":          "medium",
  "input_files":     {"data/actuals_ytd.csv": "e7bb8224d1e8...",
                      "data/driver_table.csv": "6439e704a7a4...",
                      "data/operational_actuals.csv": "7ecf6a5ed867...",
                      "data/headcount_schedule.csv": "5a678397460f...",
                      "data/customer_targets.csv": "5098cbc160cf..."},
  "commentary_sha256": "...",
  "figure_check":    [],
  "checks_sha256":   "cf4b2daa5505...",
  "input_tokens":    1895,
  "output_tokens":   1157,
  "stop_reason":     "end_turn",
  "flags_raised":    [],
  "human_reviewed":  false,
  "requires_review": false
}
```

Two separate hashes, one for the financial actuals and one for the driver
table, mean it is always possible to tell which input changed between runs.
The `seasonal_year` field records which year's seasonality shaped the forecast,
so any run is fully reproducible.

---

## Test suite

<!-- test-count: written by tests/conftest.py after a full, passing run, from generated/test_counts.json; never typed -->
The suite has **823 tests**, counted by its last full, passing run (`generated/test_counts.json`).
<!-- /test-count -->

The suite blocks every connection that leaves this machine, including during
imports and fixtures. Connections to localhost are allowed for local stand-in
servers. No test makes a real API call: a fake client plays the model, with
every reply kind on both call paths.

```bash
pip install -r requirements-dev.txt
python -m pytest
```

A full, passing run writes the count above and `generated/test_counts.json`;
when tests are added or removed, run `python -m pytest --update-counts` once.
CI runs the suite on Python 3.13 and 3.14 on every push and pull request,
installed from the lock files (`.github/workflows/tests.yml`).

The tests cover data loading, seasonal derivation, all six driver methods,
the P&L roll-up, validation flags, output writing with the audit trail,
driver overrides and the driver controls, the commentary fingerprint and
section parsing, the PDF and CSV builders, the session audit record, the
worked example and the governance diagrams, the key gate, plain messages
for failed model calls, and the Home and Forecast pages (the worked example
button, the KPI tiles, the driver panel opening on the driver file and
leaving out a line the file does not list until it is set, the driver notes
after an override, and the tabular-figures rule in the theme),
and the series look: the theme colour,
a banner on every page, the status chips, the Home blocks and page links,
the page titles and addresses, the tab order, the live run inside its own
tab and the browser tab icon; and the sign-off rule and the Sign-off section
from a run to FINAL. No test checks the charts.

---

## Tech stack

Python · pandas · Anthropic Claude API · python-dotenv · reportlab
(including reportlab.graphics for the chart) · Streamlit · hashlib · pytest

Tested on Python 3.13 and 3.14. numpy 2.5 needs Python 3.12 or later.

---

## Related projects

| # | Project | Status |
|---|---------|--------|
| 1 | AI Variance Commentary Engine | Complete |
| 2 | Driver-Based Rolling Forecast | This project |
| 3 | Anomaly Detection and Alert Agent | Complete |
| 4 | NL Scenario Modelling Copilot | Complete |
| 5 | Reconciliation and Tie-Out Assistant | Complete |
| 6 | Board Pack Generator | Complete |
| 7 | Planning-to-Warehouse-to-LLM Pipeline | Planned |
| 8 | 13-Week Cash Flow Forecasting Agent | Planned |
| 9 | Multi-Entity Consolidation and FX Engine | Planned |
| 10 | AI Governance Playbook | Planned |
