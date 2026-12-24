import json, sentry_sdk
from config import prompt_mode, tools_mode, run_label, require_tool, set_content
from llm import chat, MODEL, AGENT_NAME, ModelCallError
from tools import TOOL_SCHEMAS, execute_tool

NUDGE = "You have not looked at the notes yet. Call search_notes before you answer."
FAILED_PREFIX = "(failed:"  # main.py uses this to count failed questions
LAST_STATS = {}  # numbers of the most recent run(); main.py prints them when PRINT_STATS=1

SYSTEM = {
    "naive": "You answer questions about the user's notes. Use the tools. Be thorough.",
    "fixed": "Answer questions about notes. Prefer search_notes first, then read_note "
             "with a small line range. Do not repeat a tool call. Answer briefly.",
}

def run(question, max_steps=8):
    if max_steps < 1:
        raise ValueError("max_steps must be >= 1")
    mode = run_label()  # 'naive', 'fixed', or a mixed label such as 'fixed-prompt-naive-tools'
    sentry_sdk.set_tag("agent.mode", mode)
    sentry_sdk.set_tag("agent.prompt_mode", prompt_mode())
    sentry_sdk.set_tag("agent.tools_mode", tools_mode())
    with sentry_sdk.start_span(op="gen_ai.invoke_agent", name=f"invoke_agent {AGENT_NAME}") as span:
        span.set_data("gen_ai.operation.name", "invoke_agent")
        span.set_data("gen_ai.agent.name", AGENT_NAME)
        span.set_data("gen_ai.request.model", MODEL)
        span.set_data("agent.mode", mode)
        span.set_data("agent.prompt_mode", prompt_mode())
        span.set_data("agent.tools_mode", tools_mode())
        msgs = [{"role": "system", "content": SYSTEM[prompt_mode()]},
                {"role": "user", "content": question}]
        set_content(span, "gen_ai.input.messages", json.dumps(msgs[1:]))
        tin_sum, tout_sum, calls, steps, answer = 0, 0, 0, 0, ""
        hit_max, error = False, None
        cache = {}
        chat_inputs, tool_chars, nudges = [], [], 0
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
            chat_inputs.append(tin)
            msgs.append(msg)
            if not msg.get("tool_calls") and calls == 0 and nudges == 0 and require_tool():
                # v3: in the traces, every run with zero tool calls was a wrong answer. Ask once more.
                nudges += 1
                msgs.append({"role": "user", "content": NUDGE})
                continue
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
                tool_chars.append((name, len(out)))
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
        span.set_data("agent.nudges", nudges)
        set_content(span, "gen_ai.output.messages",
                    json.dumps([{"role": "assistant", "content": answer}]))
        LAST_STATS.clear()
        LAST_STATS.update(input_tokens=tin_sum, output_tokens=tout_sum, steps=steps, tool_calls=calls,
                          duplicate_calls=sum(v["n"] - 1 for v in cache.values()),
                          nudges=nudges, chat_input_tokens=chat_inputs, tool_output_chars=tool_chars)
        return answer
