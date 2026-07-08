"""FastAPI server that bridges a browser <-> the Gemini Live API via ADK.

Each browser connection opens a WebSocket. We run an ADK live session and pump
audio in both directions:

    browser mic  --16kHz PCM-->  LiveRequestQueue  -->  Gemini Live
    browser <--24kHz PCM--  run_live() events  <--  Gemini Live

The voice agent (app.voice_agent.root_agent) can call the deep_research tool
mid-conversation; ADK handles the tool call transparently inside run_live().
"""

import asyncio
import base64
import json
import logging
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from google.adk.agents.live_request_queue import LiveRequestQueue
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import InMemoryRunner
from google.genai import types

from .config import INPUT_SAMPLE_RATE, OUTPUT_SAMPLE_RATE, RESEARCH_SCHEDULING
from .research_agent import run_research
from .voice_agent import root_agent

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("voice-agent")

RESEARCH_SCHEDULING_MODE = {
    "INTERRUPT": types.FunctionResponseScheduling.INTERRUPT,
    "WHEN_IDLE": types.FunctionResponseScheduling.WHEN_IDLE,
    "SILENT": types.FunctionResponseScheduling.SILENT
}.get(RESEARCH_SCHEDULING, types.FunctionResponseScheduling.INTERRUPT)

APP_NAME = "adk-realtime-deepagents-voice"
STATIC_DIR = Path(__file__).parent.parent / "static"

app = FastAPI(title=APP_NAME)


runner = InMemoryRunner(app_name=APP_NAME, agent=root_agent)

async def start_agent_session(user_id: str):
    """Open a live ADK session and return (live_events, live_request_queue)."""
    session = await runner.session_service.create_session(
        app_name=APP_NAME,
        user_id=user_id
    )

    run_config = RunConfig(
        streaming_mode=StreamingMode.BIDI,
        response_modalities=["AUDIO"],
        # 1) beat the ~15-min limit: compress old context with a sliding window
        # context_window_compression=types.ContextWindowCompressionConfig(
        #     sliding_window=types.SlidingWindow()
        # ),
        # # 2) survive the ~10-min connection reset: reconnect into the same session
        # session_resumption=types.SessionResumptionConfig(transparent=True)
    )

    live_request_queue = LiveRequestQueue()

    live_events = runner.run_live(
        user_id=user_id,
        session_id=session.id,
        live_request_queue=live_request_queue,
        run_config=run_config
    )

    return live_events, live_request_queue


async def _deliver_research(
    live_request_queue: LiveRequestQueue,
    call_id: str,
    name: str,
    topic: str
):
    """Run the slow research, then hand the report back to the live model.

    The model called deep_research (a long-running tool) and already moved on.
    When the report is ready we send it as a FunctionResponse tagged with the
    original call id; the scheduling mode tells the Live API when to speak it.
    """

    report = await run_research(topic)

    try:
        live_request_queue.send_content(
            types.Content(
                role="user",
                parts=[
                    types.Part(
                        function_response=types.FunctionResponse(
                            id=call_id,
                            name=name,
                            response={"report": report},
                            scheduling=RESEARCH_SCHEDULING_MODE
                        )
                    )
                ]
            )
        )
    
    except Exception:
        logger.info("Could not deliver research result for call %s", call_id)
    


async def agent_to_client(
    websocket: WebSocket,
    live_events,
    live_request_queue: LiveRequestQueue,
    background_tasks: set,
):
    """Stream model audio to the browser."""
    async for event in live_events:
        if getattr(event, "interrupted", False):
            await websocket.send_text(json.dumps({"type": "interrupted"}))
            continue

        if getattr(event, "turn_complete", False):
            continue

        long_running_ids = set(getattr(event,"long_running_tool_ids",None) or [])

        for call in event.get_function_calls():
            if call.id in long_running_ids and call.name == "deep_research":
                topic = (call.args or {}).get("topic", "")
                task = asyncio.create_task(
                    _deliver_research(
                        live_request_queue,
                        call.id,
                        call.name,
                        topic
                    ) 
                )

                background_tasks.add(task)
                task.add_done_callback(background_tasks.discard)

        
        content = getattr(event, "content", None)
        if not content or not content.parts:
            continue

        for part in content.parts:
            inline = getattr(part, "inline_data", None)
            if inline and inline.data and inline.mime_type.startswith("audio/"):
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": "audio",
                            "data": base64.b64encode(inline.data).decode(),
                        }
                    )
                )

async def client_to_agent(
    websocket: WebSocket,
    live_request_queue: LiveRequestQueue
):
    """Forward browser mic audio (and any typed text) into the live session."""
    while True:
        message = json.loads(await websocket.receive_text())
        msg_type = message.get("type")

        if msg_type == "audio":
            audio_bytes = base64.b64decode(message["data"])
            live_request_queue.send_realtime(
                types.Blob(
                    mime_type=f"audio/pcm;rate={INPUT_SAMPLE_RATE}",
                    data=audio_bytes
                )
            )

        elif msg_type == "text":
            live_request_queue.send_content(
                types.Content(
                    role="user",
                    parts=[types.Part(text=message["data"])]
                )
            )


@app.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str):
    await websocket.accept()
    logger.info("Client %s connected", user_id)
    live_events, live_request_queue = await start_agent_session(user_id=user_id)
    background_tasks = set()
    try:
        await asyncio.gather(
            agent_to_client(
                websocket, 
                live_events=live_events, 
                live_request_queue=live_request_queue,
                background_tasks=background_tasks
            ),
            client_to_agent(
                websocket=websocket,
                live_request_queue=live_request_queue,
            )
        )
    
    except WebSocketDisconnect:
        logger.info("Client %s disconnected", user_id)
    
    finally:
        for task in background_tasks:
            task.cancel()
        
        live_request_queue.close()


class NoCacheStaticFiles(StaticFiles):
    """StaticFiles that tells the browser never to cache these assets.

    `no-store` guarantees the browser refetches index.html and app.js every load,
    so a stale/mismatched pair can't wedge the page while iterating.
    """

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-store"
        return response


# Serve the browser client. Mounted LAST so it doesn't shadow /ws.
app.mount("/", NoCacheStaticFiles(directory=STATIC_DIR, html=True), name="static")
