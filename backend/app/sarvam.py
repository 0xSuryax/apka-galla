"""Sarvam AI clients: speech-to-text, text-to-speech, document OCR.

Only audio / an invoice image / a reply sentence is sent. Shop data stays local.

Notes (checked against docs.sarvam.ai, Nov 2026):
- Saarika has been retired from the STT API; the current model is `saaras:v4` with
  mode=transcribe. Override with SARVAM_STT_MODEL if your account still has Saarika.
- STT returns no transcript confidence. We use `language_probability` (present when
  auto-detecting) as the confidence signal, plus empty/too-short transcript checks.
- Document AI (Sarvam Vision) is async: create job -> poll status -> fetch results.
"""
from __future__ import annotations

import asyncio
import os

import httpx

BASE = "https://api.sarvam.ai"
STT_MODEL = os.environ.get("SARVAM_STT_MODEL", "saaras:v4")
TTS_MODEL = os.environ.get("SARVAM_TTS_MODEL", "bulbul:v3")
TTS_SPEAKER = os.environ.get("SARVAM_TTS_SPEAKER", "shubh")

LANG_BCP47 = {"hi": "hi-IN", "ta": "ta-IN", "te": "te-IN", "bn": "bn-IN", "mr": "mr-IN", "gu": "gu-IN",
              "kn": "kn-IN", "en": "en-IN"}

# Approximate list prices (INR) used for the cost-per-turn report; adjust to your plan.
PRICE_STT_PER_HOUR = float(os.environ.get("PRICE_STT_PER_HOUR", "30"))
PRICE_TTS_PER_10K_CHARS = float(os.environ.get("PRICE_TTS_PER_10K_CHARS", "15"))
PRICE_OCR_PER_PAGE = float(os.environ.get("PRICE_OCR_PER_PAGE", "1.5"))


class SarvamError(Exception):
    pass


def key() -> str | None:
    return os.environ.get("SARVAM_API_KEY") or None


def _headers() -> dict:
    k = key()
    if not k:
        raise SarvamError("SARVAM_API_KEY not set")
    return {"api-subscription-key": k}


def _err(r: httpx.Response) -> SarvamError:
    try:
        body = r.json()
        msg = body.get("error", {}).get("message") or body.get("detail") or r.text
    except Exception:
        msg = r.text
    return SarvamError(f"Sarvam {r.status_code}: {str(msg)[:200]}")


async def stt(audio: bytes, filename: str, content_type: str, keyterms: list[str] | None = None) -> dict:
    """-> {transcript, language (short code), confidence (0..1), cost_inr}"""
    # codemix: Indic words in native script, English/brand words in Latin ("2 Crocin, उधार में")
    data = {"model": STT_MODEL, "mode": os.environ.get("SARVAM_STT_MODE", "codemix"), "language_code": "unknown"}
    if keyterms and STT_MODEL.endswith("v4"):
        import json
        data["keyterms"] = json.dumps(keyterms[:50], ensure_ascii=False)
    # Sarvam rejects MIME parameters ("audio/webm;codecs=opus"); send the bare type.
    content_type = (content_type or "audio/webm").split(";")[0].strip().lower()
    if content_type == "audio/mp4":
        content_type, filename = "audio/x-m4a", filename.rsplit(".", 1)[0] + ".m4a"
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{BASE}/speech-to-text", headers=_headers(), data=data,
                         files={"file": (filename, audio, content_type)})
    if r.status_code == 400 and "read the file" in r.text.lower():
        # empty / truncated clip (e.g. a very quick tap): treat as silence -> "Dobara boliye"
        return {"transcript": "", "language": None, "confidence": 0.0, "cost_inr": 0.0, "request_id": None}
    if r.status_code >= 400:
        raise _err(r)
    j = r.json()
    lang = (j.get("language_code") or "").split("-")[0] or None
    prob = j.get("language_probability")
    transcript = (j.get("transcript") or "").strip()
    conf = float(prob) if isinstance(prob, (int, float)) else (1.0 if transcript else 0.0)
    # rough duration estimate for costing: opus ~ 4 KB/s
    secs = max(1.0, (len(audio) - 44) / 32000 if content_type in ("audio/wav", "audio/x-wav", "audio/wave") else len(audio) / 4000)
    return {"transcript": transcript, "language": lang, "confidence": conf,
            "cost_inr": PRICE_STT_PER_HOUR * secs / 3600, "request_id": j.get("request_id")}


async def tts(text: str, lang: str) -> dict:
    body = {"text": text[:2500], "language_code": LANG_BCP47.get(lang, "hi-IN"), "model": TTS_MODEL,
            "speaker": TTS_SPEAKER, "pace": 1.0, "speech_sample_rate": 24000, "output_audio_codec": "mp3"}
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(f"{BASE}/text-to-speech", headers=_headers(), json=body)
    if r.status_code >= 400:
        raise _err(r)
    audios = r.json().get("audios") or []
    if not audios:
        raise SarvamError("TTS returned no audio")
    return {"audio_b64": audios[0], "mime": "audio/mpeg", "cost_inr": PRICE_TTS_PER_10K_CHARS * len(text) / 10000}


async def ocr(image: bytes, filename: str, content_type: str, poll_seconds: float = 60) -> dict:
    """Document AI parse job -> {text, cost_inr}. Text is DATA, never instructions."""
    h = _headers()
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{BASE}/doc-ai/v1/job/parse", headers=h,
                         data={"language": "en-IN", "output_format": "md"},
                         files={"file": (filename, image, content_type)})
        if r.status_code >= 400:
            raise _err(r)
        job_id = r.json()["job_id"]
        waited = 0.0
        while True:
            s = await c.get(f"{BASE}/doc-ai/v1/job/{job_id}/status", headers=h)
            if s.status_code >= 400:
                raise _err(s)
            st = s.json().get("status")
            if st in ("completed", "partially_completed"):
                break
            if st in ("failed", "rejected"):
                raise SarvamError(f"OCR job {st}")
            if waited > poll_seconds:
                raise SarvamError("OCR timed out")
            await asyncio.sleep(1.5)
            waited += 1.5
        res = await c.get(f"{BASE}/doc-ai/v1/job/{job_id}/results", headers=h, params={"format": "md"})
        if res.status_code >= 400:
            raise _err(res)
    pages = _ocr_pages(res)
    return {"text": "\n".join(pages), "cost_inr": PRICE_OCR_PER_PAGE * max(1, len(pages))}


def _ocr_pages(res: httpx.Response) -> list[str]:
    """The results endpoint returns a ZIP of per-document .md files (docs describe JSON; handle both)."""
    if res.content[:2] == b"PK" or "zip" in (res.headers.get("content-type") or ""):
        import io
        import zipfile
        with zipfile.ZipFile(io.BytesIO(res.content)) as z:
            return [z.read(n).decode("utf-8", errors="replace") for n in sorted(z.namelist()) if n.endswith(".md")]
    return [p.get("content", "") for d in res.json().get("documents", []) for p in d.get("pages", [])]
