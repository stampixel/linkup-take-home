"""Effort levels, list prices and environment loading.

Every number here comes from the design (docs/superpowers/specs/2026-12-20-linkup-agent-design.md, section 3)
or from the vendors' published price lists on 20 December 2026.
"""

from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-5"


@dataclass(frozen=True)
class Features:
    """Switches for the benchmark's feature-off runs. All on is the normal agent."""
    checks: bool = True    # stale and conflict checks: evidence against a value, "former" and future wording, departure searches
    official: bool = True  # official sources: domain-limited searches and the official flag on evidence
    packing: bool = True   # many questions in one search ("Run separate web searches for: a; b")
    best_guess: bool = True   # version 2: the best-supported value, marked low, where nothing is confirmed
    whole_lists: bool = True  # version 2: read a list whole from its official page


@dataclass(frozen=True)
class Effort:
    name: str
    cost_cap: float  # dollars, list price, model cost included
    time_cap: float  # seconds
    rounds: int  # search rounds, first round included
    searches: int
    fetches: int
    first_round_searches: int  # low keeps one search back for follow-up
    planner: str  # model that plans and chooses follow-ups
    worker: str  # model that extracts evidence and writes the text
    answer_reserve: float  # dollars always held back for the final text
    deep: int = 0  # Linkup deep searches allowed ($0.05 each)
    workers: bool = False  # split follow-up across parallel workers by row
    checker: bool = False  # run a checker round that tries to disprove answers


EFFORTS: dict[str, Effort] = {
    "low": Effort("low", 0.025, 45, 2, 3, 2, 2, HAIKU, HAIKU, 0.002),
    "medium": Effort("medium", 0.10, 120, 4, 10, 8, 4, SONNET, HAIKU, 0.002),
    "high": Effort("high", 0.50, 300, 8, 30, 25, 6, SONNET, HAIKU, 0.004, deep=2, workers=True, checker=True),
}

# Linkup list prices, dollars per call.
SEARCH_PRICE = {"flash": 0.005, "fast": 0.005, "standard": 0.005, "deep": 0.05}
SEARCH_ANSWER_SURCHARGE = 0.001  # outputType sourcedAnswer or structured
FETCH_PRICE = {(False, False): 0.001, (False, True): 0.005, (True, False): 0.005, (True, True): 0.01}  # (pro, renderJs)
FETCH_SCHEMA_SURCHARGE = 0.001

# Claude list prices, dollars per million tokens: (input, output, cache read).
MODEL_PRICES = {
    HAIKU: (0.10, 0.50, 0.01),
    SONNET: (2.00, 10.00, 0.10),
}
HAIKU_LONG_PROMPT = 100_000  # prompts above this many tokens pay the long rate
HAIKU_LONG_PRICES = (0.50, 2.50, 0.05)

ANTHROPIC_BASE_URL = "https://api.anthropic.com"


def load_env(path: str | os.PathLike = ".env") -> None:
    """Read KEY=VALUE lines into os.environ, never overwriting what is already set."""
    file = pathlib.Path(path)
    if not file.is_file():
        return
    for line in file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
