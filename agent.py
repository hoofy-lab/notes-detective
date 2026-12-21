import json, sentry_sdk
from config import get_mode, set_content
from llm import chat, MODEL, AGENT_NAME, ModelCallError
from tools import TOOL_SCHEMAS, execute_tool

FAILED_PREFIX = "(failed:"  # main.py uses this to count failed questions

SYSTEM = {
    "naive": "You answer questions about the user's notes. Use the tools. Be thorough.",
    "fixed": "Answer questions about notes. Prefer search_notes first, then read_note "
             "with a small line range. Do not repeat a tool call. Answer briefly.",
}

def run(question, max_steps=8):
    if max_steps < 1:
        raise ValueError("max_steps must be >= 1")
    mode = get_mode()  # same strip/lower/validation as tools.py and main.py
    sentry_sdk.set_tag("agent.mode", mode)
    with sentry_sdk.start_span(op="gen_ai.invoke_agent", name=f"invoke_agent {AGENT_NAME}") as span:
        span.set_data("gen_ai.operation.name", "invoke_agent")
        span.set_data("gen_ai.agent.name", AGENT_NAME)
        span.set_data("gen_ai.request.model", MODEL)
        span.set_data("agent.mode", mode)
        msgs = [{"role": "system", "content": SYSTEM[mode]},
                {"role": "user", "content": question}]
        set_content(span, "gen_ai.input.messages", json.dumps(msgs[1:]))
        tin_sum, tout_sum, calls, steps, answer = 0, 0, 0, 0, ""
        hit_max, error = False, None
        cache = {}
        for _ in range(max_steps):
            steps += 1
            try:
                msg, tin, tout = chat(msgs, TOOL_SCHEMAS)
            except ModelCallError as e:
                # only this question fails; main.py moves on to the next one
                error = e
                sentry_sdk.capture_exception(e)
                answer = f"{FAILED_PREFIX} model call error: {type(e.__cause__ or e).__name__})"
                break
            tin_sum += tin; tout_sum += tout
            msgs.append(msg)
            if not msg.get("tool_calls"):
                # a reply like "I'll read the note" without a tool call also ends here
                answer = msg.get("content") or ""
                break
            for tc in msg["tool_calls"]:
                fn = (tc.get("function") if isinstance(tc, dict) else None) or {}
                name = fn.get("name") or "(missing)"  # execute_tool records it as a tool error
                args = fn.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {"_raw": args}  # execute_tool records it as a tool error
                out = execute_tool(name, args, cache)
                calls += 1
                msgs.append({"role": "tool", "tool_name": name, "content": out})
        else:
            answer = "(gave up: max steps reached)"
            hit_max = True
        span.set_data("agent.hit_max_steps", hit_max)
        if error is not None:
            span.set_status("internal_error")
            span.set_data("error.type", type(error.__cause__ or error).__name__)
        span.set_data("gen_ai.usage.input_tokens", tin_sum)
        span.set_data("gen_ai.usage.output_tokens", tout_sum)
        span.set_data("gen_ai.usage.total_tokens", tin_sum + tout_sum)
        span.set_data("agent.tool_calls", calls)
        span.set_data("agent.duplicate_calls", sum(v["n"] - 1 for v in cache.values()))
        span.set_data("agent.steps", steps)
        set_content(span, "gen_ai.output.messages",
                    json.dumps([{"role": "assistant", "content": answer}]))
        return answer
