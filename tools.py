import glob, json, os, re, sentry_sdk
from config import is_fixed, set_content, word_search

NOTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notes")  # independent of the cwd

def _note_paths():
    return sorted(glob.glob(os.path.join(glob.escape(NOTES), "*.md")))

def _read_lines(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read().splitlines()

def list_notes():
    return "\n".join(sorted(os.path.basename(p) for p in _note_paths()))

def search_notes(query):
    if not str(query).strip():
        raise ValueError("query must not be empty")
    needle = str(query).lower()
    hits = []
    if word_search():
        # v3: the model often searches for a phrase that appears nowhere ("database password rotation").
        # Score each line by how many of the query's words it contains and keep the best ones.
        words = set(re.findall(r"[a-z0-9]{3,}", needle)) or {needle.strip()}
        scored = []
        for p in _note_paths():
            for n, line in enumerate(_read_lines(p), 1):
                low = line.lower()
                score = sum(w in low for w in words)
                if score * 2 >= len(words):  # at least half of the words
                    scored.append((-score, os.path.basename(p), n, line))
        hits = [(f, n, l) for _, f, n, l in sorted(scored)]
    else:
        for p in _note_paths():
            for n, line in enumerate(_read_lines(p), 1):
                if needle in line.lower():
                    hits.append((os.path.basename(p), n, line))
    if is_fixed():  # fix: return snippets with line numbers, capped
        return "\n".join(f"{f}:{n}: {l[:160]}" for f, n, l in hits[:5]) or "no matches"
    return "\n".join(sorted({f for f, _, _ in hits})) or "no matches"  # naive: names only

def read_note(name, start=1, end=None):
    base = os.path.basename(name)  # no path traversal
    path = os.path.join(NOTES, base)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"note not found: {base}")  # message without the local path
    lines = _read_lines(path)
    if is_fixed():  # fix: cap at 40 lines per call
        start = max(1, int(start or 1))
        end = min(int(end or start + 39), start + 39)
        chunk = lines[start - 1:end]
        if not chunk:
            return f"(no lines in range {start}-{end}; this note has {len(lines)} lines)"
        return "\n".join(chunk)
    return "\n".join(lines)  # naive: whole file (range ignored on purpose)

REGISTRY = {"list_notes": list_notes, "search_notes": search_notes, "read_note": read_note}

TOOL_SCHEMAS = [
    {"type": "function", "function": {"name": "list_notes", "description": "List note file names",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "search_notes",
        "description": "Case-insensitive keyword search across notes",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}},
                       "required": ["query"]}}},
    {"type": "function", "function": {"name": "read_note", "description": "Read a note file",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string"}, "start": {"type": "integer"}, "end": {"type": "integer"}},
            "required": ["name"]}}},
]

def execute_tool(name, args, cache):
    """Run one tool inside a gen_ai.execute_tool span.
    cache: {(name, args_json): {"out": str, "n": times called}} for this question."""
    with sentry_sdk.start_span(op="gen_ai.execute_tool", name=f"execute_tool {name}") as span:
        span.set_data("gen_ai.operation.name", "execute_tool")
        span.set_data("gen_ai.agent.name", "NotesDetective")
        span.set_data("gen_ai.tool.name", name)
        set_content(span, "gen_ai.tool.call.arguments", json.dumps(args))
        key = (name, json.dumps(args, sort_keys=True))
        dup = key in cache
        span.set_data("tool.duplicate", dup)  # recorded in both modes, so naive repeats are countable
        if dup:
            cache[key]["n"] += 1
        if is_fixed() and dup:  # fix: dedupe identical calls
            span.set_data("tool.cache_hit", True)
            out = "(duplicate call; same result as before) " + cache[key]["out"][:200]
        else:
            span.set_data("tool.cache_hit", False)
            try:
                fn = REGISTRY.get(name)
                if fn is None:
                    raise ValueError(f"unknown tool: {name}")
                out = str(fn(**args))
            except Exception as e:  # bad tool name/args from the model
                span.set_status("internal_error")
                span.set_data("error.type", type(e).__name__)
                span.set_data("tool.error", f"{type(e).__name__}: {e}")
                sentry_sdk.capture_exception(e)
                out = f"ERROR: {type(e).__name__}: {e}"
            if not dup:
                cache[key] = {"out": out, "n": 1}
        set_content(span, "gen_ai.tool.call.result", out[:2000])
        span.set_data("tool.output_chars", len(out))
        return out
