# =============================================================================
# src/slots.py: the numbers in the prompt, each with its key (Step 10a)
# =============================================================================
# The prompt (src/step3_ai_engine.py) is built once, as lines whose numbers
# are each a Num: a key, short and regular ("revenue.h2"), and the number as
# the prompt writes it. render() writes the lines, and lists every key once
# with its value: the numbers the prompt gives are a closed list, which the
# tests read the new figures from, and one figure has one value (a key met
# with two values is an error). The slot pilot (Step 10b) writes the keys.
# =============================================================================

from __future__ import annotations

from dataclasses import dataclass

from config import CURRENCY_CODE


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
    """One prompt line: text and Nums, in order. A table line (a row of the
    P&L, say) is marked as one, with its label."""
    parts: list
    table: bool = False
    label: str = None


def key_period(period: str) -> str:
    """A period's part of a key: "2026-07" is "2026_07"."""
    return period.replace("-", "_")


def render(lines):
    """The lines as the prompt gives them, and {key: value} for every Num
    met, in order, each key once."""
    table = {}
    out = []
    for line in lines:
        if isinstance(line, str):
            out.append(line)
            continue
        for part in line.parts:
            if isinstance(part, Num):
                if part.key in table and table[part.key] != part.value:
                    raise ValueError("Key {} has two values: {} and {}.".format(
                        part.key, table[part.key], part.value))
                table.setdefault(part.key, part.value)
        out.append("".join(
            ("" if p.silent else p.shown) if isinstance(p, Num) else p
            for p in line.parts))
    return "\n".join(out), table
