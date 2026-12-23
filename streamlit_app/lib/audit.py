# =============================================================================
# lib/audit.py -- session-only audit trail for forecast runs
# =============================================================================
# Follows the same pattern as Projects 3 and 4: session state, no disk writes,
# cleared when the browser tab closes. The build_audit_record function is pure
# (no Streamlit dependency) so it can be tested headless. A commentary run's
# row gains its sign-off when a reviewer signs that run (add_signoff), and
# the reviewer's note when one is added (keep_note, Step 11).
# =============================================================================

from datetime import datetime, timezone

import streamlit as st

from streamlit_app.lib.cost import estimate_cost

AUDIT_KEY = "forecast_audit"


def build_audit_record(eff_drivers_df, fingerprint, actuals_hash, driver_hash,
                       flags, has_commentary=False, tok_in=0, tok_out=0,
                       stop_reason=None, overrides=None, model=None,
                       figure_flags=(), input_files=None, commentary="",
                       filled=None):
    """Build an audit record dict. Pure function, no Streamlit dependency.

    Parameters
    ----------
    eff_drivers_df : DataFrame
        The effective driver table (base or with overrides applied).
    fingerprint : str
        The 16-char forecast fingerprint from commentary.forecast_fingerprint.
    actuals_hash, driver_hash : str
        SHA-256 hashes of the input files.
    flags : list[str]
        Validation flags from the forecast engine.
    has_commentary : bool
        Whether AI commentary was generated for this run.
    tok_in, tok_out : int
        Token counts (0 when no commentary).
    stop_reason : str or None
        Claude stop reason (None when no commentary).
    overrides : dict or None
        The driver_overrides dict, if any adjustments were applied.
    model : str or None
        The model that served the commentary (Step 9a); None is config's
        MODEL. The cost is estimated at its rates.
    figure_flags : list of Flag
        The figure check's flags on the commentary (Step 9b).
    input_files : dict or None
        {path: SHA-256} of the inputs the run read (Step 9c); None hashes
        the five input files in config.py.
    commentary : str
        The commentary shown (Step 9g): the short-output rule reads its
        words, not tok_out.
    filled : Filled or None
        A slots-mode reply, filled (src/slots.py, Step 10b): the row then
        keeps the slotted and filled texts with their SHA-256, and the slots
        used and unknown. commentary is the filled text.
    """
    from config import EFFORT, MODEL
    from src import figures
    from src.step4_output_writer import check_requires_review, run_input_files
    model = model or MODEL

    drivers_summary = []
    for _, row in eff_drivers_df.iterrows():
        drivers_summary.append({
            "line": row["line_item"],
            "method": row["driver_type"],
            "value": float(row["driver_value"]),
        })

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "fingerprint": fingerprint,
        "actuals_hash": actuals_hash,
        "driver_hash": driver_hash,
        "effective_drivers": drivers_summary,
        "overrides_applied": overrides is not None,
        "flags": list(flags),
        "has_commentary": has_commentary,
        "model": model if has_commentary else None,
        "effort": EFFORT if has_commentary else None,
        "input_files": dict(input_files if input_files is not None
                            else run_input_files()),
        **figures.figure_check_record(figure_flags if has_commentary else ()),
        "tokens_in": tok_in,
        "tokens_out": tok_out,
        "cost": (estimate_cost(tok_in, tok_out, model=model)
                 if has_commentary else None),
        "requires_review": check_requires_review(
            flags, stop_reason, commentary, has_commentary,
        ),
    }
    if filled is not None:
        record.update(filled.record())
    return record


def record_run(**kwargs):
    """Build an audit record and store it in session state (newest first)."""
    if AUDIT_KEY not in st.session_state:
        st.session_state[AUDIT_KEY] = []
    rec = build_audit_record(**kwargs)
    st.session_state[AUDIT_KEY].insert(0, rec)
    return rec


def get_runs():
    """Return all audit records (newest first)."""
    return st.session_state.get(AUDIT_KEY, [])


def add_signoff(run_timestamp, signoff_record):
    """Add a sign-off to the commentary run it was made for, found by the
    run's timestamp. signoff_record is SignOff.record(...) from
    src/signoff.py: who, when, and what was outstanding at sign-off; since
    Step 11, with the note that stands (reviewer_note) and its SHA-256. The
    row keeps the notes replaced before it (notes_replaced)."""
    for run in get_runs():
        if run["timestamp"] == run_timestamp:
            run.update(signoff_record)
            run.setdefault("notes_replaced", [])
            return run
    return None


def keep_drafts(run_timestamp, drafts):
    """Put the drafts of a commentary on the run they belong to, found by
    the run's timestamp (Step 11): every draft, the first included, in
    order, as lib/redraft.py's records keep them."""
    for run in get_runs():
        if run["timestamp"] == run_timestamp:
            run["drafts"] = drafts
            return run
    return None


def keep_note(run_timestamp, note_record, replaced_record=None):
    """Put the reviewer's note on the commentary run it was written for,
    found by the run's timestamp (Step 11). note_record is Note.record()
    from src/review_note.py, kept as reviewer_note; replaced_record, when
    given, is the note it replaced, kept in notes_replaced."""
    for run in get_runs():
        if run["timestamp"] == run_timestamp:
            kept = run.setdefault("notes_replaced", [])
            if replaced_record is not None:
                kept.append(replaced_record)
            run["reviewer_note"] = note_record
            return run
    return None
