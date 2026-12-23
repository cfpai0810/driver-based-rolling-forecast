"""Step 9: the P7 engineering kit on Project 2, line by line.

9a  the model, claude-sonnet-5-5: one function makes every model call, the
    request it sends, and every reply kind on both call paths (the command
    line and the web page's Write commentary);
9b  the figure check (src/checks.py, P7's, byte for byte) on every model
    text: the stored example's flags, the seeded error, the box on the page,
    the audit line and the sign-off record;
9c  hash lineage: one hash of an input file, the input files in the audit,
    the outputs and the sign-off record;
9d  the lock files and CI (the network guard and the count are in
    test_guard.py and test_counts.py);
9e  the README and the How it's built page;
9g  the short-output rule in words, the live check's text and seconds, and
    the words that were no longer true;
9h  the cost and time sentence built from the measured run, and money
    figures also registered as the prompt writes them.

No test reaches the network or needs a key: a fake client plays the model.
"""

import ast
import json
import re
import runpy
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from tests import step9_fakes as fakes

ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "streamlit_app"
FORECAST_PAGE = APP_DIR / "views" / "forecast.py"

INPUTS = {
    "data/actuals_ytd.csv":
        "e7bb8224d1e87bbd9997e5a0d1b4f2b06de5bce22e03d052066d00b51b9ae7b7",
    "data/driver_table.csv":
        "6439e704a7a4e9fb7d9075ec92c383d6c66a352e45e69f8207291805f31ae921",
    "data/operational_actuals.csv":
        "7ecf6a5ed8673f7b9ea7c05e1b63b1373551dd64de5915397e4f29b29f98526b",
    "data/headcount_schedule.csv":
        "5a678397460f5d8c92f282c8b3309276ef9dedef3d687a28c70453cbce9ea914",
    "data/customer_targets.csv":
        "5098cbc160cfcacfc1c5a1b3b7a83d76d131d22357ec00242af6262876a8ba6d",
}
CHECKS_SHA256 = "cf4b2daa5505a420fd572e3c0780b1545396509b94f126d0f49a1d37d5428aba"
TEST_CHECKS_SHA256 = "b6d23f166d3c8120b3de365640bc412cc61d6a6682060ae6772c47f26b167adb"
HASHING_SHA256 = "c76f79d0ee93bb35e532085153c91cf52811dc79ac313d3a1a13748da907b9dd"

# The stored example's flags, exactly (the brief's 9b.8): the three figures
# the model computed itself, then the check's known limits
EXAMPLE_FLAGS = [
    ("numeric", "41.8%", "Revenue"),
    ("numeric", "EUR 3,549,185", "Revenue"),
    ("numeric", "10%", "Revenue"),
    ("numeric", "EUR 280,000", "Revenue"),
    ("numeric", "EUR 163,000", "EBIT"),
    ("direction", "offset", None),
]
# Today's cost line for the worked example, at claude-sonnet-4-6's rates
EXAMPLE_COST_LINE = (
    "2,354 tokens (1,742 in + 612 out). Estimated cost about EUR 0.01 (about "
    "USD 0.01 at an assumed 1.08 USD/EUR). This is an estimate; your actual "
    "cost is billed by Anthropic.")

# A commentary in the page's sections, whole and in two blocks
TEXT = ("FORECAST OVERVIEW\nH2 2026 revenue is EUR 8,490,872 and operating "
        "profit is EUR 542,191.\n\nDATA FLAGS\nNo flags raised.")
FIRST = "FORECAST OVERVIEW\nH2 2026 revenue is EUR 8,490,872, "
SECOND = "and operating profit is EUR 542,191.\n\nDATA FLAGS\nNo flags raised."
OUTCOMES = fakes.every_outcome(TEXT, FIRST, SECOND)
IDS = [name for name, *_ in OUTCOMES]
REQUEST_KEYS = {"model", "max_tokens", "messages", "output_config", "system"}


def _base_run():
    """The base forecast's inputs and results, as the command line computes them."""
    from config import (ACTUALS_FILE, CUSTOMER_FILE, DRIVER_FILE, HEADCOUNT_FILE,
                        OPERATIONAL_FILE)
    from src.step1_data_loader import (detect_boundary, load_actuals, load_customer_targets,
                                       load_drivers, load_headcount_schedule,
                                       load_operational_actuals)
    from src.step2_forecast_engine import build_pnl, calculate_forecast
    actuals, drivers = load_actuals(ACTUALS_FILE), load_drivers(DRIVER_FILE)
    operational = load_operational_actuals(OPERATIONAL_FILE)
    headcount, customers = load_headcount_schedule(HEADCOUNT_FILE), load_customer_targets(
        CUSTOMER_FILE)
    last, periods = detect_boundary(actuals)
    full, detail, flags = calculate_forecast(actuals, drivers, operational, headcount,
                                             customers, last, periods, int(last[:4]) - 1)
    pnl = build_pnl(full, periods)
    return dict(full=full, pnl=pnl, detail=detail, drivers=drivers, flags=flags,
                last=last, periods=periods, headcount=headcount, customers=customers)


@pytest.fixture(scope="module")
def base_run():
    return _base_run()


def _run_figures(run):
    from src import figures
    return figures.build(run["full"], run["pnl"], run["detail"], run["drivers"],
                         run["flags"], run["last"], run["periods"], run["headcount"],
                         run["customers"])


def _flags_of(text, run):
    from src import figures
    return [(f.kind, f.text, f.figure) for f in figures.check(text, _run_figures(run))]


def _app():
    from streamlit.testing.v1 import AppTest
    return AppTest.from_file(str(FORECAST_PAGE), default_timeout=180)


def _live(outcome):
    """The Forecast page with a recording fake client, Write commentary clicked."""
    client = fakes.RecordingClient(outcome)
    at = _app()
    at.session_state["live_client"] = client
    at.run()
    next(b for b in at.button if b.label == "Write commentary").click().run()
    assert not at.exception, at.exception
    return at, client


def _run_markdown(at):
    return [m.value for m in at.tabs[1].markdown]


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """Runs main.py as the command line does, with a recording fake client and
    the outputs in a temporary folder. Returns (exit code, stdout, the audit
    lines, the client, the texts the figure check read)."""
    import src.figures
    import src.step3_ai_engine as engine
    import src.step4_output_writer as writer
    out = tmp_path / "output"
    out.mkdir()
    monkeypatch.setattr(writer, "OUTPUT_DIR", out)
    monkeypatch.setattr(writer, "AUDIT_LOG", out / "audit_log.jsonl")
    read = []
    real_check = src.figures.check

    def check(text, run):
        read.append(text)
        return real_check(text, run)

    monkeypatch.setattr(src.figures, "check", check)

    def run(outcome, capsys):
        client = fakes.RecordingClient(outcome)
        monkeypatch.setattr(engine, "client", client)
        code = 0
        try:
            runpy.run_path(str(ROOT / "main.py"), run_name="__main__")
        except SystemExit as stop:
            code = stop.code
        stdout = capsys.readouterr().out
        audit = out / "audit_log.jsonl"
        lines = ([json.loads(line) for line in audit.read_text(encoding="utf-8").splitlines()]
                 if audit.exists() else [])
        return code, stdout, lines, client, read
    return run


# =============================================================================
# 9a: the model
# =============================================================================

class Test9aTheModel:
    def test_line1_the_model_block(self):
        import config
        assert (config.MODEL, config.EFFORT, config.MAX_TOKENS) == (
            "claude-sonnet-5-5", "medium", 16000)

    def test_line2_no_file_names_a_model_but_config(self):
        named = re.compile(r"claude-(?:sonnet|opus|haiku)|\b(?:Sonnet|Opus|Haiku)\s+\d",
                           re.IGNORECASE)
        stored = {"streamlit_app/lib/example_run.py"}
        places = [ROOT / "main.py", ROOT / "review.py"] + [
            path for folder in ("src", "streamlit_app", "scripts")
            for path in sorted((ROOT / folder).rglob("*")) if path.is_file()]
        found = []
        for path in places:
            rel = path.relative_to(ROOT).as_posix()
            if rel in stored or "__pycache__" in rel or not path.exists():
                continue
            if named.search(path.read_text(encoding="utf-8", errors="replace")):
                found.append(rel)
        assert found == []
        # The stored example keeps the model that wrote it
        from streamlit_app.lib.example_run import EXAMPLE
        assert EXAMPLE["model"] == "claude-sonnet-4-6"

    def test_line3_one_place_calls_the_model(self):
        skip = {".git", "tests", "__pycache__", "venv", ".venv", "output", "generated"}
        found = []
        for path in ROOT.rglob("*"):
            if not path.is_file() or skip & set(path.relative_to(ROOT).parts):
                continue
            if path.suffix not in (".py", ".md", ".txt", ".toml", ".yml", ".yaml", ".cfg"):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            found += [path.relative_to(ROOT).as_posix()] * text.count("messages.create")
        assert found == ["src/model_call.py"]

    def test_line4_the_request_on_the_command_line(self, cli, capsys):
        code, _, _, client, _ = cli(fakes.reply([fakes.text_block(TEXT)]), capsys)
        assert code == 0
        (request,) = client.requests
        self._request_is_the_kit(request)

    def test_line4_the_request_on_the_page(self):
        _, client = _live(fakes.reply([fakes.text_block(TEXT)]))
        (request,) = client.requests
        self._request_is_the_kit(request)

    @staticmethod
    def _request_is_the_kit(request):
        assert set(request) == REQUEST_KEYS
        assert request["model"] == "claude-sonnet-5-5"
        assert request["max_tokens"] == 16000
        assert request["output_config"] == {"effort": "medium"}
        assert not {"temperature", "top_p", "top_k", "thinking"} & set(request)
        assert [m["role"] for m in request["messages"]] == ["user"]

    @pytest.mark.parametrize("name, outcome, code, shown", OUTCOMES, ids=IDS)
    def test_line5_every_outcome_on_the_command_line(self, cli, capsys, monkeypatch, name,
                                                     outcome, code, shown):
        import config
        from streamlit_app.lib.errors import model_failure_message
        # Figures mode, set: the check reads the reply as written (slots is
        # the default since Step 10e, and test_step10 covers its outcomes)
        monkeypatch.setattr(config, "NUMBERS_MODE", "figures")
        exit_code, stdout, lines, _, read = cli(outcome, capsys)
        if code is None:
            assert exit_code == 0
            assert shown in stdout
            assert stdout.index(shown) < stdout.index("FIGURES AND WORDS TO CHECK")
            assert read == [shown]
            (line,) = lines
            assert line["output_tokens"] == 612
        else:
            # One plain line; nothing written, nothing shown as commentary,
            # and the figure check never runs on a text that does not exist
            assert exit_code == 1
            assert stdout.rstrip().endswith("[STOP] " + model_failure_message(code))
            assert "ROLLING FORECAST COMMENTARY" not in stdout
            assert "Traceback" not in stdout
            assert lines == [] and read == []

    @pytest.mark.parametrize("name, outcome, code, shown", OUTCOMES, ids=IDS)
    def test_line5_every_outcome_on_the_page(self, monkeypatch, name, outcome, code, shown):
        import config
        import src.figures
        from streamlit_app.lib.errors import model_failure_message
        from streamlit_app.lib.example_run import EXAMPLE
        # Figures mode, set: the check reads the reply as written (slots is
        # the default since Step 10e, and test_step10 covers its outcomes)
        monkeypatch.setattr(config, "NUMBERS_MODE", "figures")
        read = []
        real_check = src.figures.check

        def check(text, run):
            read.append(text)
            return real_check(text, run)

        with patch.object(src.figures, "check", check):
            at, _ = _live(outcome)
        live_reads = [text for text in read if text != EXAMPLE["commentary"]]
        boxes = [m for m in _run_markdown(at) if "Figures and words to check" in m]
        if code is None:
            assert at.session_state["_commentary_text"] == shown
            assert live_reads == [shown]
            assert len(boxes) == 2       # under the commentary, and in the sign-off
            assert not at.error
        else:
            assert [e.value for e in at.error] == [model_failure_message(code)]
            assert "Traceback" not in at.error[0].value
            assert "_commentary_text" not in at.session_state
            assert live_reads == [] and boxes == []
            assert not [m for m in _run_markdown(at) if "sc-exp-kicker" in m]

    def test_line5_each_code_has_one_plain_message(self):
        from streamlit_app.lib.errors import MODEL_FAILURE_MESSAGES
        for code in ("model_refused", "reply_cut_off", "unreadable_reply"):
            message = MODEL_FAILURE_MESSAGES[code]
            assert message and "{" not in message and "Traceback" not in message

    def test_line6_live_cost_at_two_and_ten_dollars(self):
        from streamlit_app.lib.cost import estimate_cost
        cost = estimate_cost(1_000_000, 1_000_000, model="claude-sonnet-5-5")
        assert round(cost["usd"], 6) == 12.0
        assert round(estimate_cost(1_000_000, 0, model="claude-sonnet-4-6")["usd"], 6) == 3.0
        # A live run is costed at the rates of the model that served it
        at, _ = _live(fakes.reply([fakes.text_block(TEXT)], input_tokens=1_000_000,
                                  output_tokens=1_000_000))
        captions = [c.value for c in at.tabs[1].caption]
        assert any("about USD 12.00" in c for c in captions)

    def test_line6_the_worked_example_cost_line_is_unchanged(self):
        from streamlit_app.lib.cost import format_cost
        from streamlit_app.lib.example_run import EXAMPLE
        assert format_cost(EXAMPLE["tokens_in"], EXAMPLE["tokens_out"],
                           model=EXAMPLE["model"]) == EXAMPLE_COST_LINE
        at = _app()
        at.run()
        assert EXAMPLE_COST_LINE in [c.value for c in at.tabs[0].caption]


# =============================================================================
# 9b: the figure check
# =============================================================================

class Test9bTheCheck:
    def test_line7_the_check_is_p7s_byte_for_byte(self):
        from src.hashing import file_sha256
        assert file_sha256(ROOT / "src" / "checks.py") == CHECKS_SHA256
        assert file_sha256(ROOT / "tests" / "test_checks.py") == TEST_CHECKS_SHA256

    def test_line8_the_stored_examples_flags(self, base_run):
        from streamlit_app.lib.example_run import EXAMPLE
        assert _flags_of(EXAMPLE["commentary"], base_run) == EXAMPLE_FLAGS

    def test_line9_the_seeded_error_is_flagged(self, base_run):
        from streamlit_app.lib.example_run import EXAMPLE
        text = EXAMPLE["commentary"]
        assert text.count("operating profit of EUR 542,191") == 1
        seeded = text.replace("operating profit of EUR 542,191",
                              "operating profit of EUR 524,191")
        found = _flags_of(seeded, base_run)
        added = [f for f in found if f not in EXAMPLE_FLAGS]
        assert added == [("numeric", "EUR 524,191", "operating profit")]

    def test_line10_the_box_on_the_worked_example(self, base_run):
        from src import figures
        from streamlit_app.lib.example_run import EXAMPLE
        from streamlit_app.lib.figure_box import figure_box_html
        at = _app()
        at.run()
        flags = figures.check(EXAMPLE["commentary"], _run_figures(base_run))
        boxes = [m.value for m in at.tabs[0].markdown if "Figures and words to check" in m.value]
        assert boxes == [figure_box_html(flags)]
        for flag in flags:
            assert flag.reason.replace("'", "&#x27;") in boxes[0]
        # Under the model's text, before the cost line
        values = [n.value for n in at.tabs[0].children.values() if hasattr(n, "value")]
        assert values.index(boxes[0]) > max(i for i, v in enumerate(values)
                                            if "sc-exp-kicker" in str(v))

    def test_line10_live_run_box_audit_and_signoff(self, base_run):
        from src.hashing import file_sha256
        from streamlit_app.lib.figure_box import figure_box_html
        seeded = TEXT.replace("EUR 542,191", "EUR 524,191")
        at, _ = _live(fakes.reply([fakes.text_block(seeded)]))
        flags = at.session_state["_commentary_flags"]
        assert [(f.kind, f.text) for f in flags] == [("numeric", "EUR 524,191")]
        assert _run_markdown(at).count(figure_box_html(flags)) == 2
        (row,) = at.session_state["forecast_audit"]
        assert row["figure_check"] == [{"kind": "numeric", "text": "EUR 524,191",
                                        "figure": "operating profit",
                                        "reason": flags[0].reason}]
        assert row["checks_sha256"] == file_sha256(ROOT / "src" / "checks.py")
        at.text_input(key="_signoff_reviewer").input("A. Reviewer").run()
        at.text_input(key="_signoff_sign").input("SIGN").run()
        at.button(key="_signoff_button").click().run()
        assert not at.exception
        (row,) = at.session_state["forecast_audit"]
        assert row["status"] == "final"
        assert row["acknowledged_flags"] == row["figure_check"]

    def test_line10_the_command_line_audit_and_review(self, cli, capsys, monkeypatch):
        import review
        seeded = TEXT.replace("EUR 542,191", "EUR 524,191")
        code, stdout, (line,), _, _ = cli(fakes.reply([fakes.text_block(seeded)]), capsys)
        assert code == 0
        assert "'EUR 524,191' matches no figure for operating profit." in stdout
        assert [f["text"] for f in line["figure_check"]] == ["EUR 524,191"]
        assert line["checks_sha256"] == CHECKS_SHA256
        # review.py is the command line's sign-off
        import src.step4_output_writer as writer
        monkeypatch.setattr(review, "AUDIT_LOG", writer.AUDIT_LOG)
        review.mark_reviewed("A. Reviewer")
        signed = json.loads(writer.AUDIT_LOG.read_text(encoding="utf-8").splitlines()[-1])
        assert signed["acknowledged_flags"] == line["figure_check"]
        assert signed["input_files"] == INPUTS
        from src.lineage import text_sha256
        assert signed["signed_text_sha256"] == text_sha256(seeded)

    def test_line11_no_figure_name_is_a_short_word(self, base_run):
        from src import figures
        names = {f.name.lower() for f in _run_figures(base_run).figures}
        assert not names & set(figures.SHORT_WORDS)
        every = {n.lower() for group in figures.LINE_NAMES.values() for n in group}
        assert not (every | set(figures.SEASONALITY_NAMES)) & set(figures.SHORT_WORDS)
        assert figures.SHORT_WORDS == ("a", "an", "as", "at", "by", "in", "is", "it", "of",
                                       "on", "or", "the", "to")

    def test_the_check_never_changes_the_text(self, base_run):
        from src import figures
        from streamlit_app.lib.example_run import EXAMPLE
        text = EXAMPLE["commentary"]
        before = str(text)
        figures.check(text, _run_figures(base_run))
        assert text == before


# =============================================================================
# 9c: hashes
# =============================================================================

class Test9cHashes:
    def test_line12_one_hash_of_an_input_file(self):
        from src.hashing import file_sha256
        assert file_sha256(ROOT / "src" / "hashing.py") == HASHING_SHA256
        offenders = []
        places = [ROOT / "main.py", ROOT / "review.py", ROOT / "config.py"] + [
            p for folder in ("src", "streamlit_app", "scripts")
            for p in (ROOT / folder).rglob("*.py")]
        for path in places:
            rel = path.relative_to(ROOT).as_posix()
            if rel == "src/hashing.py" or not path.exists():
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                if name in ("file_digest",) or (name == "new" and node.args and getattr(
                        node.args[0], "value", None) == "sha256"):
                    offenders.append(rel)
                if name == "sha256":
                    # A hash of a text is fine: its argument is the text, encoded
                    arg = node.args[0] if node.args else None
                    encoded = (isinstance(arg, ast.Call)
                               and getattr(arg.func, "attr", "") == "encode")
                    if not encoded:
                        offenders.append(rel)
        assert offenders == []

    def test_line13_a_sample_run_on_the_command_line(self, cli, capsys):
        code, _, (line,), _, _ = cli(fakes.reply([fakes.text_block(TEXT)]), capsys)
        assert code == 0
        assert line["input_files"] == INPUTS
        # The older fields keep their meaning and their values
        assert line["actuals_hash"] == "sha256:" + INPUTS["data/actuals_ytd.csv"]
        assert line["driver_hash"] == "sha256:" + INPUTS["data/driver_table.csv"]

    def test_line13_the_page_gives_the_same_hashes(self, cli, capsys):
        _, _, (line,), _, _ = cli(fakes.reply([fakes.text_block(TEXT)]), capsys)
        at, _ = _live(fakes.reply([fakes.text_block(TEXT)]))
        (row,) = at.session_state["forecast_audit"]
        assert row["input_files"] == line["input_files"] == INPUTS

    def test_line14_one_byte_changes_only_its_own_hash(self, tmp_path):
        from src import lineage
        copies = []
        for rel in INPUTS:
            copy = tmp_path / Path(rel).name
            shutil.copyfile(ROOT / rel, copy)
            copies.append(copy)
        before = lineage.input_files(copies)
        assert list(before.values()) == list(INPUTS.values())
        target = copies[1]
        data = bytearray(target.read_bytes())
        data[-2] = data[-2] ^ 1
        target.write_bytes(bytes(data))
        after = lineage.input_files(copies)
        changed = [k for k in before if before[k] != after[k]]
        assert changed == [lineage.path_key(target)]

    def test_line14_one_character_changes_only_the_signed_hash(self):
        from src import lineage
        signed = lineage.signoff_links(flags=[{"text": "x"}], input_files_used=INPUTS,
                                       signed_text=TEXT)
        other = lineage.signoff_links(flags=[{"text": "x"}], input_files_used=INPUTS,
                                      signed_text=TEXT.replace("revenue", "Revenue", 1))
        assert [k for k in signed if signed[k] != other[k]] == ["signed_text_sha256"]

    def test_the_signoff_record_links_it_up(self):
        from src import lineage
        at, _ = _live(fakes.reply([fakes.text_block(TEXT)]))
        at.text_input(key="_signoff_reviewer").input("A. Reviewer").run()
        at.text_input(key="_signoff_sign").input("SIGN").run()
        at.button(key="_signoff_button").click().run()
        (row,) = at.session_state["forecast_audit"]
        assert row["input_files"] == INPUTS
        assert row["signed_text_sha256"] == lineage.text_sha256(TEXT)

    def test_the_outputs_carry_the_hashes(self, base_run):
        from src import lineage
        from src.step4_output_writer import build_csv_bytes, build_pdf_bytes
        from tests.test_pipeline import _pdf_lines
        csv = build_csv_bytes(base_run["pnl"]).decode("utf-8")
        for rel, sha in INPUTS.items():
            assert "{},{}\n".format(rel, sha) in csv
        assert csv.startswith(base_run["pnl"].to_csv(index=False))
        pdf = _pdf_lines(build_pdf_bytes(
            base_run["full"], base_run["pnl"], base_run["drivers"], base_run["flags"],
            base_run["last"], base_run["periods"], commentary=TEXT, tok_in=1, tok_out=1))
        for rel, sha in INPUTS.items():
            assert "{} SHA-256 {}".format(rel, lineage.short(sha)) in pdf
            assert sha not in pdf
        assert "FIGURES AND WORDS TO CHECK" in pdf


# =============================================================================
# 9d: the lock files and CI
# =============================================================================

class Test9dSuiteAndCI:
    def test_line15_the_lock_files_are_exact_pins(self):
        pin = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*==[0-9][^\s;]*$")
        for name in ("requirements.txt", "requirements-dev.txt"):
            for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
                line = line.strip()
                assert (not line or line.startswith("#") or line.startswith("-r ")
                        or pin.match(line)), (name, line)

    def test_line16_ci_runs_on_both_pythons_without_secrets(self):
        workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
        assert "python-version: [\"3.13\", \"3.14\"]" in workflow
        assert "permissions:\n  contents: read" in workflow
        assert "push:" in workflow and "pull_request:" in workflow
        assert "secrets" not in workflow
        assert "pip install -r requirements.txt -r requirements-dev.txt" in workflow


class Test9dTheRealKeyCheck:
    """The key gate's own format check, unpatched. The stand-in key never
    starts with a real key's prefix, and the autouse fixtures let it through
    key_gate only; here claude_client's function runs as the app runs it."""

    def test_the_prefix_is_pinned_by_its_parts(self):
        from streamlit_app.lib import claude_client
        assert claude_client.KEY_PREFIX == "-".join(("sk", "ant", ""))

    def test_the_real_check_accepts_a_whole_key_and_rejects_the_rest(self, monkeypatch):
        # The prefix is a stand-in, so no test key starts with the real one;
        # the function reads it at each call
        from streamlit_app.lib import claude_client
        monkeypatch.setattr(claude_client, "KEY_PREFIX", "stand-in-")
        check = claude_client.looks_like_anthropic_key
        assert check("stand-in-" + "x" * 90) is True
        assert check("  stand-in-" + "x" * 90 + "  ") is True
        # Too short with the right prefix (the length rule), the wrong
        # prefix, and no key at all
        for key in ("stand-in-x", "other-" + "x" * 90, "", None):
            assert not check(key), key


# =============================================================================
# 9e: the docs
# =============================================================================

class Test9eDocs:
    def test_line18_the_readme_says_what_changed(self):
        readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
        for said in ("claude-sonnet-5-5", "effort medium", "Figures and words to check",
                     "flags for the reviewer and never blocks", "P7's check, byte for byte",
                     "Numbers spelt out in words are not read",
                     "A number binds to the nearest figure name in its clause",
                     "need a favourable and an adverse movement", "input_files",
                     "signed_text_sha256", "CI runs the suite on Python 3.13 and 3.14"):
            assert said in readme, said

    def test_line18_how_its_built_says_what_changed(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(APP_DIR / "views" / "how_its_built.py"),
                               default_timeout=60).run()
        assert not at.exception
        text = " ".join(" ".join(m.value for m in at.markdown).split())
        for said in ("claude-sonnet-5-5", "effort medium", "Figures and words to check",
                     "never blocks", "P7's check, byte for byte",
                     "Numbers spelt out in words are not read", "SHA-256",
                     "Python 3.13 and 3.14"):
            assert said in text, said


# =============================================================================
# Section 7: the owner's live check (scripts/live_check.py), with fakes only
# =============================================================================

def _live_check():
    """scripts/live_check.py as a module; each test replaces its git calls."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "live_check", ROOT / "scripts" / "live_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git_says(branch="step11", head="1" * 40, changed=""):
    answers = {("rev-parse", "--abbrev-ref", "HEAD"): branch,
               ("rev-parse", "HEAD"): head,
               ("status", "--porcelain", "--untracked-files=no"): changed}
    return lambda *args: answers[args]


def _never_built():
    pytest.fail("a client was built")


# Step 10d: each line gives its numbers mode; the slots line (the second)
# also the slotted text, the unknown slots and the digits outside a slot
LIVE_LINE_KEYS = {"app", "call", "mode", "model_asked", "model_served", "stop_reason",
                  "effort", "input_tokens", "output_tokens", "code", "flags",
                  "input_files", "text", "seconds"}
SLOTS_LINE_KEYS = LIVE_LINE_KEYS | {"slotted_text", "unknown_slots",
                                    "digits_outside_slots"}
# The key prefix, by its parts, so no file in the branch holds it whole
KEY_PREFIX = "-".join(("sk", "ant"))


def _live_check_run(client, tmp_path, monkeypatch, ticks=None):
    """main() at the expected head with the fake client given: (lines, raw file).
    ticks, when given, are the clock's readings, in turn."""
    import dotenv
    from types import SimpleNamespace
    monkeypatch.setattr(dotenv, "load_dotenv", dotenv.load_dotenv)
    check = _live_check()
    monkeypatch.setattr(check, "_git", _git_says())
    monkeypatch.setattr(check, "build_client", lambda: client)
    if ticks is not None:
        clock = iter(ticks)
        monkeypatch.setattr(check, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    out = tmp_path / "results.jsonl"
    assert check.main(["--expect-head", "1" * 40, "--out", str(out)]) == 0
    raw = out.read_text(encoding="utf-8")
    return [json.loads(line) for line in raw.splitlines()], raw


class TestLiveCheckGates:
    @pytest.mark.parametrize("git, said", [
        (dict(branch="main"), "not step11"),
        (dict(head="2" * 40), "the head is"),
        (dict(changed=" M config.py"), "a tracked file has changed"),
    ], ids=["another branch", "another head", "a changed file"])
    def test_it_stops_before_anything_is_sent(self, git, said, tmp_path, monkeypatch,
                                              capsys):
        import dotenv
        monkeypatch.setattr(dotenv, "load_dotenv", dotenv.load_dotenv)
        check = _live_check()
        monkeypatch.setattr(check, "_git", _git_says(**git))
        monkeypatch.setattr(check, "build_client", _never_built)
        out = tmp_path / "results.jsonl"
        assert check.main(["--expect-head", "1" * 40, "--out", str(out)]) == 2
        printed = capsys.readouterr().out
        assert "Nothing was sent" in printed and said in printed
        assert not out.exists()

    def test_the_results_file_sits_outside_the_clone(self, tmp_path, monkeypatch, capsys):
        import dotenv
        monkeypatch.setattr(dotenv, "load_dotenv", dotenv.load_dotenv)
        check = _live_check()
        monkeypatch.setattr(check, "_git", _git_says())
        monkeypatch.setattr(check, "build_client", _never_built)
        assert check.main(["--expect-head", "1" * 40,
                           "--out", str(ROOT / "results.jsonl")]) == 2
        assert "inside the clone" in capsys.readouterr().out
        assert not (ROOT / "results.jsonl").exists()
        assert check.out_problem(tmp_path / "results.jsonl") is None

    def test_the_client_is_anthropics_api_with_no_retries(self, monkeypatch):
        check = _live_check()
        monkeypatch.setenv("ANTHROPIC_API_KEY", "stand-in")
        monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
        client = check.build_client()
        assert str(client.base_url).rstrip("/") == "https://api.anthropic.com"
        assert client.max_retries == 0
        monkeypatch.setenv("ANTHROPIC_API_KEY", "")
        with pytest.raises(SystemExit, match="Nothing was sent"):
            check.build_client()

    def test_it_names_no_model_and_reads_the_key_from_the_environment_only(self):
        source = (ROOT / "scripts" / "live_check.py").read_text(encoding="utf-8")
        assert "claude-" not in source
        assert source.count("ANTHROPIC_API_KEY") == 3
        assert 'os.environ.get("ANTHROPIC_API_KEY"' in source
        assert "getenv" not in source and "environ[" not in source

    def test_no_env_file_is_read(self, monkeypatch):
        import dotenv
        monkeypatch.setattr(dotenv, "load_dotenv", dotenv.load_dotenv)
        _live_check()._no_env_file()
        assert dotenv.load_dotenv() is False


class TestLiveCheckLines:
    def test_one_line_for_the_commentary_with_its_text_and_no_key(self, tmp_path,
                                                                  monkeypatch, base_run):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "stand-in")
        client = fakes.RecordingClient(fakes.reply([fakes.thinking_block(),
                                                    fakes.text_block(TEXT)]))
        lines, raw = _live_check_run(client, tmp_path, monkeypatch)
        # Step 10d: two calls, figures then slots; then Step 11's redraft
        # of the slots commentary
        assert len(lines) == 3 == len(client.requests)
        assert all(set(request) == REQUEST_KEYS for request in client.requests)
        line = lines[0]
        assert set(line) == LIVE_LINE_KEYS
        assert set(lines[1]) == SLOTS_LINE_KEYS
        assert [l["mode"] for l in lines] == ["figures", "slots", "slots"]
        assert [l["call"] for l in lines] == ["commentary", "commentary",
                                              "redraft (slots)"]
        assert (line["app"], line["call"], line["model_asked"], line["model_served"],
                line["stop_reason"], line["effort"], line["input_tokens"],
                line["output_tokens"], line["code"]) == (
            "P2", "commentary", "claude-sonnet-5-5", fakes.SERVED, "end_turn", "medium",
            1742, 612, None)
        from src import figures
        assert line["flags"] == figures.flag_records(
            figures.check(TEXT, _run_figures(base_run)))
        assert line["input_files"] == INPUTS
        # The text the page and the command line show; never the thinking
        assert line["text"] == TEXT and "Stand-in reasoning" not in raw
        assert isinstance(line["seconds"], float) and line["seconds"] >= 0
        assert "stand-in" not in raw
        assert KEY_PREFIX not in raw and "request_id" not in raw

    def test_a_seeded_error_shows_in_the_line(self, tmp_path, monkeypatch):
        seeded = TEXT.replace("542,191", "524,191")
        client = fakes.RecordingClient(fakes.reply([fakes.text_block(seeded)]))
        lines, raw = _live_check_run(client, tmp_path, monkeypatch)
        assert [flag["text"] for flag in lines[0]["flags"]] == ["EUR 524,191"]

    @pytest.mark.parametrize("name, outcome, code, shown", OUTCOMES[2:], ids=IDS[2:])
    def test_a_failure_is_one_line_with_its_code(self, name, outcome, code, shown,
                                                 tmp_path, monkeypatch):
        lines, raw = _live_check_run(fakes.RecordingClient(outcome), tmp_path, monkeypatch)
        # Step 10d: a line for each numbers mode, each a failure
        assert len(lines) == 2
        for line in lines:
            assert line["code"] == code and line["flags"] is None
            assert line["input_files"] == INPUTS
            # A failure shows no text: the line's text is null
            assert line["text"] is None
            assert isinstance(line["seconds"], float)
        assert raw.count("\"text\": null") == 2


class TestLiveCheck9g:
    """9g.2: each line gains the text the app shows (null for a failure) and
    the call's seconds; no line holds a request id or the key prefix."""

    def test_a_fake_replys_text_is_in_its_line(self, tmp_path, monkeypatch):
        shown = "FORECAST OVERVIEW\nA stand-in commentary of a few words."
        client = fakes.RecordingClient(fakes.reply([fakes.thinking_block(),
                                                    fakes.text_block(shown)]))
        lines, raw = _live_check_run(client, tmp_path, monkeypatch)
        assert lines[0]["text"] == shown

    def test_the_text_is_what_the_page_and_the_command_line_show(
            self, tmp_path, monkeypatch, cli, capsys):
        # A reply in two text blocks: the page and main.py show them joined
        outcome = fakes.reply([fakes.thinking_block(), fakes.text_block(FIRST),
                               fakes.text_block(SECOND)])
        lines, _ = _live_check_run(fakes.RecordingClient(outcome), tmp_path, monkeypatch)
        at, _ = _live(outcome)
        assert lines[0]["text"] == at.session_state["_commentary_text"] == FIRST + SECOND
        code, stdout, _, _, _ = cli(outcome, capsys)
        assert code == 0 and FIRST + SECOND in stdout

    @pytest.mark.parametrize("name, outcome, code, shown", OUTCOMES[2:], ids=IDS[2:])
    def test_a_failures_line_has_null_text(self, name, outcome, code, shown, tmp_path,
                                           monkeypatch):
        lines, raw = _live_check_run(fakes.RecordingClient(outcome), tmp_path, monkeypatch)
        assert lines[0]["code"] == code and lines[0]["text"] is None

    def test_seconds_to_one_decimal_place(self, tmp_path, monkeypatch):
        client = fakes.RecordingClient(fakes.reply([fakes.text_block(TEXT)]))
        lines, raw = _live_check_run(client, tmp_path, monkeypatch,
                                     ticks=[100.0, 112.34, 200.0, 230.06])
        # The two commentary calls; Step 11's redraft times its own call
        assert [line["seconds"] for line in lines[:2]] == [12.3, 30.1]
        assert '"seconds": 12.3' in raw and '"seconds": 30.1' in raw

    def test_no_line_holds_a_request_id(self, tmp_path, monkeypatch):
        reply = fakes.reply([fakes.text_block(TEXT)])
        reply._request_id = "req_stand_in_0001"     # as the SDK's reply carries one
        lines, raw = _live_check_run(fakes.RecordingClient(reply), tmp_path, monkeypatch)
        assert "req_stand_in_0001" not in raw and "request_id" not in raw
        assert not any("request" in key for key in lines[0])

    def test_the_key_prefix_is_never_in_the_file(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "stand-in")
        lines, raw = _live_check_run(
            fakes.RecordingClient(fakes.reply([fakes.text_block(TEXT)])),
            tmp_path, monkeypatch)
        assert raw.count(KEY_PREFIX) == 0 and "stand-in" not in raw


# =============================================================================
# 9g.1: the short-output rule reads the words shown, not the output tokens
# =============================================================================

def _words(count):
    """A commentary of exactly count words, with no figure in it."""
    return " ".join(["steady"] * count)


# (words, output tokens, short): the verdict's cases. On claude-sonnet-5-5
# the output tokens include the thinking, so only the words can say short.
SHORT_CASES = [(40, 1500, True), (300, 1500, False), (40, 100, True)]
SHORT_IDS = ["40 words, 1,500 tokens", "300 words, 1,500 tokens", "40 words, 100 tokens"]
SHORT_PAGE = ('<div class="sc-exp-caution">Human review recommended: unusually short '
              'commentary (40 words, under 150).</div>')


def _short_reply(words, tokens):
    return fakes.reply([fakes.thinking_block(), fakes.text_block(_words(words))],
                       output_tokens=tokens)


class Test9gShortOutput:
    def test_the_floor_and_the_word_rule(self):
        from src.step4_output_writer import LOW_WORD_FLOOR, is_short, word_count
        assert LOW_WORD_FLOOR == 150
        # A word is a whitespace-separated run with a letter or a digit in it
        assert word_count(
            "FORECAST OVERVIEW\n- Operating profit of EUR 542,191 (+12.0%) -- ok") == 9
        assert word_count("") == word_count(None) == 0
        assert is_short(_words(149)) and not is_short(_words(150))

    @pytest.mark.parametrize("words, tokens, short", SHORT_CASES, ids=SHORT_IDS)
    def test_the_shared_decision_reads_words(self, words, tokens, short):
        from src.step4_output_writer import check_requires_review
        assert check_requires_review([], "end_turn", _words(words),
                                     has_commentary=True) is short

    @pytest.mark.parametrize("words, tokens, short", SHORT_CASES, ids=SHORT_IDS)
    def test_on_the_command_line(self, cli, capsys, words, tokens, short):
        code, stdout, (line,), _, _ = cli(_short_reply(words, tokens), capsys)
        assert code == 0
        assert line["output_tokens"] == tokens and line["flags_raised"] == []
        # The base forecast raises no data flags, so only the words decide
        assert line["requires_review"] is short
        if short:
            assert "[WARN] Unusually short commentary (40 words, under 150)." in stdout
            assert ("Reason: the commentary is unusually short (40 words, under 150)"
                    in stdout)
        else:
            assert "nusually short" not in stdout and "nusually low" not in stdout

    @pytest.mark.parametrize("words, tokens, short", SHORT_CASES, ids=SHORT_IDS)
    def test_on_the_page(self, words, tokens, short):
        at, _ = _live(_short_reply(words, tokens))
        (row,) = at.session_state["forecast_audit"]
        assert row["tokens_out"] == tokens
        assert row["requires_review"] is short
        caution = [v for v in _run_markdown(at) if "Human review" in v]
        assert caution == ([SHORT_PAGE] if short else [])

    def test_the_stored_worked_example_is_as_today(self, base_run):
        from src.step4_output_writer import check_requires_review, word_count
        from streamlit_app.lib.example_run import EXAMPLE
        # 481 words, well over the floor; with no data flags it needs no
        # review, as with its 612 output tokens before
        assert word_count(EXAMPLE["commentary"]) == 481
        assert base_run["flags"] == []
        assert check_requires_review(base_run["flags"], "end_turn", EXAMPLE["commentary"],
                                     has_commentary=True) is False

    def test_the_stored_worked_example_on_the_page(self):
        at = _app().run()
        assert not at.exception
        assert not any("Human review" in m.value or "nusually short" in m.value
                       for m in at.tabs[0].markdown)


# =============================================================================
# 9g.3: the words that were no longer true
# =============================================================================

def _prose(path):
    """A page's or README's words with adjacent string literals joined and
    whitespace collapsed, so a phrase split across source lines is found."""
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"[\"']\s*\n\s*[\"']", "", text)
    return " ".join(text.split()).lower()


class Test9gWords:
    def test_no_page_or_readme_says_it_does_not_check_the_numbers(self):
        places = [ROOT / "README.md"] + sorted(APP_DIR.rglob("*.py"))
        found = [path.relative_to(ROOT).as_posix() for path in places
                 if "does not check the numbers" in _prose(path)]
        assert found == []
        home = _prose(APP_DIR / "Home.py")
        assert ("a figure check flags any number or direction word in its wording "
                "that the figures do not support. it never blocks, and signing "
                "acknowledges every flag.") in home

    def test_the_readme_says_the_floor_in_words(self):
        from src.step4_output_writer import LOW_WORD_FLOOR
        said = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
        assert ("returns an unusually short response (under {} words), the audit log "
                "sets `requires_review` to `true`".format(LOW_WORD_FLOOR)) in said


# =============================================================================
# 9h.1: claims from the measured run, never typed by hand
# =============================================================================

# The owner's live check, as the verdict's section 2 table gives it: since
# Step 10e, the Step 10 check of 13 December 2026, the slots call
LIVE_CHECK = {"date": "13 December 2026", "model": "claude-sonnet-5-5",
              "input_tokens": 5260, "output_tokens": 1279, "seconds": 10.4}
LIVE_SENTENCE = ("On the sample, a run on 13 December 2026 used 5,260 input and "
                 "1,279 output tokens (thinking included), about 2.3 US cents at "
                 "claude-sonnet-5-5's rates, and the model took 10.4 seconds.")
# A cost or time figure: US cents, a sub-unit amount of money, or seconds
COST_OR_TIME = re.compile(r"US cents|\d\s*cents?\b|(?:EUR|USD|US\$|\$|\u20ac)\s?0\.\d|"
                          r"\d+(?:\.\d+)?\s*seconds?\b", re.IGNORECASE)


def _rebuilt(entry, what="a run"):
    """The cost and time sentence, rebuilt here from a live check's entry and
    config.py's rates: the cents exact in Decimal, rounded half up to one
    decimal place; the seconds as measured, to one decimal place."""
    from decimal import ROUND_HALF_UP, Decimal
    from config import MODEL_RATES_USD_PER_MTOK
    rate_in, rate_out = MODEL_RATES_USD_PER_MTOK[entry["model"]]
    cents = ((Decimal(entry["input_tokens"]) * Decimal(str(rate_in))
              + Decimal(entry["output_tokens"]) * Decimal(str(rate_out)))
             / Decimal(10000)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return ("On the sample, {} on {} used {:,} input and {:,} output tokens "
            "(thinking included), about {} US cents at {}'s rates, and the model "
            "took {:.1f} seconds.".format(what, entry["date"], entry["input_tokens"],
                                          entry["output_tokens"], cents, entry["model"],
                                          entry["seconds"]))


def _source(path):
    """A page's or README's text with adjacent string literals joined and
    whitespace collapsed, case kept."""
    text = re.sub(r"[\"']\s*\n\s*[\"']", "", path.read_text(encoding="utf-8"))
    return " ".join(text.split())


def _no_other_cost_or_time_figure(built, rendered):
    """Every page's source and the README hold no cost or time figure but the
    built sentences (lib/cost.py is the builder itself), and neither does
    the rendered text given."""
    # The scan finds the kinds of line Step 9 typed by hand
    for typed in ("costs about 1.9 US cents", "costs about 2 US cents",
                  "Approximately EUR 0.02.", "Under 15 seconds."):
        assert COST_OR_TIME.search(typed), typed
    places = [ROOT / "README.md"] + [path for path in sorted(APP_DIR.rglob("*.py"))
                                     if path != APP_DIR / "lib" / "cost.py"]
    found = {}
    for path in places:
        said = _source(path)
        if path.name == "README.md":
            # A README is static, so a built sentence there is text (P1's test
            # holds it to the sentence built now). A page builds its sentence,
            # so a copy typed on a page is found.
            for sentence in built:
                said = said.replace(sentence, "")
        hits = COST_OR_TIME.findall(said)
        if hits:
            found[path.relative_to(ROOT).as_posix()] = hits
    assert found == {}
    for value in rendered:
        for sentence in built:
            value = value.replace(sentence, "")
        assert not COST_OR_TIME.search(value), value


def _home_markdown():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP_DIR / "Home.py"), default_timeout=180).run()
    assert not at.exception
    return [m.value for m in at.markdown]


class Test9hClaimsFromTheMeasuredRun:
    def test_live_check_is_the_measured_run(self):
        import config
        assert config.LIVE_CHECK == LIVE_CHECK

    def test_the_sentence_is_rebuilt_from_live_check_and_the_rates(self):
        import config
        from streamlit_app.lib.cost import live_check_cents, live_check_sentence
        assert str(live_check_cents(config.LIVE_CHECK)) == "2.3"
        assert live_check_sentence(config.LIVE_CHECK) == _rebuilt(config.LIVE_CHECK)
        assert _rebuilt(config.LIVE_CHECK) == LIVE_SENTENCE

    def test_the_cents_round_half_up_at_one_place(self):
        """The rule in all five apps: the cents exact in Decimal, then half up
        to one decimal place. 1,250 input tokens at USD 2 per million are
        exactly 0.25 US cents: half up gives 0.3, half to even would give 0.2."""
        from decimal import Decimal
        import config
        from streamlit_app.lib.cost import live_check_cents, live_check_sentence
        half = dict(config.LIVE_CHECK, input_tokens=1250, output_tokens=0)
        assert live_check_cents(half) == Decimal("0.3")
        assert live_check_cents(dict(half, input_tokens=1249)) == Decimal("0.2")
        assert "about 0.3 US cents" in live_check_sentence(half)
        assert live_check_sentence(half) == _rebuilt(half)

    def test_the_home_page_gives_the_built_sentence(self):
        import config
        shown = [v for v in _home_markdown() if _rebuilt(config.LIVE_CHECK) in v]
        assert shown == ["What it costs. Each run makes one call to Claude Sonnet to "
                         "narrate the forecast. " + _rebuilt(config.LIVE_CHECK)]

    def test_no_other_cost_or_time_figure_on_a_page_or_in_the_readme(self):
        import config
        _no_other_cost_or_time_figure([_rebuilt(config.LIVE_CHECK)], _home_markdown())
        home = _source(APP_DIR / "Home.py")
        assert "1.4 US cents" not in home and "three US dollars" not in home


# =============================================================================
# 9h.2: figures as the prompt writes them
# =============================================================================

# The live commentary's sentence (P2.jsonl, 7 December 2026), exactly
LIVE_ROUNDING_SENTENCE = ("revenue is at its lowest of the period (EUR 1,207,906, "
                          "seasonal index 0.894)")


class Test9hFiguresAsThePromptWritesThem:
    def test_the_live_sentence_gives_no_flag(self, base_run):
        assert _flags_of(LIVE_ROUNDING_SENTENCE, base_run) == []

    def test_august_revenue_is_at_an_exact_half(self, base_run):
        from decimal import Decimal
        from src.checks import MONEY, check_text
        from src.step3_ai_engine import build_prompt
        revenue = base_run["pnl"].set_index("line").loc["Revenue"]
        assert float(revenue["2026-08"]) == 1207906.5
        # The prompt writes it half to even; the check would round it half up
        _, prompt = build_prompt(base_run["full"], base_run["pnl"], base_run["detail"],
                                 base_run["drivers"], base_run["last"],
                                 base_run["periods"], base_run["flags"])
        assert re.search(r"(?<![\d,.])1,207,906(?![\d,.])", prompt)
        assert "1,207,907" not in prompt
        run = _run_figures(base_run)
        values = {f.value for f in run.figures if f.name == "Revenue" and f.unit == MONEY}
        assert {Decimal("1207906.5"), Decimal("1207906")} <= values
        # Without the prompt's value the sentence is flagged, as it was live
        kept = [f for f in run.figures if f.value != Decimal("1207906")]
        assert [(f.text, f.figure) for f in check_text(
            LIVE_ROUNDING_SENTENCE, kept, currency=run.currency, labels=run.labels)] == [
            ("EUR 1,207,906", "Revenue")]

    def test_only_an_exact_half_adds_a_figure(self):
        from decimal import Decimal
        from src.checks import COUNT, MONEY, PERCENT
        from src.figures import PROMPT_MONEY_FORMAT, _values
        assert PROMPT_MONEY_FORMAT == ".0f"
        assert _values(1207906.5, MONEY, 2) == (Decimal("1207906.5"), Decimal("1207906"))
        assert _values(-1207906.5, MONEY, 2) == (Decimal("-1207906.5"), Decimal("-1207906"))
        # Half to even and half up agree here, so nothing is added
        assert _values(1207907.5, MONEY, 2) == (Decimal("1207907.5"),)
        assert _values(1207906.4, MONEY, 2) == (Decimal("1207906.4"),)
        assert _values(1207906, MONEY, 2) == (Decimal("1207906"),)
        # Only money: a percentage or a count is registered as before
        assert _values(12.5, PERCENT, 1) == (Decimal("12.5"),)
        assert _values(0.5, COUNT, 3) == (Decimal("0.5"),)

    def test_the_stored_examples_flags_do_not_change(self, base_run):
        from streamlit_app.lib.example_run import EXAMPLE
        assert _flags_of(EXAMPLE["commentary"], base_run) == EXAMPLE_FLAGS
