import json, os, requests, sentry_sdk
from config import set_content

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL = os.getenv("MODEL", "qwen2.5:3b")  # any Ollama model with tool support
NUM_CTX = int(os.getenv("NUM_CTX", "16384"))  # same for both modes; Ollama's default may silently truncate
AGENT_NAME = "NotesDetective"


class ModelCallError(RuntimeError):
    """The Ollama call failed: network, HTTP status, or a reply without a usable message."""


def chat(messages, tools):
    """One model call. Returns (assistant_message, input_tokens, output_tokens).
    Raises ModelCallError (and marks the span as an error) if the call fails."""
    with sentry_sdk.start_span(op="gen_ai.chat", name=f"chat {MODEL}") as span:
        span.set_data("gen_ai.operation.name", "chat")
        span.set_data("gen_ai.provider.name", "ollama")
        span.set_data("gen_ai.agent.name", AGENT_NAME)
        span.set_data("gen_ai.request.model", MODEL)
        span.set_data("gen_ai.request.temperature", 0)
        span.set_data("ollama.num_ctx", NUM_CTX)
        if messages and messages[0].get("role") == "system":
            set_content(span, "gen_ai.system_instructions", messages[0]["content"])
        # whole messages only (cutting a JSON string mid-way breaks the UI view)
        set_content(span, "gen_ai.input.messages", json.dumps(messages[-6:]))
        span.set_data("gen_ai.tool.definitions", json.dumps(tools))
        try:
            r = requests.post(
                f"{OLLAMA_URL}/api/chat",
                json={"model": MODEL, "messages": messages, "tools": tools, "stream": False,
                      "options": {"temperature": 0, "num_ctx": NUM_CTX}},
                timeout=300,
            )
            r.raise_for_status()
            d = r.json()
            if "message" not in d:
                raise ValueError(str(d.get("error", "reply has no 'message'"))[:300])
            msg = d["message"]
            if not isinstance(msg, dict):
                raise ValueError("'message' is not an object")
        except Exception as e:
            span.set_status("internal_error")
            span.set_data("error.type", type(e).__name__)
            raise ModelCallError(f"{type(e).__name__}: {str(e)[:300]}") from e
        # note: Ollama may leave cached prompt tokens out of prompt_eval_count
        tin, tout = d.get("prompt_eval_count") or 0, d.get("eval_count") or 0
        span.set_data("gen_ai.response.model", d.get("model", MODEL))
        span.set_data("gen_ai.usage.input_tokens", tin)
        span.set_data("gen_ai.usage.output_tokens", tout)
        span.set_data("gen_ai.usage.total_tokens", tin + tout)
        set_content(span, "gen_ai.output.messages", json.dumps([msg]))
        return msg, tin, tout
