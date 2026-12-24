"""How often does the model skip the tools on its very first call?

Sends only the first model call (system prompt + question + tool schemas) many times, in a
shuffled order, and counts what comes back. No Sentry needed: the spans are no-ops without init.

    set "TRIALS=20"
    python first_call_check.py
"""
import collections, json, os, random, time
from agent import SYSTEM
from llm import chat
from main import QUESTIONS
from tools import TOOL_SCHEMAS, search_notes

TRIALS = int(os.getenv("TRIALS", "20"))
os.environ.setdefault("TOOLS_MODE", "fixed")  # only used below to test whether a query would match anything


def main():
    jobs = [(p, q) for p in SYSTEM for q in QUESTIONS] * TRIALS
    random.Random(7).shuffle(jobs)
    counts = collections.defaultdict(collections.Counter)
    for n, (prompt, question) in enumerate(jobs, 1):
        started = time.perf_counter()
        msg, tin, tout = chat([{"role": "system", "content": SYSTEM[prompt]},
                               {"role": "user", "content": question}], TOOL_SCHEMAS)
        calls = msg.get("tool_calls") or []
        if not calls:
            outcome, detail = "no_tool_call", (msg.get("content") or "")[:60]
        else:
            fn = calls[0].get("function") or {}
            name, args = fn.get("name"), fn.get("arguments") or {}
            detail = json.dumps(args)
            if name != "search_notes":
                outcome = f"called_{name}"
            elif search_notes(str(args.get("query", "")) or "?") == "no matches":
                outcome = "search_no_match"
            else:
                outcome = "search_hit"
        counts[(prompt, question)][outcome] += 1
        print(f"{n:3d} {prompt:5s} | {question[:28]:28s} | {outcome:15s} | in={tin} out={tout} "
              f"{time.perf_counter() - started:4.1f}s | {detail}", flush=True)
    print("\nsummary (out of %d each)" % TRIALS)
    for (prompt, question), c in sorted(counts.items()):
        print(f"{prompt:5s} | {question[:28]:28s} | " + ", ".join(f"{k}={v}" for k, v in sorted(c.items())))


if __name__ == "__main__":
    main()
