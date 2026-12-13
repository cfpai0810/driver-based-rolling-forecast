# =============================================================================
# src/slots.py: the numbers in the prompt, written out or as slots (Step 10b)
# =============================================================================
# The slot pilot. config.NUMBERS_MODE is "slots" (the default since Step 10e)
# or "figures".
#
# The prompt (src/step3_ai_engine.py) is built once, as lines whose numbers
# are each a Num: a key, short and regular ("revenue.h2"), and the number as
# the prompt writes it. In "figures" mode a line shows each number. In
# "slots" mode it shows each number's key in braces, and every key is listed
# once, one per line, with its value: "{revenue.h2} = EUR 8,490,872". So the
# keys are a closed list built from exactly the numbers the figures prompt
# gives, and every key resolves.
#
# The model writes each number as its key. fill() puts each known key's value
# in its place, exactly as the prompt writes it. A slot that names no key is
# never filled or guessed: the text shows "[unknown figure: KEY]" and the
# figure box says "The model named a figure that does not exist: KEY."
# Braces that are not a slot (a lone "{", say) are left as written.
#
# The figure check then reads the filled text (src/figures.py check_filled):
# the filled values are right by construction, so the numeric check skips
# them; direction words are still read, and a number the model typed outside
# a slot is checked as in "figures" mode. A filled value with a sign, a digit
# or a letter typed against it ("-{ebit.h2}") is not skipped: the check reads
# it with what was typed, as typed.
# =============================================================================

from __future__ import annotations

import re
from dataclasses import dataclass

from config import CURRENCY_CODE
from src.checks import Flag

MODES = ("figures", "slots")

# The system prompt's sentence in "slots" mode, word for word (the brief)
SLOTS_RULE = ("Write every number as its key in braces, exactly as listed, for "
              "example {revenue.h2}. Never type a digit yourself, except in a "
              "date or a period name. Python fills in each value.")

# The fixed line the page shows under a filled text
FILLED_LINE = ("In this text, every number in a slot was filled in by Python "
               "from its own figures.")

UNKNOWN_KIND = "slot"
UNKNOWN_MARKER = "[unknown figure: {}]"
UNKNOWN_REASON = "The model named a figure that does not exist: {}."

# A slot: braces round one or more characters on one line, none a brace
SLOT = re.compile(r"\{([^{}\n]+)\}")


def numbers_mode() -> str:
    """config.NUMBERS_MODE, read at the call, so both call paths honour it."""
    import config
    mode = getattr(config, "NUMBERS_MODE", "slots")
    if mode not in MODES:
        raise ValueError("config.NUMBERS_MODE must be 'figures' or 'slots', "
                         "not {!r}.".format(mode))
    return mode


# -- The prompt's numbers ---------------------------------------------------

@dataclass(frozen=True)
class Num:
    """One number in the prompt: its key, the number as the figures prompt
    writes it (padding included, for a table), and whether it is money, which
    its slot value writes with the currency code. A silent Num is one the
    figures prompt writes once for several (a margin that is the same "each
    month"): it shows nothing there, and has a key of its own in slots."""
    key: str
    shown: str
    money: bool = False
    silent: bool = False
    slot: str = None

    @property
    def value(self) -> str:
        """The slot's value: the number as the prompt writes it, money with
        the currency code before it. slot, where given, is the form the
        prompt writes the same figure in elsewhere ("15%" for a note's
        "15.0%"), so one figure has one value."""
        if self.slot is not None:
            return self.slot
        number = self.shown.strip()
        prefix = CURRENCY_CODE + " "
        if self.money and not number.startswith(prefix):
            return prefix + number
        return number


@dataclass
class Line:
    """One prompt line: text and Nums, in order. In "slots" mode a table line
    gives only its label, if any, and the definitions of its keys; any other
    line gives its text with each key in braces, then those definitions."""
    parts: list
    table: bool = False
    label: str = None


def key_period(period: str) -> str:
    """A period's part of a key: "2026-07" is "2026_07"."""
    return period.replace("-", "_")


def render(lines, mode):
    """The lines as the prompt gives them, and {key: value} for every Num
    met, in order. In "slots" mode each key is defined once, where it is first
    met, with "{key} = value" on a line of its own."""
    table = {}
    out = []
    for line in lines:
        if isinstance(line, str):
            out.append(line)
            continue
        new = []
        for part in line.parts:
            if isinstance(part, Num):
                if part.key in table and table[part.key] != part.value:
                    raise ValueError("Key {} has two values: {} and {}.".format(
                        part.key, table[part.key], part.value))
                if part.key not in table:
                    table[part.key] = part.value
                    new.append(part)
        if mode == "figures":
            out.append("".join(
                ("" if p.silent else p.shown) if isinstance(p, Num) else p
                for p in line.parts))
            continue
        if line.table:
            if line.label is not None:
                out.append(line.label)
        else:
            out.append("".join("{" + p.key + "}" if isinstance(p, Num) else p
                               for p in line.parts))
        out.extend("  {{{}}} = {}".format(p.key, p.value) for p in new)
    return "\n".join(out), table


# -- Filling a reply's slots --------------------------------------------------

@dataclass(frozen=True)
class Filled:
    """A reply with its slots filled: the text shown, where each filled value
    sits in it, and the keys used and unknown, each once, in order."""
    slotted: str
    text: str
    spans: tuple
    used: tuple
    unknown: tuple

    def record(self) -> dict:
        """What the audit line and the live check keep for a slotted reply."""
        from src import lineage
        return {"numbers_mode": "slots",
                "slotted_text": self.slotted,
                "slotted_text_sha256": lineage.text_sha256(self.slotted),
                "filled_text": self.text,
                "filled_text_sha256": lineage.text_sha256(self.text),
                "slots_used": list(self.used),
                "slots_unknown": list(self.unknown)}


def fill(slotted: str, table: dict) -> Filled:
    """Each known slot becomes its value, exactly as the prompt writes it; an
    unknown one becomes "[unknown figure: KEY]"; anything else is left as
    written."""
    out, spans, used, unknown = [], [], [], []
    at = length = 0
    for m in SLOT.finditer(slotted):
        before = slotted[at:m.start()]
        out.append(before)
        length += len(before)
        key = m.group(1)
        if key in table:
            value = table[key]
            spans.append((length, length + len(value)))
            if key not in used:
                used.append(key)
        else:
            value = UNKNOWN_MARKER.format(key)
            if key not in unknown:
                unknown.append(key)
        out.append(value)
        length += len(value)
        at = m.end()
    out.append(slotted[at:])
    return Filled(slotted, "".join(out), tuple(spans), tuple(used),
                  tuple(unknown))


def unknown_flags(filled: Filled) -> list:
    """One flag per unknown slot, for the figure box, the audit line and the
    sign-off record: "The model named a figure that does not exist: KEY."."""
    return [Flag(UNKNOWN_KIND, UNKNOWN_MARKER.format(key), None,
                 UNKNOWN_REASON.format(key)) for key in filled.unknown]


# What joins a filled value to what the model typed against it: a letter, a
# digit, a point or a sign just before it, a letter, a digit or a hyphen just
# after it. The check reads a label the same way, never one that touches a
# letter, a digit or a hyphen.
_JOINED_BEFORE = re.compile(r"[\w.+\-\u2212]")
_JOINED_AFTER = re.compile(r"[\w\-]")


def _stands_apart(text: str, start: int, end: int) -> bool:
    """Whether the filled value at text[start:end] has nothing typed against it."""
    before = text[start - 1] if start else " "
    after = text[end] if end < len(text) else " "
    return not (_JOINED_BEFORE.fullmatch(before) or _JOINED_AFTER.fullmatch(after))


def blank_filled(filled: Filled) -> str:
    """The filled text with each filled value that stands apart blanked to
    spaces, so the numeric check skips exactly those values and nothing else:
    every word, and every number typed outside a slot, is where it was. A
    value with a sign, a digit or a letter typed against it is left as
    filled, and the check reads it with what was typed, as typed:
    "-{ebit.h2}" is read as "-EUR 542,191"."""
    chars = list(filled.text)
    for start, end in filled.spans:
        if _stands_apart(filled.text, start, end):
            chars[start:end] = " " * (end - start)
    return "".join(chars)


# -- Digits typed outside a slot (the live check's count) -------------------

_MONTH_NAMES = ("January|February|March|April|May|June|July|August|September|"
                "October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|"
                "Sep|Oct|Nov|Dec")
_DAY = r"(?:[1-9]|[12]\d|3[01])"
# A date or a period name: a month (2026-07), a year, a quarter or a half
# (Q3, H2), a trailing 12 months ("12 month", "12 months", "12-month"; the
# number 12 only, Step 10e), a financial year (FY2026), a day beside a month
# name
_DATES = re.compile(
    r"(?<![\w.])(?:19|20)\d{2}-\d{2}(?:-\d{2})?(?![\w.])"
    r"|(?<![\w.])(?:19|20)\d{2}(?![\w.])"
    r"|(?<![\w])[QH][1-4](?![\w])"
    r"|(?<![\w.,])12(?:\s+|-)[Mm]onths?(?![A-Za-z])"
    r"|(?<![\w])FY\s?(?:19|20)?\d{2}(?![\w])"
    rf"|(?<![\w]){_DAY}\s+(?:{_MONTH_NAMES})(?![A-Za-z])"
    rf"|(?<![A-Za-z])(?:{_MONTH_NAMES})\.?\s+{_DAY}(?![\w])")


def digits_outside_slots(slotted: str) -> int:
    """The digits the model typed outside a slot, leaving out those in a date
    or a period name, which the slots prompt allows."""
    rest = SLOT.sub(" ", slotted)
    rest = _DATES.sub(" ", rest)
    return sum(ch.isdigit() for ch in rest)
