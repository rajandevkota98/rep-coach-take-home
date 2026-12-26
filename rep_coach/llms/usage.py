"""Counts the API calls and tokens of this run, and what they cost."""

from threading import Lock

from rep_coach.constant import DOLLARS_PER_INPUT_TOKEN, DOLLARS_PER_OUTPUT_TOKEN

USAGE = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
USAGE_LOCK = Lock()


def count_usage(tokens_in, tokens_out):
    """Add one API call to the running total."""
    with USAGE_LOCK:
        USAGE["calls"] += 1
        USAGE["input_tokens"] += tokens_in
        USAGE["output_tokens"] += tokens_out


def cost_line():
    """How many API calls and tokens this run used, and the price."""
    tokens_in, tokens_out = USAGE["input_tokens"], USAGE["output_tokens"]
    cost = tokens_in * DOLLARS_PER_INPUT_TOKEN + tokens_out * DOLLARS_PER_OUTPUT_TOKEN
    return f"API calls {USAGE['calls']}, tokens in {tokens_in}, out {tokens_out}, ${cost:.2f}"
