"""Aapka Galla API. Run: uvicorn app.main:app --reload --port 8000"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, db, i18n, importer, live, llm, sarvam, seed, skills, tools

from contextlib import asynccontextmanager


@asynccontextmanager
async def _lifespan(_app):
    db.connect()
    yield


app = FastAPI(title="Aapka Galla", lifespan=_lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


# ---------------------------------------------------------------- roles

def _owner_token() -> str | None:
    s = agent.shop()
    return hashlib.sha256((s["owner_pin_hash"] + ":owner").encode()).hexdigest()[:32] if s else None


def role_of(token: str | None) -> str:
    return "owner" if token and token == _owner_token() else "helper"


class RoleIn(BaseModel):
    pin: str = Field(min_length=4, max_length=8)


@app.post("/api/owner-login")
def owner_login(body: RoleIn):
    s = agent.shop()
    if not s or seed.pin_hash(body.pin) != s["owner_pin_hash"]:
        raise HTTPException(403, "wrong PIN")
    return {"token": _owner_token(), "role": "owner"}


# ---------------------------------------------------------------- state / onboarding

@app.get("/api/state")
def state(x_owner_token: str | None = Header(None)):
    s = agent.shop()
    cfg = llm.ping()
    base = {"onboarded": bool(s), "languages": i18n.LANGS, "ui": i18n.UI, "sarvam": bool(sarvam.key()),
            "llm": cfg.get("llm"), "escalation": cfg.get("escalation")}
    if not s:
        return base
    role = role_of(x_owner_token)
    return {**base, "role": role, "shop": {k: s[k] for k in ("name", "shop_type", "category", "language", "gstin")},
            "tools": tools.allowed_tools(s["shop_type"], role),
            "strip": agent.strip() if role == "owner" else None, "nudges": agent.nudges(role)}


class StarterItem(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    price: float = Field(gt=0, le=1_000_000)
    unit: str | None = Field(default="pc", max_length=12)
    gst_rate: float = 5


class OnboardIn(BaseModel):
    language: str = Field(pattern="^(hi|ta|te|bn|mr|gu|kn)$")
    name: str = Field(min_length=1, max_length=80)
    shop_type: str = Field(pattern="^(kirana|chemist|wholesale|restaurant|general)$")
    category: str | None = Field(default=None, max_length=60)   # any shop, in the owner's words
    gstin: str | None = Field(default=None, max_length=15)
    pin: str = Field(pattern=r"^\d{4}$")
    sample: bool = True
    items: list[StarterItem] | None = Field(default=None, max_length=60)   # owner-approved starter items


def _require_owner_if_set_up(token: str | None) -> None:
    """Onboarding/demo wipe the database. Once a shop exists, only its owner may do that."""
    if agent.shop() and role_of(token) != "owner":
        raise HTTPException(403, "shop already set up; owner only")


@app.post("/api/onboard")
def onboard(body: OnboardIn, x_owner_token: str | None = Header(None)):
    _require_owner_if_set_up(x_owner_token)
    db.reset()
    gstin = (body.gstin or "").strip().upper() or None
    category = (body.category or "").strip() or None
    shop_type = body.shop_type
    if shop_type == "general" and category:
        shop_type = seed.pack_for(category)          # "medical aur general store" still gets the chemist pack
    seed.create_shop(body.name.strip(), shop_type, body.language, gstin, body.pin, category)
    if body.items:
        seed.add_items([i.model_dump() for i in body.items])
    elif body.sample and seed.CATALOGUES.get(shop_type):
        seed.seed_sample(shop_type)
    return {"ok": True, "token": _owner_token(), "shop_type": shop_type}


class StarterIn(BaseModel):
    category: str = Field(min_length=2, max_length=60)
    language: str = Field(default="hi", pattern="^(hi|ta|te|bn|mr|gu|kn)$")


@app.post("/api/starter-items")
def starter_items(body: StarterIn):
    """Gemma suggests typical items for a custom shop type. Nothing is saved: the owner reviews
    and edits the list in onboarding; prices are labelled as estimates."""
    try:
        return {"items": llm.suggest_items(body.category, body.language)}
    except llm.LLMUnavailable as e:
        raise HTTPException(503, f"Key not set or model unavailable: {e}") from e
    except tools.ToolError as e:
        raise HTTPException(502, str(e)) from e


class ShopPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    language: str | None = Field(default=None, pattern="^(hi|ta|te|bn|mr|gu|kn)$")
    shop_type: str | None = Field(default=None, pattern="^(kirana|chemist|wholesale|restaurant|general)$")
    category: str | None = Field(default=None, max_length=60)  # "" clears it
    gstin: str | None = Field(default=None, max_length=15)   # "" clears it


@app.patch("/api/shop")
def update_shop(body: ShopPatch, x_owner_token: str | None = Header(None)):
    """Edit onboarding details later. Owner only. Changing shop type switches the tool pack;
    the catalogue and books are kept as they are."""
    if role_of(x_owner_token) != "owner":
        raise HTTPException(403, "owner only")
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if "gstin" in fields:
        g = fields["gstin"].strip().upper()
        if g and len(g) != 15:
            raise HTTPException(400, "GSTIN has 15 characters")
        fields["gstin"] = g or None
    if "name" in fields:
        fields["name"] = fields["name"].strip()
    if "category" in fields:
        fields["category"] = fields["category"].strip() or None
        if body.shop_type in (None, "general") and fields["category"]:
            fields["shop_type"] = seed.pack_for(fields["category"])
    if fields:
        with db.tx() as c:
            for k, v in fields.items():       # keys come from the pydantic model above, not the client
                c.execute(f"UPDATE shop SET {k} = ? WHERE id = 1", (v,))
    return {"ok": True}


class PinChange(BaseModel):
    old_pin: str = Field(pattern=r"^\d{4}$")
    new_pin: str = Field(pattern=r"^\d{4}$")


@app.post("/api/shop/pin")
def change_pin(body: PinChange):
    s = agent.shop()
    if not s or seed.pin_hash(body.old_pin) != s["owner_pin_hash"]:
        raise HTTPException(403, "wrong PIN")
    with db.tx() as c:
        c.execute("UPDATE shop SET owner_pin_hash = ? WHERE id = 1", (seed.pin_hash(body.new_pin),))
    return {"ok": True, "token": _owner_token()}      # old owner tokens stop working


@app.post("/api/import")
async def import_data(file: UploadFile = File(...), x_owner_token: str | None = Header(None)):
    if role_of(x_owner_token) != "owner":
        raise HTTPException(403, "owner only")
    data = await file.read()
    if len(data) > 10_000_000:
        raise HTTPException(413, "file too large")
    try:
        stats = importer.import_file(file.filename or "upload.csv", data)
    except Exception as e:
        raise HTTPException(400, f"could not read file: {e}") from e
    return {"ok": True, **stats}


@app.post("/api/demo")
def demo(shop_type: str = "chemist", language: str = "hi", x_owner_token: str | None = Header(None)):
    _require_owner_if_set_up(x_owner_token)
    seed.demo(shop_type=shop_type, language=language)
    return {"ok": True, "token": _owner_token(), "pin": "1234"}


# ---------------------------------------------------------------- conversation

class TurnIn(BaseModel):
    text: str = Field(default="", max_length=500)
    channel: str = Field(default="text", pattern="^(text|voice|ui)$")
    pending_draft_id: str | None = None
    edit_draft_id: str | None = None
    direct: dict | None = None  # a nudge tap: {name, args}; still allow-listed and schema-validated
    confidence: float | None = Field(default=None, ge=0, le=1)  # browser STT fallback confidence


@app.post("/api/turn")
def turn(body: TurnIn, x_owner_token: str | None = Header(None)):
    if not agent.shop():
        raise HTTPException(409, "not onboarded")
    stt = {"confidence": body.confidence, "language": None} if body.confidence is not None else None
    return agent.turn(body.text, channel=body.channel, role=role_of(x_owner_token), stt=stt,
                      pending_draft_id=body.pending_draft_id, edit_draft_id=body.edit_draft_id, direct=body.direct)


def _keyterms() -> list[str]:
    rows = db.q("SELECT name FROM items WHERE active = 1 ORDER BY id LIMIT 30")
    parties = db.q("SELECT name FROM parties ORDER BY id LIMIT 20")
    return [r["name"][:64] for r in rows] + [r["name"][:64] for r in parties]


@app.post("/api/stt")
async def stt_only(audio: UploadFile = File(...)):
    data = await audio.read()
    try:
        return await sarvam.stt(data, audio.filename or "a.webm", audio.content_type or "audio/webm")
    except sarvam.SarvamError as e:
        raise HTTPException(502, str(e)) from e


@app.post("/api/voice")
async def voice(audio: UploadFile = File(...), pending_draft_id: str | None = Form(None),
                edit_draft_id: str | None = Form(None), x_owner_token: str | None = Header(None)):
    data = await audio.read()
    if len(data) > 2_000_000:
        raise HTTPException(413, "audio too long; push-to-talk max ~30s")
    try:
        st = await sarvam.stt(data, audio.filename or "a.webm", audio.content_type or "audio/webm",
                              keyterms=_keyterms())
    except sarvam.SarvamError as e:
        raise HTTPException(502, str(e)) from e
    return agent.turn(st["transcript"], channel="voice", role=role_of(x_owner_token), stt=st,
                      pending_draft_id=pending_draft_id or None, edit_draft_id=edit_draft_id or None)


@app.websocket("/ws/live")
async def ws_live(ws: WebSocket, token: str | None = None):
    """Full-duplex voice session (see app/live.py). Owner role via ?token=."""
    await live.live_session(ws, role_of(token))


class TTSIn(BaseModel):
    text: str = Field(min_length=1, max_length=400)
    lang: str = "hi"


@app.post("/api/tts")
async def tts(body: TTSIn):
    try:
        return await sarvam.tts(body.text, body.lang.split("-")[0])
    except sarvam.SarvamError as e:
        raise HTTPException(502, str(e)) from e


class ConfirmIn(BaseModel):
    source: str = Field(default="ui-tap", pattern="^(ui-tap|ui-voice)$")
    pin: str | None = None
    lang: str | None = None


@app.post("/api/drafts/{draft_id}/confirm")
def confirm(draft_id: str, body: ConfirmIn, x_owner_token: str | None = Header(None)):
    return agent.confirm_and_commit(draft_id, body.source, role_of(x_owner_token), body.pin, body.lang)


@app.post("/api/drafts/{draft_id}/cancel")
def cancel(draft_id: str):
    tools.cancel_draft(draft_id)
    return {"ok": True}


class ChooseIn(BaseModel):
    clarify_id: str
    choice_id: int


@app.post("/api/choose")
def choose(body: ChooseIn, x_owner_token: str | None = Header(None)):
    try:
        return agent.resolve_choice(body.clarify_id, body.choice_id, role_of(x_owner_token))
    except tools.ToolError as e:
        raise HTTPException(400, e.code) from e


@app.post("/api/photo")
async def photo(image: UploadFile | None = File(None), ocr_text: str | None = Form(None),
                x_owner_token: str | None = Header(None)):
    """Supplier invoice photo -> Sarvam Vision OCR -> purchase preview (draft)."""
    cost = 0.0
    if ocr_text is None:
        if image is None:
            raise HTTPException(400, "image required")
        data = await image.read()
        if len(data) > 8_000_000:
            raise HTTPException(413, "image too large")
        try:
            o = await sarvam.ocr(data, image.filename or "invoice.jpg", image.content_type or "image/jpeg")
        except sarvam.SarvamError as e:
            raise HTTPException(502, str(e)) from e
        ocr_text, cost = o["text"], o["cost_inr"]
    return agent.purchase_from_ocr(ocr_text, role_of(x_owner_token), cost)


class SkillIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    calls: list[dict] = Field(min_length=1, max_length=5)


@app.get("/api/skills")
def list_skills():
    return skills.all_skills()


@app.post("/api/skills")
def save_skill(body: SkillIn, x_owner_token: str | None = Header(None)):
    """Save a turn's (validated) tool calls as a named voice command. Owner only."""
    if role_of(x_owner_token) != "owner":
        raise HTTPException(403, "owner only")
    try:
        return skills.save(body.name, body.calls, agent.shop()["shop_type"])
    except skills.SkillError as e:
        raise HTTPException(400, str(e)) from e


class PinIn(BaseModel):
    pin: str = Field(min_length=4, max_length=8)


@app.post("/api/skills/{skill_id}/delete")
def delete_skill(skill_id: int, body: PinIn):
    """Deletions need the owner's PIN."""
    if seed.pin_hash(body.pin) != agent.shop()["owner_pin_hash"]:
        raise HTTPException(403, "PIN required")
    skills.delete(skill_id)
    return {"ok": True}


@app.get("/api/audit")
def audit(limit: int = 50, x_owner_token: str | None = Header(None)):
    if role_of(x_owner_token) != "owner":
        raise HTTPException(403, "owner only")
    return [dict(r) for r in db.q("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", min(limit, 500))]


# ---------------------------------------------------------------- serve built frontend (optional)

_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
_SAMPLES = Path(__file__).resolve().parents[1] / "samples"
if _SAMPLES.exists():
    app.mount("/samples", StaticFiles(directory=_SAMPLES), name="samples")
if _DIST.exists() and os.environ.get("SERVE_UI", "1") == "1":
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = _DIST / path
        return FileResponse(f if path and f.is_file() else _DIST / "index.html")
