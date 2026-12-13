# ================================================================
# config.py: Layer 1: All configuration for Project 2
# ================================================================

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")

# The model block (Step 9a). The only file that names a model. A request with
# no thinking field runs with adaptive thinking on this model, and MAX_TOKENS
# covers the thinking and the text together. EFFORT is sent as
# output_config={"effort": EFFORT}; no sampling parameter is ever sent.
MODEL      = "claude-sonnet-5-5"
EFFORT     = "medium"
MAX_TOKENS = 16000

# USD per million tokens, (input, output), per model, read on 6 December 2026
# from Anthropic's pricing page. A live run is costed at the rates of the model
# that served it; the worked example at the rates of the model that wrote it.
MODEL_RATES_USD_PER_MTOK = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-4-6": (3.00, 15.00),
}
ASSUMED_USD_PER_EUR = 1.08

# The owner's live check (Steps 9h and 10e): what one run on the sample
# measured on 13 December 2026 (the base commentary in slots mode, the
# default since Step 10e), served by claude-sonnet-5-5 at effort medium,
# from the live check's results file. The output tokens include the
# thinking. Every cost or time sentence on a page is built from it and the
# rates above (streamlit_app/lib/cost.py); none is typed by hand.
LIVE_CHECK = {
    "date": "13 December 2026",
    "model": "claude-sonnet-5-5",
    "input_tokens": 5260,
    "output_tokens": 1279,
    "seconds": 10.4,
}

CURRENCY_CODE   = "EUR"
CURRENCY_SYMBOL = "€"

BASE_DIR   = Path(__file__).parent
DATA_DIR   = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"

ACTUALS_FILE = DATA_DIR / "actuals_ytd.csv"
DRIVER_FILE  = DATA_DIR / "driver_table.csv"
AUDIT_LOG    = OUTPUT_DIR / "audit_log.jsonl"

DEFAULT_ENTITY    = "Valencia Operations"
FORECAST_HORIZON = 6    # months to forecast forward

VALID_DRIVER_TYPES = [
    "seasonal_yoy",      # Revenue: annual YoY growth spread by derived seasonality
    "margin_pct",        # COGS: percentage of revenue
    "headcount_driven",  # Personnel: (existing + hires - attrition) x cost per head
    "cac_driven",        # Marketing: (new customers x CAC) + fixed campaign
    "growth_pct",        # R&D: month-on-month growth
    "fixed",             # IT: constant value
    "fixed_growth",      # retained for backward compatibility
]

# Input file paths for the richer driver model
OPERATIONAL_FILE = DATA_DIR / "operational_actuals.csv"
HEADCOUNT_FILE   = DATA_DIR / "headcount_schedule.csv"
CUSTOMER_FILE    = DATA_DIR / "customer_targets.csv"

# The prompt's sensitivity block (Step 10a): the forecast engine reruns the
# forecast with one driver moved and the rest held. The two steps are fixed:
# revenue growth plus and minus 2 points, and COGS as a share of revenue plus
# and minus 1 point.
SENSITIVITY_GROWTH_STEP = 0.02
SENSITIVITY_COGS_STEP   = 0.01

# How the prompt gives the numbers (Step 10b, the slot pilot): "slots", the
# default since Step 10e, gives each number as a key with its value, the
# model writes the key, and Python fills in the value; "figures" gives each
# number written out. Both call paths (main.py and the Forecast page) read it
# at the call.
NUMBERS_MODE = "slots"

# Validation thresholds for output sanity checks
MAX_COGS_MARGIN  = 1.0          # COGS cannot exceed 100% of Revenue
MAX_REVENUE      = 10_000_000   # flag if any single month exceeds this

# P&L structure — which line items are revenue, COGS, and operating expenses
REVENUE_ITEMS = ["Revenue"]
COGS_ITEMS    = ["COGS"]
OPEX_ITEMS    = ["Personnel Cost", "Marketing Spend", "IT Infrastructure", "R&D Expense"]
