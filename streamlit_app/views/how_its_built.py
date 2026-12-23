# =============================================================================
# views/how_its_built.py: trust story then technical depth
# =============================================================================
# Two audiences on one page. Part 1 is for a finance leader: why a forecast
# tool with AI commentary can be trusted (the governance model, the
# deterministic core, the audit trail). Part 2 is for an engineer or technical
# evaluator: the pipeline, the module boundaries, the AI boundary as a design
# choice, and the test coverage.
# =============================================================================

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from streamlit_app.lib.theme import inject_css, header_html
from streamlit_app.lib.governance_flow import governance_flow_html
from streamlit_app.lib.governance_lifecycle import governance_lifecycle_html
from streamlit_app.lib.pipeline_flow import pipeline_flow_html
from config import EFFORT, MODEL, MODEL_RATES_USD_PER_MTOK

st.markdown(inject_css(), unsafe_allow_html=True)

st.markdown(header_html(
    "How it's built",
    "The governance, the pipeline and the tests behind the forecast."),
    unsafe_allow_html=True)

# Who owns each step of a run: the diagram that opened the Home page
st.markdown(governance_flow_html(), unsafe_allow_html=True)

st.write(
    "This tool was built on one principle: an AI system that touches financial "
    "numbers has to earn trust before it earns time. The sections below explain "
    "how that principle shapes the design, first for a finance reader and then "
    "in technical detail.")

# -- Part 1: the trust story (finance reader) ---------------------------------
st.markdown("---")
st.markdown("#### Why you can trust the numbers")

st.write(
    "Python produces every reported figure; the model writes the wording "
    "around it. A large language model is good at describing a result in "
    "plain words, but it is not a calculator and it is not asked to be one. "
    "Every figure in the KPI tiles, the chart and the P&L table is computed "
    "by deterministic Python code, the same way a spreadsheet would, and the "
    "same inputs always produce the same output. The figure check reads the "
    "numbers and direction words in the model's wording against those figures "
    "and flags what they do not support, under a box headed Figures and words "
    "to check.")

st.markdown("**The work happens in separated layers, and you open and close "
            "every one.**")
st.write(
    "You set each driver's method and value; Python computes the entire P&L "
    "from those drivers with the model absent from the calculation; the model "
    "then narrates the result it was handed; deterministic rules flag anything "
    "that needs scrutiny; and you review and sign off the output. If you "
    "change a driver after commentary was written, the tool clears the stale "
    "commentary and requires a fresh run.")

st.markdown("**Every commentary run leaves a record.**")
st.write(
    "Each commentary run is recorded in the session audit trail with a "
    "fingerprint of the exact P&L, the effective drivers, the SHA-256 of each "
    "of the five input files, the figure check's flags, token counts, cost, "
    "and whether review was recommended; once a reviewer signs it off, the "
    "run's record also carries the name, the time, what was outstanding at "
    "sign-off, every flag acknowledged, the input files and the SHA-256 of the "
    "exact commentary signed. A re-forecast without "
    "commentary is not recorded. The point is that a "
    "forecast is reproducible and reviewable after the fact, which is what a "
    "finance function needs before it will rely on any tool.")

st.markdown("**The reviewer's note and redraft.**")
st.write(
    "Before signing, the reviewer can add a note: their context beside the "
    "commentary, with their name and the time. The note is a person's context, "
    "not data. It never clears a flag, it is printed in the PDF and kept with "
    "the sign-off, and it is read only once the result is signed. The reviewer "
    "can then ask the model for a redraft in the light of the note, up to three "
    "times a result, in the numbers mode the first draft used. The note reaches "
    "the model as data, in its own block after the instructions, and the model "
    "is told to say where it uses the note, to take no number from it and to "
    "ignore any part of it that asks to change the rules. In slots mode Python "
    "fills the redraft from the same figures, and a slot that names no figure "
    "is never filled. The redraft is checked against the same figures as the "
    "first draft, and the box also flags a redraft that does not say which "
    "words come from the note. The reviewer sees the redraft with its changes "
    "marked and uses it or keeps the current text before signing; every draft "
    "stays on record, and the PDF lists the drafts not signed. If the note is "
    "replaced after a redraft was asked with it, that text carries one more "
    "flag, saying it was redrafted with an earlier note, until the note is put "
    "back word for word. The cost line counts every call made for the result, "
    "each redraft's included, a failed one too.")

st.info(
    "In one line: you set the drivers, Python calculates every figure, the "
    "model writes the commentary, and you sign off the result. The intelligence "
    "is at the edges, and the numbers in the middle are deterministic and "
    "checkable.")

st.markdown("#### The governance lifecycle")
st.markdown(governance_lifecycle_html(), unsafe_allow_html=True)
st.write(
    "In a production deployment, review is the start of the record, not "
    "the end. Once a reviewer approves the commentary, the approved version "
    "becomes the immutable record: it is what everyone reads afterwards, "
    "and it cannot be edited. A later change is issued as a new, "
    "separately approved version, and the original still stands unchanged. "
    "This live demo stops at a typed sign-off kept for the session; it still "
    "does not store or lock anything, so no data is retained. The lifecycle "
    "diagram above shows the full model this design is built towards.")

# -- Part 2: the technical detail (engineer / evaluator) ----------------------
st.markdown("---")
st.markdown("#### The technical detail")

st.write(
    "The system is a small, layered pipeline. Each stage has one responsibility, "
    "and the boundary between the AI stage and the deterministic stages is "
    "deliberate and strict.")

st.markdown("**The pipeline.**")
st.markdown(pipeline_flow_html(), unsafe_allow_html=True)
st.write(
    "Each stage has one job. The data layer loads five CSV files and finds the "
    "boundary between actuals and the forecast horizon. The forecast engine "
    "applies six driver types period by period and rolls them into a profit "
    "and loss. The validator checks bounds and flags anomalies. The commentary "
    "stage calls the model to narrate the already-final figures. The output "
    "stage writes the PDF, CSV, and audit record.")

st.markdown("**The AI boundary is the important design choice.**")
st.write(
    "The language model appears in exactly one stage: the commentary, which is "
    "given already-computed figures and asked only to describe them. Everything "
    "numeric, the forecast, the validation, the P&L roll-up, is deterministic "
    "Python. This is what makes the output reproducible and testable. The "
    "model is not asked to calculate: Python produces every figure in the "
    "table.")

st.markdown("**The model and the figure check.**")
_RATE_IN, _RATE_OUT = MODEL_RATES_USD_PER_MTOK[MODEL]
st.write(
    "The commentary comes from {model}, run at effort {effort}, through one "
    "function that makes every model call. A reply is read by its stop reason "
    "first: a refusal, a reply cut off at the token limit, or a reply with no "
    "text shows one plain line and none of its text. A live run is costed at "
    "the rates of the model that served it: for {model}, USD {rin:g} per "
    "million input tokens and USD {rout:g} per million output tokens, read "
    "from Anthropic's pricing page on 6 December 2026. The worked example "
    "was written by an earlier model and keeps that model's rates.".format(
        model=MODEL, effort=EFFORT, rin=_RATE_IN, rout=_RATE_OUT))
st.write(
    "Every commentary, live or in the worked example, passes through the "
    "figure check before it is shown. It is P7's check, byte for byte. It "
    "reads each number written in digits, with its units and sign, and the "
    "direction words (rose, fell, favourable, adverse, offset and their kin), "
    "and compares them with the figures Python computed for the run. It "
    "flags for the reviewer and never blocks: the text is never changed. The "
    "flags show in the Figures and words to check box, after the text on the "
    "command line, in the PDF, in the audit record and in the sign-off.")
st.markdown("**The numbers as slots.**")
st.write(
    "By default the prompt gives each number as a key with its value, and "
    "the model writes each number as its key in braces, such as "
    "`{revenue.h2}`; Python then fills in the value, exactly as the prompt "
    "writes it. The figure check skips a filled value where it stands apart, "
    "since it is right by construction, but still reads its direction words "
    "and any number the model typed outside a slot. A key that names no "
    "figure is shown as \"[unknown figure: KEY]\" and is never filled. "
    "Figures mode, in which the prompt writes each number out and the model "
    "types it, remains as a setting (`NUMBERS_MODE` in `config.py`). On the "
    "live check of 13 December 2026, slots gave 0 flags against 2 in figures "
    "mode, for 5,260 input tokens against 3,373.")
st.markdown("Its limits:")
for _limit in (
        "Numbers spelt out in words are not read.",
        'A number binds to the nearest figure name in its clause: in the '
        'worked example, the 41.8% and EUR 3,549,185 after "COGS tracks '
        'revenue" are flagged because they bind to revenue.',
        'Offset words need a favourable and an adverse movement, so "9 '
        'planned hires offset by 6 departures" is flagged.',
        "Profit and loss words are judged, against the sign of the figure "
        "they name, but words such as rose, fell, favourable and adverse "
        "cannot be judged here, as a forecast has no budget or last year to "
        "compare against.",
        'A direction word about a what-if is read against the forecast line '
        'it names, not against the what-if\'s change, so "EBIT would rise by '
        'EUR -88,244" is not flagged, in either mode.',
        "A figure that falls exactly on a half is also accepted as the prompt "
        "rounds it, so at that half a written value with more places than the "
        "prompt shows can pass."):
    st.markdown("- " + _limit)

st.markdown("**The input hashes.**")
st.write(
    "Every run hashes each of its five input files from its raw bytes "
    "(SHA-256). The audit record keeps them in full, the CSV export carries "
    "them after the table, and a new PDF prints the first 12 characters of "
    "each. The sign-off record holds the same input hashes and the SHA-256 "
    "of the exact commentary signed, so a signed result names the inputs it "
    "came from.")

st.markdown("**The stale-clear fingerprint.**")
st.write(
    "The forecast page computes a SHA-256 fingerprint of the P&L's numeric "
    "values. When the fingerprint changes (because a driver was adjusted), "
    "any existing commentary is cleared automatically. This prevents stale "
    "commentary from describing a forecast that no longer exists, and forces "
    "a fresh run before the user can download a report with commentary.")

st.markdown("**Safety properties that are enforced, not hoped for.**")
st.write(
    "The base forecast is computed once and cached. Driver overrides go into "
    "a fresh run of the engine and leave the input data alone, so Reset "
    "defaults returns to the base forecast at once. The commentary "
    "fingerprint is checked on every render. Downloads build the PDF and CSV "
    "in memory with the same builders the CLI uses, but the two PDFs differ: "
    "the web PDF adds an Operational inputs section and a sign-off status "
    "line (DRAFT, or FINAL with the reviewer's name) that the CLI PDF leaves "
    "out. Tests cover the engine's override handling (an R&D override "
    "leaves the other lines unchanged, and restating a default reproduces "
    "the base forecast) and the shared builders; no test compares the web "
    "and CLI outputs or checks the cache.")

st.markdown("**Tested to a level a finance tool should be.**")
st.write(
    "The suite covers the forecast engine, the driver controls mapping, "
    "the commentary fingerprint and section parsing, the shared output "
    "builders (PDF with and without commentary, CSV content, data hashes), "
    "the requires-review logic across five branches, the audit record "
    "shape, and the sign-off rule with the Sign-off section from run to "
    "FINAL. The web layer reuses the same tested pipeline unchanged; the "
    "pages orchestrate and render, they never recompute. Every reply kind "
    "the model can give is tested on both call paths with a fake client, "
    "and no test reaches the network. CI runs the suite on Python 3.13 and "
    "3.14 on every push.")

st.markdown("**Built for a public, keyless demo.**")
st.write(
    "Everything here runs on a synthetic sample entity, so there is no "
    "confidential data anywhere in the app or its history. The forecast page "
    "includes a worked example that needs no API key: the base forecast shows "
    "captured commentary from a real run, so the reasoning and the output are "
    "visible even without running a live analysis.")

st.markdown("---")
st.caption(
    "The sample data is synthetic and the figures are illustrative. The "
    "architecture, the governance model, and the test coverage are real.")
