import os, sys, time, sentry_sdk
from config import get_mode, run_label, trace_content
from agent import run, FAILED_PREFIX, LAST_STATS

QUESTIONS = [
    "When is the Heron project launch?",
    "How often does the staging database password rotate?",
    "When does the on-call handoff happen?",
]
RUNS = int(os.getenv("RUNS", "3"))
PRINT_STATS = os.getenv("PRINT_STATS", "").strip() == "1"  # one extra line per question, for runs without Sentry


def _strip_paths(event, hint):
    """before_send: replace absolute file paths in stack frames with relative ones."""
    try:
        for v in (event.get("exception") or {}).get("values") or []:
            for fr in (v.get("stacktrace") or {}).get("frames") or []:
                if fr.get("abs_path"):
                    rel = fr.get("filename")
                    fr["abs_path"] = rel if rel and not os.path.isabs(rel) \
                        else os.path.basename(fr["abs_path"])
    except Exception:
        pass  # never block an event because of the scrubber
    return event


def _init_sentry(mode):
    dsn = (os.environ.get("SENTRY_DSN") or "").strip()  # never hard-code; env var only (no .env loader)
    if not dsn:
        if os.getenv("ALLOW_NO_SENTRY", "").strip() != "1":
            sys.exit("SENTRY_DSN is not set. Set it as an environment variable (see README), "
                     "or set ALLOW_NO_SENTRY=1 to run locally without sending any traces.")
        print("[warn] SENTRY_DSN is not set: running without sending traces.")
    sentry_sdk.init(
        dsn=dsn or None,
        traces_sample_rate=1.0,                 # tiny volume; fits the free plan
        send_default_pii=False,                 # manual set_data is still sent unless TRACE_CONTENT=0
        include_local_variables=False,          # keep local variables out of error events
        before_send=_strip_paths,               # keep absolute paths out of error events
        server_name="notes-detective",          # don't leak the PC host name
        environment=mode,
        release="notes-detective@0.2",
    )


def main():
    try:
        get_mode()
        mode = run_label()  # also validates PROMPT_MODE / TOOLS_MODE
    except ValueError as e:
        sys.exit(str(e))
    _init_sentry(mode)
    print(f"mode={mode} runs={RUNS} trace_content={trace_content()}")
    failures = 0
    for _ in range(RUNS):
        for q in QUESTIONS:
            LAST_STATS.clear()
            started = time.perf_counter()
            try:
                # plain transaction as the root (SDK 2.x only sends spans inside one);
                # the single gen_ai.invoke_agent span lives in agent.run()
                with sentry_sdk.start_transaction(op="function", name="notes-detective-run"):
                    answer = run(q)
            except Exception as e:  # last resort: one bad question must not stop the rest
                sentry_sdk.capture_exception(e)
                answer = f"{FAILED_PREFIX} unexpected {type(e).__name__})"
            if answer.startswith(FAILED_PREFIX):
                failures += 1
            print(q, "->", answer)
            if PRINT_STATS and LAST_STATS:
                print(f"  [stats] seconds={time.perf_counter() - started:.1f} "
                      + " ".join(f"{k}={v}" for k, v in LAST_STATS.items()))
    sentry_sdk.flush()
    if failures:
        print(f"{failures} question run(s) failed; see the lines marked '{FAILED_PREFIX}'.")
        sys.exit(1)


if __name__ == "__main__":
    main()
