# Notes Detective

A small Python agent that answers questions about Markdown notes, traced with Sentry. It uses a local model through Ollama and compares three modes: `naive`, `fixed`, and `v3`.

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

## Try it without a Sentry account

```
set "ALLOW_NO_SENTRY=1"
set "PRINT_STATS=1"
set "AGENT_MODE=naive"
python main.py
```

`PRINT_STATS=1` prints one extra line per question: seconds, token counts, input tokens per model call, and how many characters each tool returned. These are the same numbers the spans carry, so you can check the write-up's tables without a DSN. No traces are sent.

## Which change did what?

`AGENT_MODE=fixed` changes two things at once: the system prompt and the tools. To change one half only:

```
set "AGENT_MODE=naive"
set "TOOLS_MODE=fixed"
python main.py
```

`PROMPT_MODE` and `TOOLS_MODE` each take `naive` or `fixed` and default to `AGENT_MODE`. A mixed run is sent to Sentry under an environment such as `naive-prompt-fixed-tools`, and every agent span carries `agent.prompt_mode` and `agent.tools_mode`.

`first_call_check.py` sends only the first model call of each question, many times, and counts how often the model skips the tools or searches for a phrase that matches nothing:

```
set "TRIALS=20"
python first_call_check.py
```

## v3: what I ended up with

```
set "AGENT_MODE=v3"
python main.py
```

`v3` keeps the original system prompt and the snippet tools, and adds two things:

- **Word-overlap search.** `search_notes` no longer needs the query to appear as an exact phrase. It splits the query into words of three letters or more and returns the lines that contain at least half of them, best match first, five lines at most. (`SEARCH_WORDS=0` switches back to phrase search.)
- **Tool-call guard.** If the model replies without having called any tool, the loop sends one message back, `You have not looked at the notes yet. Call search_notes before you answer.`, and lets it try again. It does this once per question. The agent span records how often it fired as `agent.nudges`. (`REQUIRE_TOOL=0` turns it off.)

Why these two: every wrong answer in my runs was either an answer with zero tool calls or a search phrase that matched no line. Details are in the write-up.

## Timing caveats

- Ollama keeps the previous prompts in a cache. The first time the agent sends a 3,700-token conversation, my CPU has needed anywhere from 19 to 47 seconds to read it; an identical conversation a minute later takes about 1 to 2. Restart Ollama between runs if you want cold timings, and expect repeats inside one run to be faster than the first pass.
- Temperature is 0, but answers still vary between repeats on my machine. Use a few repeats before you trust a result.
- If model calls fail with a CUDA error on an older GPU, run a CPU-only server in another terminal (`set "CUDA_VISIBLE_DEVICES=-1"`, `set "OLLAMA_HOST=127.0.0.1:11435"`, `ollama serve`) and point the agent at it with `set "OLLAMA_URL=http://127.0.0.1:11435"`.

## Logs

`logs/` holds the raw terminal output behind the write-up's December 24 numbers, all with `PRINT_STATS=1` on a CPU-only Ollama server:

- `local*_<mode>.log`: runs without a DSN (`ALLOW_NO_SENTRY=1`), 165 agent runs in total across `naive`, `fixed`, `v3` and the mixed prompt/tool modes. `local7_*` used 7 repeats per question; the others used 3.
- `first_call_check.log`: output of `first_call_check.py`.
- `dsn_<mode>_20261224.log`: the round sent to Sentry, `RUNS=3` each for `v3`, `v3` with `PROMPT_MODE=fixed`, `fixed` and `naive`, with the model unloaded before each mode. The DSN came from an environment variable and does not appear in the logs.

Answers in these logs were graded by checking for the planted value.

## Environment variables

| Name | Default | Meaning |
|---|---|---|
| `SENTRY_DSN` | none | Required. The program exits with a message if it is missing. |
| `ALLOW_NO_SENTRY` | unset | Set to `1` to run locally without sending traces. |
| `AGENT_MODE` | `naive` | `naive`, `fixed` or `v3`. Case and surrounding spaces are ignored. Other values stop the run. |
| `SEARCH_WORDS`, `REQUIRE_TOOL` | on in `v3`, off otherwise | Word-overlap search and the tool-call guard. Set to `1` or `0` to force either. |
| `PROMPT_MODE`, `TOOLS_MODE` | follow `AGENT_MODE` | Override the system prompt or the tool behaviour separately. |
| `PRINT_STATS` | unset | Set to `1` to print per-question numbers to the terminal. |
| `RUNS` | `3` | Repetitions of the three questions. |
| `MODEL`, `OLLAMA_URL`, `NUM_CTX` | `qwen2.5:3b`, `http://localhost:11434`, `16384` | Model settings. |
| `TRACE_CONTENT` | `1` | Set to `0` to keep prompts, note text and tool results out of the spans. |

The notes in `notes/` are synthetic. If you point the agent at real notes, spans include their text unless `TRACE_CONTENT=0`.

If a model call fails (for example, Ollama is not running), that question is recorded as failed and the run continues. The exit code is 1 if any question failed.

## License

MIT. Built for the DEV x Sentry challenge with help from an AI coding assistant.
