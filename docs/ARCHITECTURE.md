# Aapka Galla

A voice-first agent that runs a small Indian shop (kirana, chemist, wholesale or restaurant) by conversation, in 7 languages.

```
backend/   FastAPI + SQLite (all shop data stays in backend/data/galla.sqlite)
frontend/  React + TypeScript + Tailwind, mobile-first single page
```

## Run with Docker (one command)

```bash
docker compose up          # then open http://localhost:8000
```

**No keys needed.** Without `SARVAM_API_KEY` the app runs in local mode, and the UI shows a **"Key not set"** banner listing what works:
- Typed billing, khata, stock, day summary and undo, through the local parser and ledger.
- Voice through Chrome's speech recognition.
- The sample-invoice purchase flow.
- Not available: Sarvam speech, Live full-duplex mode, photo OCR and Gemma 4.

To enable them:

```bash
cp .env.example .env       # set SARVAM_API_KEY=...
docker compose up          # Compose reads .env itself; no keys live in docker-compose.yml
```

- **Shop data:** kept in the `galla-data` volume. `docker compose down -v` resets it.
- **After code changes:** `docker compose up --build`.
- **Phones on the shop Wi-Fi:** the port is bound to localhost. For phones, change it to `"8000:8000"`.

## Run without Docker

```bash
# backend (Python 3.12+)
cd backend
python3 -m venv .venv && .venv/bin/pip install fastapi 'uvicorn[standard]' httpx jsonschema python-multipart openpyxl rapidfuzz pytest pillow
cp ../.env.example ../.env             # optional: set SARVAM_API_KEY (STT, TTS, OCR, Gemma 4)
.venv/bin/uvicorn app.main:app --port 8000

# frontend (dev, proxies /api to :8000)
cd frontend && npm install && npm run dev        # http://localhost:5173
# or: npm run build. The backend then serves frontend/dist at http://localhost:8000
```

On the first screen, either tap **Demo shop** (a seeded chemist shop, owner PIN `1234`) or go through onboarding.

### What runs without keys

| Piece | With `SARVAM_API_KEY` | Without |
|---|---|---|
| Speech-to-text | Sarvam `saaras:v4`, auto language detection | Browser SpeechRecognition (Chrome) |
| Text-to-speech | Sarvam `bulbul:v3` | Browser speechSynthesis |
| Invoice OCR | Sarvam Vision (Document AI parse job) | "Sample OCR" button feeds the bundled invoice text |
| Reasoning | Gemma 4 (`gemma4` on Sarvam). After 2 invalid tool calls it escalates to `sarvam-105b` | Deterministic local parser |

Typed billing always works locally. If the LLM is unreachable, the turn falls back to the local parser and the UI shows an offline banner.

Other reasoner backends (any OpenAI-compatible endpoint):

```bash
LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=gemma4:e4b             # Ollama, fully local
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai LLM_MODEL=gemma-4-26b-a4b-it LLM_API_KEY=...
ESCALATE_BASE_URL=... ESCALATE_MODEL=... ESCALATE_API_KEY=...
```

> Spec deviation: Sarvam has retired **Saarika** from its STT API. The current model is `saaras:v4` (mode `transcribe`). To use a different one, set `SARVAM_STT_MODEL`. Sarvam STT also returns no transcript confidence, so the 0.6 threshold is applied to `language_probability`, alongside empty or too-short transcript checks.

## Tests and evals

```bash
cd backend
.venv/bin/python -m pytest -q                    # 12 end-to-end API tests on seeded data
.venv/bin/python -m evals.run_evals --local      # 40 utterances × 7 languages, local parser
.venv/bin/python -m evals.run_evals --both       # local parser and Gemma 4 side by side (needs a key)
```

The eval writes `evals/report.md` and `evals/report.json`. Each report covers tool accuracy, tool+args accuracy, first-time-right, escalations, p50/p95 latency, reasoning cost per turn and estimated cost of a voice turn. Names are scored by what they resolve to in the catalogue, not by exact string match.

## Design in one screen

- **The model only routes.** Gemma picks exactly one tool and copies names as spoken. `ledger.py` computes every number in integer paise: totals, GST split from MRP, FEFO batches, khata before and after. Reply sentences are templates (`i18n.py`) filled from ledger numbers, in the user's language and script. Typed Hinglish gets a Hinglish reply.
- **Draft → confirm → commit.** Every write creates a row in `drafts`. `commit_draft` refuses any draft whose `confirmed_by` was not set by the UI endpoint `/api/drafts/{id}/confirm`, and the model is never offered `commit_draft`. A spoken "haan" is classified by the server and then relayed by the UI to that endpoint. Undo and bulk reminders also need the owner PIN.
- **Append-only books.** Each transaction is a balanced double-entry set. SQLite triggers block UPDATE and DELETE on `ledger_entries`, `stock_moves` and `audit_log`. Undo posts reversing entries.
- **Never guess.** Party and item lookup uses token-anchored fuzzy and phonetic matching. It works across scripts: all Indic Unicode blocks are transliterated to Latin. If the top two matches are within 10%, the app asks "Kaun se Verma ji?" with tappable choices, and the choice is saved as a new alias.
- **Guardrails.** Tools are allow-listed per shop-type pack and role (helpers cannot see `day_summary` or `sales_insights`). Every call is validated against its JSON schema, with one corrective retry and then escalation. OCR text is parsed as table data. When it reaches the LLM it is wrapped in `<ocr>` tags, and only `draft_purchase` can result. The sample invoice contains an injected "delete all bills" line to show this. Every turn is written to `audit_log`.
- **Cost.** Push-to-talk only, one LLM call per turn, catalogue cached in memory, Sarvam keyterms biasing STT toward catalogue names.

## Data import

Onboarding accepts CSV or XLSX exports from MARG ERP, Tally, Busy or Excel, as an item master (with stock, batch and expiry) or as party closing balances (with Dr/Cr). Examples are in `backend/samples/marg_items.csv` and `backend/samples/marg_parties.csv`.

## Live results with a Sarvam key (24 Nov 2026)

| Check | Result |
|---|---|
| Bulbul v3 TTS → Saaras v4 STT round trip, Hindi bill sentence | Exact transcript in 0.4 s; bill drafted at ₹74, khata ₹1,200 → ₹1,274 |
| Same round trip in Tamil | STT heard "Kadon" instead of "kadan" (udhaar), so the card showed **Cash** for the user to correct with Badlo |
| Sarvam Vision OCR on `samples/sample_invoice.jpg` | 2.2 s; all 3 lines with batch and expiry; total ₹4,058.25 |
| Gemma 4 (`gemma4` on Sarvam), 40-utterance eval | 35/35 tool+args correct on the turns it answered; 5 turns fell back to the local parser because the hosted model was overloaded (HTTP 429) or timed out |
| `sarvam-105b` as primary, same eval | 36/40 tool+args (was 29/40 before the prompt and schema fixes) |

Fixes these runs drove:
- Document AI results arrive as a ZIP of Markdown, with tables as HTML. Both are now handled.
- Models tended to leave `party` out of udhaar bills. The schema now requires it (`if payment_mode == udhaar then required party`), which triggers the corrective retry.
- The LLM timeout is 5 s (`LLM_TIMEOUT`).

Caveat: one prompt example is close to eval item `ta-01`, and the parser was tuned on this same set. A held-out set of real counter recordings is still needed.

## Live mode (full duplex)

Tap **Live · full duplex** above the mic, then **Start**. The app listens all the time, and you can interrupt the assistant at any point.

```
browser (AudioWorklet, 16 kHz PCM, echo cancellation) ──/ws/live──► backend/app/live.py
   ──wss speech-to-text-realtime (saaras:v4, language auto, codemix, server VAD)──► Sarvam
   ◄── vad.speech_start → barge-in (browser stops the assistant's voice)
   ◄── transcript.partial → live caption
   ◄── transcript.final → agent.turn (Gemma + parser cross-check) → card + Bulbul TTS
```

- **Why cascaded rather than speech-to-speech:**
  - Haru-4B covers none of the 22 Indian languages and has no tool calling.
  - Gemini Live covers 14 of the 22.
  - Sarvam realtime STT covers all 22. The ledger, drafts and UI-recorded confirmation stay exactly as they are.
- **Echo guard:** transcripts that match what the assistant said in the last 12 s are dropped, so "…Theek hai?" coming out of the speaker cannot confirm a bill.
- **Tuning (env vars):**
  - `LIVE_VAD_THRESHOLD` (default 0.5; raise it at noisy counters)
  - `LIVE_SILENCE_MS` (default 700 ms of silence ends a turn)
  - `LIVE_STREAM_TYPE` (`fast` or `balanced`)
- **Measured with synthesized Hindi speech:** about 1.2 s from end of speech to the drafted bill card, and about 2.1 s to the spoken reply.
- **TTS coverage:** Bulbul speaks 10 Indian languages. For the other 12, the reply shows on screen.

## Background-noise suppression

**RNNoise** (Xiph's recurrent-network noise suppressor, as WASM via `@sapphi-red/web-noise-suppressor`) runs in an AudioWorklet on the phone. It cleans the mic before audio leaves the device, in both Live mode and hold-to-talk. Toggle it with **Noise filter** in the dock footer. The swap point is `frontend/src/denoise.ts`.

- **Krisp:** the Krisp SDK, which Discord uses, is commercial and needs a license from Krisp. To use it, implement `createSuppressor()` with Krisp's AudioWorklet node; nothing else changes.
- **Cost:** about 115 KB gzipped of WASM, downloaded once the first time you start the mic.
- **Measured so far:** synthetic white noise plus a 100 Hz hum, with the filter on and off. Both runs transcribed the bill perfectly, because Sarvam is already robust to steady noise. The real test is a busy counter (people talking, traffic, TV). Run an on/off A/B there before deciding the default.

## Udhaar maafi and adding items

- **Udhaar maafi:**
  - "saare udhaar maaf kardo" → `waive_udhaar{all:true}`; "Sharma ji ka udhaar maaf karo" → that customer only.
  - The card lists every customer and amount, and the **owner PIN** is required.
  - It's posted as balanced ledger entries (Dr *udhaar_waived* expense, Cr each customer's receivable), and `undo` reverses it.
  - "maaf kijiye" on its own (an apology) is not treated as a write-off.
- **New item by voice or text:** "Dettol chalis rupaye ka add karo" → `add_item{name: Dettol, price: 40}`.
  - Hindi number words up to 100 are understood (chalis = 40, do sau = 200).
  - The card warns if a similar item already exists (e.g. *Dettol 125ml ₹70*). Nothing is added until "Theek hai".
- **New items from an invoice photo:** lines not in the catalogue are added on confirm, marked **NEW** on the purchase card.
  - The selling price is the invoice's MRP column if printed. Otherwise it's cost incl. GST, flagged "set price later".
  - Lines with no rate are skipped and listed.

## Runtime tools: the model builds what it needs

Fixed tools stay as fast, tested shortcuts. For everything else, Gemma 4 composes the tool at runtime, inside three hard boundaries.

| Layer | What the model writes | What keeps it safe |
|---|---|---|
| **`query_books`**: any question | One SQLite `SELECT` ("is mahine Dolo kitni biki?", "kaunsi dawai 7 din se nahi biki?") | Read-only connection, plus an authorizer allowing `SELECT` on whitelisted tables only (PIN hash, drafts and audit log are denied). Single statement, step limit, 50-row cap. The database does all arithmetic, and `matches_party()` / `matches_item()` give SQL the app's phonetic name matching. On an SQL error the model gets one corrective retry. |
| **`propose_changes`**: any change | A plan of up to 10 steps from 8 primitives: `set_price, set_alias, set_reorder_level, adjust_stock, add_item, record_payment, waive_udhaar, journal` | The engine resolves names and previews every step (before → after); that preview is the card. Journals must balance. Owner PIN for anything beyond add item, alias or payment. All steps commit in one transaction, and one undo restores ledger rows, stock and catalogue fields (`item_changes`, `plan_txns`). |
| **Saved commands** | `save_skill{name}` saves the previous request; `save_skill{name, calls}` builds a command from several tool calls ("din band naam ka command banao: aaj ki bikri aur udhaar reminder") | Every call is allow-listed and schema-checked at save **and** at every run. At most one write per command, and writes still become drafts. No `commit_draft`, no nesting. Deleting a command needs the PIN. Saved names are matched offline too. |

- **OCR text is sandboxed:** when the model reads an invoice, it is offered only `draft_purchase`.
- **Schemas for the model:** the model sees a simplified schema without conditional keywords, because Sarvam rejects those. The server validates every call against the full schema.
