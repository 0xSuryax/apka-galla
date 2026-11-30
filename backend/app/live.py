"""Full-duplex voice: continuous listening with barge-in.

    browser ──(WebSocket /ws/live: binary 16 kHz PCM s16le + JSON control)──► this server
    this server ──(wss speech-to-text-realtime, saaras:v4, language auto, VAD)──► Sarvam
    Sarvam ──(vad.speech_start / transcript.partial / transcript.final)──► this server
    this server ──(agent.turn → Bulbul TTS)──► browser

Why cascaded instead of a speech-to-speech model: only Sarvam's realtime STT covers all 22
scheduled Indian languages, and every action must keep going through the deterministic
ledger with explicit UI confirmation. The agent never commits from here: a spoken "haan"
comes back as intent=confirm and the UI records the confirmation via /api/drafts/{id}/confirm.

Barge-in: on vad.speech_start we tell the browser to stop playing the assistant's voice.
Echo guard: a final transcript that closely matches something the assistant said in the
last few seconds is dropped (protects against "…Theek hai?" from the speaker confirming a bill).
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import time
from urllib.parse import urlencode

import websockets
from fastapi import WebSocket, WebSocketDisconnect
from rapidfuzz import fuzz

from . import agent, db, matching, sarvam

REALTIME_URL = "wss://api.sarvam.ai/speech-to-text-realtime/ws"


def _params() -> dict:
    items = [r["name"] for r in db.q("SELECT name FROM items WHERE active = 1 ORDER BY id LIMIT 30")]
    parties = [r["name"] for r in db.q("SELECT name FROM parties ORDER BY id LIMIT 20")]
    return {
        "language_code": "auto",
        "model": os.environ.get("SARVAM_STT_MODEL", "saaras:v4"),
        "mode": os.environ.get("SARVAM_STT_MODE", "codemix"),
        "stream_type": os.environ.get("LIVE_STREAM_TYPE", "fast"),
        "endpointing": "vad",
        "encoding": "linear16",
        "sample_rate": "16000",
        # noisy counters: a little stricter than the default 0.3, end of turn after 700 ms of silence
        "threshold": os.environ.get("LIVE_VAD_THRESHOLD", "0.5"),
        "silence_duration_ms": os.environ.get("LIVE_SILENCE_MS", "700"),
        "min_speech_duration_ms": "250",
        "keyterms": json.dumps([n[:64] for n in items + parties][:50], ensure_ascii=False),
    }


class EchoGuard:
    """Remembers what the assistant said recently; drops transcripts that are just that, echoed."""

    def __init__(self, window_s: float = 12.0):
        self.window_s = window_s
        self.spoken: list[tuple[float, str]] = []

    def add(self, text: str) -> None:
        if text:
            self.spoken.append((time.time(), matching.norm(text)))
            self.spoken = self.spoken[-6:]

    def is_echo(self, heard: str) -> bool:
        h = matching.norm(heard)
        if len(h) < 6:
            return False
        now = time.time()
        for ts, said in self.spoken:
            if now - ts <= self.window_s and said and fuzz.partial_ratio(h, said) >= 80 and len(h) <= len(said) * 1.3:
                return True
        return False


async def live_session(ws: WebSocket, role: str) -> None:
    await ws.accept()
    key = sarvam.key()
    if not key:
        await ws.send_json({"type": "error", "message": "Live mode needs SARVAM_API_KEY"})
        await ws.close()
        return

    state = {"pending": None, "edit": None, "speaking": False}
    echo = EchoGuard()
    out_lock = asyncio.Lock()
    turns: asyncio.Queue = asyncio.Queue()

    async def send(msg: dict) -> None:
        async with out_lock:
            try:
                await ws.send_text(json.dumps(msg, ensure_ascii=False, default=str))
            except Exception:
                pass

    url = f"{REALTIME_URL}?{urlencode(_params())}"
    try:
        upstream = await websockets.connect(url, additional_headers={"api-subscription-key": key},
                                            max_size=2 ** 22, ping_interval=20)
    except Exception as e:
        await send({"type": "error", "message": f"Sarvam realtime connect failed: {e}"})
        await ws.close()
        return

    async def from_browser() -> None:
        """Binary frames = PCM audio; text frames = control."""
        while True:
            m = await ws.receive()
            if m.get("type") == "websocket.disconnect":
                raise WebSocketDisconnect()
            if m.get("bytes"):
                await upstream.send(json.dumps({"event": "audio_input", "audio": base64.b64encode(m["bytes"]).decode()}))
            elif m.get("text"):
                c = json.loads(m["text"])
                if c.get("type") == "context":
                    state["pending"] = c.get("pending_draft_id")
                    state["edit"] = c.get("edit_draft_id")
                elif c.get("type") == "spoke":          # assistant text spoken by the client
                    echo.add(c.get("text", ""))
                elif c.get("type") == "playback":       # client reports whether TTS is playing
                    state["speaking"] = bool(c.get("on"))
                elif c.get("type") == "stop":
                    raise WebSocketDisconnect()

    async def from_sarvam() -> None:
        async for raw in upstream:
            ev = json.loads(raw)
            kind = ev.get("event")
            if kind == "vad.speech_start":
                await send({"type": "speech_start", "utterance": ev.get("utterance_idx")})
            elif kind == "vad.speech_end":
                await send({"type": "speech_end", "utterance": ev.get("utterance_idx")})
            elif kind == "transcript.partial":
                await send({"type": "partial", "text": ev.get("text", ""), "language": ev.get("language")})
            elif kind == "transcript.final":
                await turns.put(ev)
            elif kind == "session.begin":
                await send({"type": "ready", "request_id": ev.get("request_id")})
            elif kind == "error":
                await send({"type": "error", "message": f"{ev.get('code')}: {ev.get('message')}", "fatal": ev.get("is_fatal")})
            elif kind == "session.end":
                await send({"type": "session_end", "audio_s": ev.get("audio_duration_s")})

    async def run_turns() -> None:
        while True:
            ev = await turns.get()
            text = (ev.get("text") or "").strip()
            if echo.is_echo(text):
                await send({"type": "echo_ignored", "text": text})
                continue
            try:
                conf = float(ev.get("language_confidence")) if ev.get("language_confidence") not in (None, "") else 1.0
            except ValueError:
                conf = 1.0
            lang = (ev.get("language") or "").split("-")[0] or None
            stt = {"transcript": text, "language": lang, "confidence": conf, "cost_inr": 0.0}
            result = await asyncio.to_thread(agent.turn, text, channel="voice", role=role, stt=stt,
                                             pending_draft_id=state["pending"], edit_draft_id=state["edit"])
            turn_id = ev.get("utterance_idx")
            await send({"type": "turn", "utterance": turn_id, "result": result})
            reply = result.get("reply") or ""
            if reply and result.get("intent") != "confirm":
                echo.add(reply)
                try:
                    a = await sarvam.tts(reply, (result.get("lang") or "hi").split("-")[0])
                    await send({"type": "tts", "utterance": turn_id, "audio_b64": a["audio_b64"], "mime": a["mime"]})
                except Exception as e:
                    await send({"type": "tts_error", "message": str(e)[:200]})

    tasks = [asyncio.create_task(t()) for t in (from_browser, from_sarvam, run_turns)]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            exc = t.exception()
            if exc and not isinstance(exc, (WebSocketDisconnect, websockets.ConnectionClosed)):
                await send({"type": "error", "message": str(exc)[:200]})
    finally:
        for t in tasks:
            t.cancel()
        try:
            await upstream.send(json.dumps({"event": "end"}))
        except Exception:
            pass
        await upstream.close()
        try:
            await ws.close()
        except Exception:
            pass
