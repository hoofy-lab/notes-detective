# Notes Detective

A small Python agent that answers questions about Markdown notes, traced with Sentry. It uses a local model through Ollama and compares a `naive` mode with a `fixed` mode.

## Setup (Windows cmd)

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
ollama pull qwen2.5:3b
python make_notes.py
```

To reproduce my exact setup: `pip install "sentry-sdk==2.78.0" "requests==2.34.2"`.

## Run

```
set "SENTRY_DSN=<your DSN>"
set "RUNS=5"
set "AGENT_MODE=naive"
python main.py
set "AGENT_MODE=fixed"
python main.py
```

Use `set "NAME=value"` with the quotes. Without them, cmd can keep a trailing space in the value.

## Environment variables

| Name | Default | Meaning |
|---|---|---|
| `SENTRY_DSN` | none | Required. The program exits with a message if it is missing. |
| `ALLOW_NO_SENTRY` | unset | Set to `1` to run locally without sending traces. |
| `AGENT_MODE` | `naive` | `naive` or `fixed`. Case and surrounding spaces are ignored. Other values stop the run. |
| `RUNS` | `3` | Repetitions of the three questions. |
| `MODEL`, `OLLAMA_URL`, `NUM_CTX` | `qwen2.5:3b`, `http://localhost:11434`, `16384` | Model settings. |
| `TRACE_CONTENT` | `1` | Set to `0` to keep prompts, note text and tool results out of the spans. |

The notes in `notes/` are synthetic. If you point the agent at real notes, spans include their text unless `TRACE_CONTENT=0`.

If a model call fails (for example, Ollama is not running), that question is recorded as failed and the run continues. The exit code is 1 if any question failed.

## License

MIT. Built for the DEV x Sentry challenge with help from an AI coding assistant.
