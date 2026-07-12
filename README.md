---
title: Real-Time Voice Research Agent
emoji: 🎙️
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# 🎙️ Real-Time Voice Research Agent

A **real-time, talk-to-it voice agent** built with **Google ADK** and the **Gemini Live API**, served over **FastAPI + WebSockets**. You speak, it speaks back — with natural **barge-in** (interrupt it mid-sentence). When you ask something that needs current information, it calls a **deep-research tool** (a LangChain *deepagents* agent that plans and runs multiple web searches) and narrates the answer conversationally.

> Talk → the agent listens, thinks, optionally researches the web, and replies in a natural voice — all streaming in real time.

---

## ✨ Features

- 🎤 **Bidirectional streaming voice** — 16 kHz mic in, 24 kHz voice out, over one WebSocket.
- ✋ **Barge-in** — start talking over the agent and it stops instantly.
- 🧠 **Server-side VAD** — Gemini detects when you start/stop speaking; no push-to-talk.
- 🔎 **Deep web research tool** — non-blocking: the agent keeps chatting while research runs in the background, then weaves in the findings.
- 🧩 **Two agent frameworks bridged** — Google ADK (voice) calls a LangChain *deepagents* agent (research) as a single tool.
- 🌐 **One-command server** — FastAPI serves both the browser client and the live WebSocket.

---

## 🏗️ Architecture

Four layers, each with one job. The server is a **relay**: it holds the API key and translates between the browser's simple JSON protocol and the Gemini Live protocol.

```mermaid
flowchart LR
    subgraph B["🌐 Browser (static/)"]
        MIC["🎤 mic → 16 kHz PCM"]
        SPK["🔊 speaker ← 24 kHz PCM"]
        JS["app.js + 2 AudioWorklets"]
        MIC --> JS --> SPK
    end

    subgraph S["🐍 FastAPI server (app/main.py)"]
        WS["WebSocket /ws/{user_id}"]
        C2A["client_to_agent()  (mic in)"]
        A2C["agent_to_client()  (audio out)"]
        WS --> C2A
        WS --> A2C
    end

    subgraph A["🤖 Google ADK (app/voice_agent.py)"]
        Q["LiveRequestQueue"]
        EV["run_live() events"]
    end

    G["☁️ Gemini Live API"]

    subgraph R["🔬 Research tool (app/research_agent.py)"]
        DR["deep_research (LangChain deepagents)"]
        TAV["Tavily web search"]
        DR --> TAV
    end

    JS <== "WebSocket: JSON + base64 audio" ==> WS
    C2A -- "send_realtime(Blob)" --> Q
    Q --> G
    G --> EV
    EV --> A2C
    G -. "tool call" .-> DR
    DR -. "report (later)" .-> Q
```

### How a spoken question flows (with barge-in)

```mermaid
sequenceDiagram
    autonumber
    participant U as 🎤 User
    participant APP as App (FastAPI + ADK)
    participant AI as Gemini Live
    U->>APP: start speaking (16 kHz PCM chunks)
    APP->>AI: send_realtime(audio)
    Note over AI: VAD detects end of speech
    AI-->>APP: stream audio reply (+ optional tool call)
    APP-->>U: play audio immediately (24 kHz)
    U->>APP: [interrupts!]
    AI-->>APP: interrupted = true
    APP-->>U: flush playback → agent stops instantly
```

---

## 🧰 Tech stack

| Layer | Tech |
|---|---|
| Voice runtime | [Google ADK](https://google.github.io/adk-docs/) + [Gemini Live API](https://ai.google.dev/gemini-api/docs/live-api) |
| Web server / transport | [FastAPI](https://fastapi.tiangolo.com/) + WebSockets + Uvicorn |
| Research agent | [LangChain deepagents](https://github.com/langchain-ai/deepagents) + [Tavily](https://tavily.com/) |
| Browser audio | Web Audio API + AudioWorklets (raw PCM) |
| Packaging | [uv](https://docs.astral.sh/uv/) |

---

## 📁 Project structure

```
voice-agent/
├── app/
│   ├── config.py          # env + audio constants
│   ├── voice_agent.py     # the ADK Agent (Gemini Live model + deep_research tool)
│   ├── research_agent.py  # LangChain deep agent (planning + Tavily), exposed as a tool
│   └── main.py            # FastAPI WebSocket server: bridges browser audio <-> Gemini Live
├── static/
│   ├── index.html         # one-button UI
│   ├── app.js             # mic capture, WebSocket transport, playback, barge-in
│   ├── pcm-recorder-processor.js   # AudioWorklet: mic → Float32 frames
│   └── pcm-player-processor.js     # AudioWorklet: gapless playback + barge-in flush
├── pyproject.toml
├── uv.lock
├── .env.example           # copy to .env and add your keys
└── ADK_Master_Reference.md  # a full Google ADK reference (concepts, params, returns)
```

---

## 🚀 Getting started

### Prerequisites
- Python 3.11+
- [`uv`](https://docs.astral.sh/uv/) (or plain `pip`)
- A **Google AI Studio** API key (Gemini Live) — https://aistudio.google.com/apikey
- A **Tavily** API key (web search) — https://app.tavily.com

### 1. Install
```bash
uv sync          # or: pip install -e .
```

### 2. Configure secrets
```bash
cp .env.example .env
# then edit .env and paste your GOOGLE_API_KEY and TAVILY_API_KEY
```

### 3. Run
```bash
uv run uvicorn app.main:app --reload
```

Open **http://localhost:8000**, click **Start talking**, allow the microphone, and speak.

Try: *"What's the latest on the Gemini Live API?"* — the agent gives a quick acknowledgement, researches in the background, then narrates what it found.

---

## 🔍 How it works (in one breath)

The browser streams 16 kHz mic audio over a WebSocket to FastAPI, which pumps it into an ADK live session (`run_live`) talking to Gemini Live. The model streams 24 kHz audio back; when it needs facts it calls a non-blocking `deep_research` tool that runs a LangChain deep agent in the background and hands the report back mid-conversation. Two concurrent loops (`asyncio.gather`) move audio in both directions at once; barge-in is a `"clear"` message that flushes the browser's playback queue.

> **Audio formats** (dictated by the Live API): input **16 kHz** 16-bit PCM mono; output **24 kHz** 16-bit PCM mono.

---

## ⚠️ Notes

- This is a **local demo**: the WebSocket is unauthenticated and sessions live in memory. Add auth, TLS/`wss://`, and a persistent session store before deploying publicly.
- Microphone capture requires a **secure context** — `localhost` works; a remote host needs HTTPS.
- All secrets are read from environment variables. **`.env` is git-ignored and never committed.**

---

Built with Google ADK, Gemini Live, FastAPI, and LangChain deepagents.
