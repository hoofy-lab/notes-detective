"""Shared settings. Every module reads the agent mode and the trace-content switch from here."""
import os

VALID_MODES = ("naive", "fixed", "v3")
HALVES = ("naive", "fixed")
# v3 = the original prompt + the fixed tools + two changes that came out of the traces:
# word-overlap search (SEARCH_MODE=words) and a loop that will not accept an answer before any tool call.


def get_mode():
    """The one place that decides the mode: strip + lower, empty -> naive, unknown -> error."""
    raw = os.getenv("AGENT_MODE", "")
    mode = raw.strip().lower() or "naive"  # cmd `set X=y &` leaves a trailing space
    if mode not in VALID_MODES:
        raise ValueError(f"AGENT_MODE must be one of {list(VALID_MODES)}, got {raw!r}")
    return mode


def _part(name):
    """PROMPT_MODE / TOOLS_MODE override one half of AGENT_MODE; unset -> follow AGENT_MODE."""
    raw = os.getenv(name, "")
    default = get_mode()
    if default == "v3":
        default = "naive" if name == "PROMPT_MODE" else "fixed"
    value = raw.strip().lower() or default
    if value not in HALVES:
        raise ValueError(f"{name} must be one of {list(HALVES)}, got {raw!r}")
    return value


def prompt_mode():
    return _part("PROMPT_MODE")


def tools_mode():
    return _part("TOOLS_MODE")


def run_label():
    """Sentry environment name: 'naive', 'fixed', or e.g. 'fixed-prompt-naive-tools' for a mixed run."""
    p, t = prompt_mode(), tools_mode()
    if get_mode() == "v3":
        return "v3"
    return p if p == t else f"{p}-prompt-{t}-tools"


def _flag(name):
    raw = os.getenv(name, "").strip().lower()
    return raw in ("1", "true", "yes", "on") if raw else get_mode() == "v3"


def word_search():
    """SEARCH_WORDS=1 (default in v3): rank lines by how many query words they contain."""
    return _flag("SEARCH_WORDS")


def require_tool():
    """REQUIRE_TOOL=1 (default in v3): an answer before any tool call is sent back once."""
    return _flag("REQUIRE_TOOL")


def is_fixed():
    """Tool behaviour (snippets, 40-line reads, duplicate notice) follows the tools half."""
    return tools_mode() == "fixed"


def trace_content():
    """TRACE_CONTENT=0 keeps prompts, note text and tool results out of the spans."""
    return os.getenv("TRACE_CONTENT", "1").strip().lower() not in ("0", "false", "no", "off")


def set_content(span, key, value):
    """span.set_data for fields that can carry note text; skipped when TRACE_CONTENT is off."""
    if trace_content():
        span.set_data(key, value)
