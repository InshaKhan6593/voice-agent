---
tags: [reference, adk, cheatsheet, master, parameters, return-types, revision]
aliases: [ADK Master Reference, ADK Cheat Sheet, ADK Revision, Everything ADK]
---

# 🧠 ADK Master Reference — every concept, parameter & return

> [!abstract] What this is
> Your **one-stop revision sheet** for Google ADK. Every core object, **all its parameters**, and **what it returns** — plus "when do I use which?" decision guides and the audio/video/text/tool event breakdown. Written so you can revise the whole framework from this single note without looking elsewhere.

Home: [[Home]] · deep dives: [[12b - The Event Object (every field)]] · [[10b - Beyond the 4 Knobs - RunConfig and Live Parameters]] · [[Function and Return-Type Index]]

> [!info] Verified July 2026 against `google-adk` source. Some Live APIs are marked *experimental* by ADK (may change).

---

## 🗺️ Jump to
1. [[#0 · The mental model|The mental model]]
2. [[#1 · Agent / LlmAgent|Agent / LlmAgent]]
3. [[#2 · Runner / InMemoryRunner|Runner / InMemoryRunner]]
4. [[#3 · Sessions & SessionService|Sessions & SessionService]]
5. [[#4 · State & Memory & Artifacts|State, Memory, Artifacts]]
6. [[#5 · The data model — Content / Part / Blob|Data model (Content/Part/Blob)]]
7. [[#6 · Events — audio / video / text / tool|Events (audio/video/text/tool)]]
8. [[#7 · Tools|Tools]]
9. [[#8 · RunConfig|RunConfig]]
10. [[#9 · Streaming & Live|Streaming & Live]]
11. [[#10 · Multi-agent|Multi-agent]]
12. [[#11 · Callbacks|Callbacks]]
13. [[#12 · Decision guides — when to use what|Decision guides]]
14. [[#13 · Return-type quick index|Return-type quick index]]

---

## 0 · The mental model

```mermaid
flowchart LR
    A["Agent<br/>(declaration: model+instruction+tools)"] -->|"handed to"| R["Runner<br/>(executes it)"]
    R -->|"against a"| S["Session<br/>(state + history)"]
    R -->|"emits a stream of"| E["Events<br/>(async generator)"]
```

**Four ideas run everything:**
1. An **`Agent`** is a *declaration* (data), not a process. → §1
2. A **`Runner`** brings it to life against a **`Session`**. → §2, §3
3. A conversation is a **stream of `Event`s** you loop over (`async for`). → §6
4. A **tool** is a typed Python function ADK exposes to the model. → §7

> One sentence: **You describe an Agent, a Runner executes it against a Session, emitting Events you consume — batch (`run_async`) or live (`run_live`).**

---

## 1 · Agent / LlmAgent

`Agent` is an **alias for `LlmAgent`**. It's a declaration — creating one runs nothing.

```python
from google.adk.agents import Agent
agent = Agent(name="assistant", model="gemini-2.5-flash", instruction="Be helpful.", tools=[...])
```

**Returns:** an `LlmAgent` object.

| Parameter | Type | What it does |
|---|---|---|
| `name` | `str` | Identifier (no spaces). Shows in events/traces. **Required.** |
| `model` | `str` \| model obj | Model id (`"gemini-2.5-flash"`) or a `LiteLlm(...)` object. |
| `instruction` | `str` \| `InstructionProvider` | The system prompt. Can be a function `(ReadonlyContext) -> str` for dynamic prompts. Supports `{state_key}` templating. |
| `description` | `str` | Short summary — matters when this is a **sub-agent** (parent uses it to decide delegation). |
| `tools` | `list` | Function tools, `BaseTool`s, `AgentTool`s, toolsets. |
| `sub_agents` | `list[BaseAgent]` | Child agents for LLM-driven delegation (`transfer_to_agent`). |
| `output_key` | `str` | If set, the agent's final text is written to `session.state[output_key]`. |
| `input_schema` / `output_schema` | Pydantic model | Typed structured I/O. Setting `output_schema` forces JSON output (and disables tools/transfer). |
| `generate_content_config` | `types.GenerateContentConfig` | Per-request model tuning: `temperature`, `max_output_tokens`, `safety_settings`, **`media_resolution`** (video cost). |
| `planner` | `BasePlanner` | Think-before-acting (e.g. `PlanReActPlanner`). |
| `code_executor` | `BaseCodeExecutor` | Run generated code. |
| `include_contents` | `'default'` \| `'none'` | Whether to send conversation history (`'none'` = stateless per turn). |
| `before_agent_callback` / `after_agent_callback` | callable | Lifecycle hooks. → §11 |
| `before_model_callback` / `after_model_callback` | callable | Inspect/rewrite the LLM request/response. → §11 |
| `before_tool_callback` / `after_tool_callback` | callable | Inspect/rewrite tool calls/results. → §11 |
| `disallow_transfer_to_parent` / `_peers` | `bool` | Lock down delegation direction. |

> [!tip] Two instruction fields
> `instruction` is for *this* agent. `global_instruction` (on the root) applies to the whole agent tree. Use `global_instruction` for app-wide persona rules.

---

## 2 · Runner / InMemoryRunner

The **Runner executes** an agent. Create **one per process**; make a **session per conversation**.

```python
from google.adk.runners import InMemoryRunner
runner = InMemoryRunner(agent=root_agent, app_name="my_app")
```

### Constructor

| Parameter | Type | Notes |
|---|---|---|
| `agent` | `BaseAgent` | The root agent. **Required.** |
| `app_name` | `str` | Namespace for sessions. |
| `session_service` | `BaseSessionService` | Where sessions live. (`InMemoryRunner` supplies an in-memory one.) |
| `memory_service` | `BaseMemoryService` | Long-term memory (optional). |
| `artifact_service` | `BaseArtifactService` | File storage (optional). |
| `plugins` | `list[BasePlugin]` | Global cross-cutting hooks. |

**`InMemoryRunner`** = `Runner` pre-wired with **in-memory** session/memory/artifact services (great for demos; nothing persists across restarts).

### Methods

```python
# BATCH / text streaming — returns an async generator of Events
async for event in runner.run_async(
    user_id="u1", session_id=session.id,
    new_message=types.Content(role="user", parts=[types.Part(text="hi")]),
    run_config=RunConfig(...),          # optional
):
    ...
```
`run_async(*, user_id, session_id, invocation_id=None, new_message=None, state_delta=None, run_config=None, yield_user_message=False)` → **`AsyncGenerator[Event, None]`**

```python
# LIVE / bidi audio — returns an async generator of Events
live_events = runner.run_live(
    user_id="u1", session_id=session.id,
    live_request_queue=queue, run_config=RunConfig(streaming_mode=BIDI, ...),
)
```
`run_live(*, user_id=None, session_id=None, live_request_queue, run_config=None, session=None)` → **`AsyncGenerator[Event, None]`** *(experimental)*

| | `run_async` | `run_live` |
|---|---|---|
| For | text / batch / SSE token streaming | **realtime audio/video** (BIDI) |
| Input | `new_message` (one Content) | a **`LiveRequestQueue`** you push into |
| Output | `AsyncGenerator[Event]` | `AsyncGenerator[Event]` |
| Also has | sync `runner.run(...)` wrapper | — |

> `runner.session_service`, `runner.memory_service`, `runner.artifact_service` expose the services.

---

## 3 · Sessions & SessionService

A **`Session`** holds one conversation's **state + event history**.

| `Session` field | Type | What it is |
|---|---|---|
| `.id` | `str` | The session id (pass to `run_async`/`run_live`). |
| `.app_name` / `.user_id` | `str` | Namespacing. |
| `.state` | `dict` | Key/value memory between turns. → §4 |
| `.events` | `list[Event]` | Full history. |
| `.last_update_time` | `float` | Timestamp. |

### SessionService — methods (all async)

```python
session = await runner.session_service.create_session(app_name="my_app", user_id="u1")
```

| Method | Params | **Returns** |
|---|---|---|
| `create_session` | `app_name, user_id, session_id=None, state=None` | **`Session`** |
| `get_session` | `app_name, user_id, session_id` | **`Session`** (or `None`) |
| `list_sessions` | `app_name, user_id` | **`ListSessionsResponse`** (`.sessions`) |
| `delete_session` | `app_name, user_id, session_id` | `None` |
| `append_event` | `session, event` | **`Event`** |

### Which SessionService?

| Service | Persistence | Use when |
|---|---|---|
| `InMemorySessionService` | RAM, lost on restart, one process | demos, tests |
| `DatabaseSessionService` | SQL DB, shared across processes | production |
| `VertexAiSessionService` | managed (Agent Engine) | Vertex deployment |

> [!warning] Demo trap
> `InMemoryRunner` uses in-memory sessions — they vanish on restart **and can't be shared across workers**. Multi-instance production needs `DatabaseSessionService` + sticky sessions for live.

---

## 4 · State & Memory & Artifacts

Three different "memories" — don't confuse them:

| | Lives in | Scope | Access |
|---|---|---|---|
| **State** | `session.state` (dict) | this conversation (+ prefixed scopes) | `tool_context.state[...]` |
| **Memory** | `MemoryService` | long-term, across sessions | `tool_context.search_memory(q)` |
| **Artifacts** | `ArtifactService` | named binary files | `tool_context.save/load_artifact` |

### State — a dict with scope prefixes

```python
def my_tool(x: int, tool_context: ToolContext) -> dict:
    tool_context.state["last_x"] = x        # session-scoped (this conversation)
    tool_context.state["user:pref"] = "dark" # follows the USER across sessions
    tool_context.state["app:config"] = 1     # shared by ALL users of the app
    tool_context.state["temp:scratch"] = ... # this turn only, never persisted
    return {"ok": True}
```

| Prefix | Scope | Persists? |
|---|---|---|
| *(none)* `key` | this **session** | yes (in the session store) |
| `user:key` | this **user**, all their sessions | yes |
| `app:key` | **all users** of the app | yes |
| `temp:key` | current invocation only | **no** |

Also: **`output_key`** on an agent auto-writes its final text to `state[output_key]`. And instructions can template state: `instruction="Hello {user:name}"`.

### ToolContext — auto-injected into tools

Add `tool_context: ToolContext` to a tool's signature and ADK passes it in (the model never sees it):

| `tool_context.X` | **Returns** | Use |
|---|---|---|
| `.state` | `dict` (read/write) | memory between turns |
| `.actions` | `EventActions` | set `transfer_to_agent`, `escalate`, `skip_summarization` |
| `await .save_artifact(name, part)` | `int` (version) | store a file (a `types.Part`) |
| `await .load_artifact(name, version=None)` | `types.Part` \| `None` | fetch a file |
| `await .list_artifacts()` | `list[str]` | names of saved files |
| `await .search_memory(query)` | `SearchMemoryResponse` (`.memories`) | long-term recall |
| `.function_call_id` | `str` | the call this tool is answering |

### MemoryService

| Method | Returns |
|---|---|
| `await add_session_to_memory(session)` | `None` — ingest a finished session |
| `await search_memory(app_name, user_id, query)` | `SearchMemoryResponse` |

`InMemoryMemoryService` (keyword) / `VertexAiRagMemoryService` (semantic RAG).

---

## 5 · The data model — Content / Part / Blob

Everything the model consumes/produces is built from `google.genai.types`:

```python
from google.genai import types
```

| Type | Fields | Meaning |
|---|---|---|
| `types.Content` | `role: str`, `parts: list[Part]` | one message ("user"/"model") |
| `types.Part` | `text`, `inline_data`, `function_call`, `function_response`, `file_data`, `thought` | one piece of a message (mostly-optional) |
| `types.Blob` | `mime_type: str`, `data: bytes` | raw media (audio/image) |
| `types.FunctionCall` | `id: str`, `name: str`, `args: dict` | model wants a tool |
| `types.FunctionResponse` | `id`, `name`, `response: dict`, `scheduling` | a tool result |
| `types.FileData` | `file_uri: str`, `mime_type: str` | reference to a stored file |
| `types.Transcription` | `text: str`, `finished: bool` | speech→text |

**Handy constructors:**
```python
types.Part(text="hi")
types.Part.from_text(text="hi")
types.Part(inline_data=types.Blob(mime_type="audio/pcm;rate=16000", data=b"..."))
types.Content(role="user", parts=[types.Part(text="hi")])
```

---

## 6 · Events — audio / video / text / tool

> **One `Event` class, ~20 optional fields.** Each event fills only the relevant ones. Full table: [[12b - The Event Object (every field)]]. Cure for confusion: `print(event.model_dump(exclude_none=True))`.

### "I'm dealing with ___ → look at ___"

| You want… | Check this on the event | Returns |
|---|---|---|
| **Model audio** (to play) | `event.content.parts[].inline_data` | `Blob` → `.data: bytes`, `.mime_type: str` |
| **Model text** | `event.content.parts[].text` | `str` |
| **A tool call** | `event.get_function_calls()` | `list[FunctionCall]` (`.id/.name/.args`) |
| **A long-running tool** | `event.long_running_tool_ids` | `set[str]` |
| **User's transcript** | `event.input_transcription` | `Transcription` (`.text`) |
| **Model's transcript** | `event.output_transcription` | `Transcription` (`.text`) |
| **Barge-in** | `event.interrupted` | `bool` |
| **Turn ended** | `event.turn_complete` | `bool` |
| **Partial vs final** | `event.partial` | `bool` (True = streaming chunk) |
| **Who produced it** | `event.author` | `str` (`"user"` or agent name) |
| **Final answer?** | `event.is_final_response()` | `bool` |
| **Tokens used** | `event.usage_metadata` | counts |
| **Error** | `event.error_code` / `error_message` | `str` |

### Video note

Video is **input only** and goes *in* via `send_realtime(types.Blob(mime_type="image/jpeg", data=...))`. The model doesn't emit video; it emits audio/text. So on the **event** side you never read video — you read audio out. (Cost of video input is tuned by `media_resolution` on the agent's `generate_content_config`, not RunConfig.)

### Methods on Event
| Method | Returns |
|---|---|
| `event.get_function_calls()` | `list[FunctionCall]` |
| `event.get_function_responses()` | `list[FunctionResponse]` |
| `event.is_final_response()` | `bool` |

---

## 7 · Tools

**A tool is a typed Python function.** Its **signature + docstring become the schema** the model calls against — so type hints and docstrings are *functional*, not cosmetic.

```python
def get_weather(city: str, units: str = "metric") -> dict:
    """Get current weather.
    Args:
        city: City name.
        units: 'metric' or 'imperial'.
    """
    return {"temp": 21, "city": city}   # return a dict (JSON-serializable)
```

**Return:** conventionally a **`dict`**. A bare value gets wrapped as `{"result": value}`. Must be JSON-serializable.

### Tool kinds

| Kind | What | When |
|---|---|---|
| plain function | auto-wrapped as `FunctionTool` | normal tools |
| `FunctionTool(func)` | explicit wrap | need the class |
| `LongRunningFunctionTool(func=...)` | **ack now, real result later** | slow work (research, human-in-loop) → [[20 - The ADK Bridge - LongRunningFunctionTool and NON_BLOCKING]] |
| `AgentTool(agent=...)` | call another **agent** as a tool | delegate a sub-task, get its answer back |
| built-in | `google_search`, code exec, URL context, MCP toolsets | ready-made capabilities |

`tool_context: ToolContext` as a parameter is auto-injected (§4) and hidden from the model.

> [!info] Long-running / non-blocking
> `LongRunningFunctionTool` returns an immediate ack; you inject the real `FunctionResponse` later via `send_content` (live) tagged with the same `id`. For **live** you also set `behavior = NON_BLOCKING` so the model keeps talking and honors `scheduling`. This is the exact `deep_research` pattern → [[13 - Long-Running Tools - the deep_research Delivery]].

---

## 8 · RunConfig

The control panel for a run (especially **live**). Full menu with the problem each solves: [[10b - Beyond the 4 Knobs - RunConfig and Live Parameters]].

| Parameter | Type | Solves / does |
|---|---|---|
| `streaming_mode` | `StreamingMode` | `BIDI` (live) / `SSE` (token stream) / `NONE` |
| `response_modalities` | `list[str]` | `["AUDIO"]` or `["TEXT"]` — **one** per session |
| `speech_config` | `SpeechConfig` | pick voice + language |
| `input_audio_transcription` | `AudioTranscriptionConfig` | captions of the **user** |
| `output_audio_transcription` | `AudioTranscriptionConfig` | captions of the **agent** |
| `realtime_input_config` | `RealtimeInputConfig` | tune/disable **VAD** (turn-taking) |
| `session_resumption` | `SessionResumptionConfig` | survive the ~10-min socket reset |
| `context_window_compression` | `ContextWindowCompressionConfig` | beat the ~15-min session limit |
| `enable_affective_dialog` | `bool` | react to user's emotion (native-audio) |
| `proactivity` | `ProactivityConfig` | model volunteers/ignores (native-audio) |
| `max_llm_calls` | `int` (500) | cost cap — **SSE only, NOT BIDI** |
| `save_live_blob` | `bool` | persist live audio to session |
| `custom_metadata` | `dict` | tag every event |
| `support_cfc` | `bool` | Compositional Function Calling (experimental) |

---

## 9 · Streaming & Live

### StreamingMode
| Mode | Transport | Use |
|---|---|---|
| `NONE` | one response | plain request/response |
| `SSE` | token stream over HTTP | typed streaming replies |
| `BIDI` | WebSocket to the Live API | **realtime audio/video** |

### LiveRequestQueue — your input to a live session

| Method | Takes | Use for |
|---|---|---|
| `send_realtime(blob)` | `types.Blob` | **continuous** media (mic audio, video frames) |
| `send_content(content)` | `types.Content` | a **discrete turn** (text, or a tool `FunctionResponse`) |
| `send_activity_start()` / `send_activity_end()` | — | manual turn signals (VAD off) |
| `close()` | — | end the session |

All return `None`. **Rule:** stream → `send_realtime`; whole turn → `send_content`. → [[10 - ADK Live - Runner, run_live, LiveRequestQueue, RunConfig]]

### Audio formats (Live)
- **In:** 16 kHz, 16-bit PCM, mono (`"audio/pcm;rate=16000"`)
- **Out:** 24 kHz, 16-bit PCM, mono
- Barge-in: `event.interrupted` → flush client playback. VAD: automatic by default.

---

## 10 · Multi-agent

Three ways to compose agents — pick by *who decides control flow*:

| Pattern | Control flow | Code |
|---|---|---|
| **sub-agents** | the **LLM** decides to hand off (`transfer_to_agent`) | `Agent(..., sub_agents=[a, b])` |
| **AgentTool** | the parent **calls** a child like a function, gets its result | `tools=[AgentTool(agent=child)]` |
| **Workflow agents** | **deterministic** (you code the order) | `SequentialAgent`, `ParallelAgent`, `LoopAgent` |

```python
from google.adk.agents import SequentialAgent, ParallelAgent, LoopAgent
pipeline = SequentialAgent(name="pipe", sub_agents=[research, write, review])
```

| Workflow agent | Runs children… |
|---|---|
| `SequentialAgent` | one after another (pass state along) |
| `ParallelAgent` | concurrently (fan-out) |
| `LoopAgent` | repeatedly until `escalate` / `max_iterations` |

> [!warning] One parent rule
> An agent instance can have **only one parent** — don't reuse the same agent object in multiple `sub_agents`/workflows. Make separate instances.

---

## 11 · Callbacks

Hooks to observe/override behavior. **Return `None`** to proceed normally; **return a value** to *override/short-circuit*.

| Callback | Signature (key args) | Return `None` → | Return value → |
|---|---|---|---|
| `before_agent_callback` | `(callback_context)` | run agent normally | **skip** agent, use returned `Content` |
| `after_agent_callback` | `(callback_context)` | keep output | replace output with returned `Content` |
| `before_model_callback` | `(callback_context, llm_request)` | call model | **skip** model, use returned `LlmResponse` |
| `after_model_callback` | `(callback_context, llm_response)` | keep response | replace with returned `LlmResponse` |
| `before_tool_callback` | `(tool, args, tool_context)` | run tool | **skip** tool, use returned `dict` |
| `after_tool_callback` | `(tool, args, tool_context, result)` | keep result | replace with returned `dict` |

Uses: logging, guardrails, caching, injecting/redacting data, mocking tools. `callback_context.state` gives read/write state.

> **Plugins** (`BasePlugin` on the Runner) are the same idea but **global** to every agent — `before_run`, `on_event`, `before/after_model/tool`, `on_tool_error`, etc.

---

## 12 · Decision guides — when to use what

**Push audio vs a turn?**
```
continuous media (mic/video) → queue.send_realtime(Blob)
a complete message / tool result → queue.send_content(Content)
```

**Which run method?**
```
text / batch / typed streaming → runner.run_async(...)   → AsyncGenerator[Event]
realtime audio/video (BIDI)    → runner.run_live(queue)  → AsyncGenerator[Event]
```

**Which tool kind?**
```
fast, returns now            → plain function / FunctionTool
slow, answer later           → LongRunningFunctionTool (+ NON_BLOCKING for live)
delegate to another agent    → AgentTool
```

**Which session service?**
```
demo / test                  → InMemorySessionService (InMemoryRunner)
production / multi-instance  → DatabaseSessionService
```

**Compose agents how?**
```
LLM should choose specialist → sub_agents (transfer)
parent needs a sub-answer    → AgentTool
you dictate the steps        → Sequential/Parallel/Loop
```

**Which output modality (live)?**
```
voice → response_modalities=["AUDIO"]   (transcripts still available)
text  → response_modalities=["TEXT"]
```
(Only **one** modality per session.)

**Which state scope?**
```
this chat only   → state["k"]
this user        → state["user:k"]
all users        → state["app:k"]
this turn only   → state["temp:k"]
```

---

## 13 · Return-type quick index

| Call | **Returns** |
|---|---|
| `Agent(...)` | `LlmAgent` |
| `InMemoryRunner(...)` | `Runner` |
| `runner.run_async(...)` | `AsyncGenerator[Event]` |
| `runner.run_live(...)` | `AsyncGenerator[Event]` |
| `session_service.create_session(...)` | `Session` |
| `session_service.get_session(...)` | `Session` \| `None` |
| `session_service.append_event(...)` | `Event` |
| `session.state` | `dict` |
| `LiveRequestQueue()` | `LiveRequestQueue` |
| `queue.send_realtime / send_content / close` | `None` |
| `RunConfig(...)` | `RunConfig` (Pydantic) |
| `event.get_function_calls()` | `list[FunctionCall]` |
| `event.content` | `Content` \| `None` |
| `part.inline_data` | `Blob` \| `None` (`.data: bytes`) |
| `event.input_transcription` | `Transcription` \| `None` (`.text`) |
| `tool` (a function) | `dict` (JSON-serializable) |
| `tool_context.state` | `dict` |
| `tool_context.save_artifact(...)` | `int` (version) |
| `tool_context.load_artifact(...)` | `Part` \| `None` |
| `tool_context.search_memory(q)` | `SearchMemoryResponse` |

---

### Related
[[12b - The Event Object (every field)]] · [[10b - Beyond the 4 Knobs - RunConfig and Live Parameters]] · [[Function and Return-Type Index]] · [[Cheat Sheet]] · [[Glossary]] · [[Home]]
