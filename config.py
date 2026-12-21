"""Shared settings. Every module reads the agent mode and the trace-content switch from here."""
import os

VALID_MODES = ("naive", "fixed")


def get_mode():
    """The one place that decides the mode: strip + lower, empty -> naive, unknown -> error."""
    raw = os.getenv("AGENT_MODE", "")
    mode = raw.strip().lower() or "naive"  # cmd `set X=y &` leaves a trailing space
    if mode not in VALID_MODES:
        raise ValueError(f"AGENT_MODE must be one of {list(VALID_MODES)}, got {raw!r}")
    return mode


def is_fixed():
    return get_mode() == "fixed"


def trace_content():
    """TRACE_CONTENT=0 keeps prompts, note text and tool results out of the spans."""
    return os.getenv("TRACE_CONTENT", "1").strip().lower() not in ("0", "false", "no", "off")


def set_content(span, key, value):
    """span.set_data for fields that can carry note text; skipped when TRACE_CONTENT is off."""
    if trace_content():
        span.set_data(key, value)
